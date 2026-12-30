"""Isolated Phase 7 harness. Only split membership and dates enter partitioning."""
from collections import Counter
from contextlib import ExitStack
from dataclasses import replace
from datetime import date, datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import sys
from time import perf_counter
from unittest.mock import patch

import yaml

from . import pipeline, routing, ml_model, features
from .ingestion import ingest, Result, pairs
from .history import History
from .schema_mapping import load
from .scoring import policy

BASE = Path("reports/final_evaluation")
REGISTERED = "20261230T170543Z"
PIN = "78717be42bc36bc1b0acd03243d0847a247eee4611454bd411b6bb46acffd8d8"
MODES = {"order":"phase5_order","retrospective":"phase5"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def dump(path, data):
    with path.open("x", encoding="utf8") as f:
        json.dump(data, f, default=str, allow_nan=False, indent=2)


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def verify_hashes(expected, text=False):
    for name, value in expected.items():
        path = Path(name.replace(chr(92),"/"))
        actual = sha256(path.read_text(encoding="utf8").encode()).hexdigest() if text else digest(path)
        require(actual == value, f"Frozen fingerprint mismatch: {path}")


def verify(root):
    require(digest(root/"protocol.json")==PIN and (root/"protocol.sha256").read_text().strip()==PIN,
            "Registration mismatch")
    registration=json.loads((root/"protocol.json").read_text())
    verify_hashes(registration["hashes"])
    plan=registration["plan"]
    require(plan==load("final_evaluation"),"Protocol changed")
    frozen=load("phase6_lock")
    verify_hashes(frozen["source_sha256_lf"],True)
    lock=json.loads(Path("data/locked-73021/lock.json").read_text())
    require(len(lock["sha256"])==7 and lock["seed"]==73021,"Independent lock mismatch")
    verify_hashes(lock["sha256"])
    policy()
    for mode,artifact in MODES.items():
        cfg=ml_model.configuration("config/model"+("_order" if mode=="order" else "")+".yaml")
        expected=frozen["models"][artifact]
        folder=ml_model.location(cfg)
        require(digest(folder/"forest.joblib")==expected["sha256"],"Forest checksum mismatch")
        _,info=ml_model.restore(cfg)
        require(all(info[k]==v for k,v in expected.items()) and info["scope"]==["demo","synthetic"],
                "Model metadata mismatch")
        baseline=json.loads((Path("reports/ml")/artifact/"evaluate/summary.json").read_text())
        require(baseline["manifest"]==info,"Development manifest mismatch")
    return plan,frozen,lock


def partitions(batch, assignment):
    ids=[r.record_id for r in batch.records]
    require(len(ids)==len(set(ids)) and set(ids)==assignment.keys(),"Partition alignment failure")
    groups={s:[] for s in ("train","validation","test")}
    days={s:[] for s in groups}
    keys={}
    for r in batch.records:
        split,day=assignment[r.record_id]
        key=tuple(r.normalized[k] for k in batch.metadata["business_key"])
        require(keys.setdefault(key,split)==split,"Cross-split duplicate")
        groups[split].append(r)
        days[split].append(day)
    require(max(days["train"])<min(days["validation"])<=max(days["validation"])<min(days["test"]),
            "Overlapping dates")
    details={s:dict(n=len(rows),start=min(days[s]),end=max(days[s]),
                    sha256=routing.digest([r.record_id for r in rows])) for s,rows in groups.items()}
    return {s:replace(batch,records=rows) for s,rows in groups.items()},details


def split_index(path):
    data=json.loads(path.read_text(encoding="utf8"),object_pairs_hook=pairs)
    return {k:(v["split"],v["generated_date"]) for k,v in data.items()}


def peak():
    if sys.platform!="win32":
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024
    import ctypes
    from ctypes import wintypes
    class Memory(ctypes.Structure):
        _fields_=[("cb",wintypes.DWORD),("faults",wintypes.DWORD)]+[
            ("counter"+str(i),ctypes.c_size_t) for i in range(8)]
    m=Memory()
    m.cb=ctypes.sizeof(m)
    if ctypes.windll.psapi.GetProcessMemoryInfo(wintypes.HANDLE(-1),ctypes.byref(m),m.cb):
        return m.counter0/2**20


def reconcile(folder, expected):
    streams={}
    for name in ("audit","bronze","silver","flagged","quarantine","replay","queue"):
        with (folder/(name+".jsonl")).open(encoding="utf8") as f:
            keys=[json.loads(line)["record_id"] for line in f]
        require(len(keys)==len(set(keys)),f"Duplicate {name} identifier")
        streams[name]=set(keys)
    require(streams["audit"]==streams["bronze"]==set(expected) and
            streams["flagged"]==streams["queue"],"Audit or queue mismatch")
    require(Counter(k for name in ("silver","flagged","quarantine","replay")
                    for k in streams[name])==Counter(list(expected)),"Physical conservation failure")
    for line in (folder/"audit.jsonl").open(encoding="utf8"):
        r=json.loads(line)
        require(r["record_id"] in streams[r["route"]],"Wrong route")
    return {k:len(v) for k,v in streams.items()}


def run_cell(root,source,mode,plan,frozen):
    started=perf_counter()
    folder,dataset,seed=plan["datasets"][source]
    scope=[plan["organization"],dataset]
    path=Path("data")/folder
    cell=root/(source+"-"+mode)
    cell.mkdir()
    reference=date.fromisoformat(plan["reference"])
    cfg=ml_model.configuration("config/model"+("_order" if mode=="order" else "")+".yaml")
    expected=frozen["models"][MODES[mode]]
    start=perf_counter()
    loaded=ingest(path/"orders.csv",organization=scope[0],dataset=dataset)
    require(not loaded.errors,"Source ingestion failed")
    ingestion=perf_counter()-start
    parts,splits=partitions(loaded.batch,split_index(path/"labels.json"))
    cutoff=date.fromisoformat(splits["train"]["end"])
    train,test=parts["train"],parts["test"]
    meta=loaded.batch.metadata
    times={"file_ingest":ingestion,"index_updates":0.0}
    if source=="original":
        require(len(test.records)==7523 and str(cutoff)==expected["cutoff"],"Original partition mismatch")
        _,info=ml_model.restore(cfg)
        require(info["source_batch"]==meta["batch_id"],"Wrong historical source")
    else:
        _,info=ml_model.restore(cfg)
        require(info["scope"]!=scope and info["source_batch"]!=meta["batch_id"],"Unexpected transfer scope")
    with ExitStack() as stack:
        stack.enter_context(patch.object(routing,"ROOT",cell.resolve()/"routes"))
        if source=="independent":
            location=lambda config:cell.resolve()/"replica"
            for module in (pipeline,ml_model):
                stack.enter_context(patch.object(module,"location",location))
            t=perf_counter()
            with open(os.devnull,"w") as sink:
                rows=features.extract(train,cfg,cutoff,reference,sink)
            forest,info=ml_model.fit(rows,cfg,cutoff)
            del rows
            require(info["columns"]==expected["columns"],"Replication feature mismatch")
            info.update(threshold=expected["threshold"],scope=scope,source_batch=meta["batch_id"],
                        reference=str(reference),calibration="original absolute threshold")
            ml_model.save(forest,info)
            times["replication"]=perf_counter()-t
        # The adapter exposes subsets of the very same source, preserving its Bronze IDs.
        def view(name,**kwargs):
            require(name in ("train","test") and [kwargs["organization"],kwargs["dataset"]]==scope,
                    "Invalid data view")
            return Result(parts[name],[])
        stack.enter_context(patch.object(pipeline,"ingest",view))
        original=History.admit
        def timed(*args,**kwargs):
            t=perf_counter()
            result=original(*args,**kwargs)
            times["index_updates"]+=perf_counter()-t
            return result
        stack.enter_context(patch.object(History,"admit",timed))
        def execute():
            return pipeline.run("test",history="train",organization=scope[0],dataset=dataset,
                                mode=mode,reference=reference)
        t=perf_counter()
        report=execute()
        times["inference_pipeline_with_ingest"]=perf_counter()-t+ingestion
        require(report["summary"]["model_issue"] is None and report["model"]==info,"Model compatibility failure")
        ledger=routing.ROOT/report["scope"]/report["batch_id"]
        before=digest(ledger/"silver.jsonl")
        require(execute().get("reused") and before==digest(ledger/"silver.jsonl"),"Repeat write failure")
        counts=reconcile(ledger,[r.record_id for r in test.records])
    times.update(report["seconds"])
    times["context_less_index_updates"]=times["context"]-times["index_updates"]
    times["total_with_checks"]=perf_counter()-started
    times["lines_per_second"]=len(test.records)/times["inference_pipeline_with_ingest"]
    record=dict(mode=mode,source=source,seed=seed,scope=scope,model=info,source_bytes=(path/"orders.csv").stat().st_size,
                splits=splits,times=times,process_peak_mib=peak(),physical=counts,repeat_verified=True,
                directory=ledger.relative_to(root.resolve()).as_posix(),summary=report["summary"])
    dump(cell/"execution.json",record)
    print(cell.name,"reconciled",round(times["total_with_checks"],2),"s",flush=True)


def route(root):
    plan,frozen,lock=verify(root)
    for source in plan["datasets"]:
        for mode in MODES:
            run_cell(root,source,mode,plan,frozen)

def fixture(root):
    import csv
    folder=root/"fixture"
    folder.mkdir()
    source=folder/"cold.csv"
    line=["0001","01","A","P","2024-01-01","2","5","10","USD","EA"]
    with source.open("x",newline="") as f:
        writer=csv.writer(f)
        writer.writerow("po_id line_item_id vendor_code item_code order_date units item_cost total_amount currency uom".split())
        writer.writerows([line,line,["0002"]+line[1:8]+["ZZZ","ZZ"],["0003"]+line[1:5]+["-1"]+line[6:]])
    with patch.object(routing,"ROOT",folder.resolve()/"routes"):
        start=perf_counter()
        r=pipeline.run(source,organization="fixture",dataset="cold",reference=date(2024,1,10))
        folder2=routing.ROOT/r["scope"]/r["batch_id"]
        rows=[json.loads(line) for line in (folder2/"audit.jsonl").read_text().splitlines()]
        require([row["route"] for row in rows]==["flagged","replay","quarantine","quarantine"],"Cold start")
        require(rows[0]["scores"]["risk"] is None,"Missing risk silently replaced")
        dump(folder/"checks.json",dict(seconds=perf_counter()-start,summary=r["summary"],replay=rows[1]))

def compute(root):
    from .research_metrics import analyze_case
    plan,_,_=verify(root)
    result={}
    for name in plan["datasets"]:
        for mode in MODES:
            key=name+"-"+mode
            execution=json.loads((root/key/"execution.json").read_text())
            result[key]=dict(run=execution,**analyze_case(root,execution,plan))
    dump(root/"metrics.json",result)


def medium_fixture(root):
    """Supplemental timing only. No benchmark data or fitted artifacts."""
    import csv
    folder = root/"fixture"
    source = folder/"medium.csv"
    with source.open("x", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow("po_id line_item_id vendor_code item_code order_date units item_cost total_amount currency uom".split())
        for i in range(1000):
            writer.writerow([i+1,"01","A","P","2024-01-01",2,5,10,"USD","EA"])
    with patch.object(routing,"ROOT",folder.resolve()/"medium"):
        start = perf_counter()
        result = pipeline.run(source, organization="fixture", dataset="medium", reference=date(2024,1,10))
        seconds = perf_counter()-start
        require(result["summary"]["routes"] == {"flagged":1000}, "Unexpected cold releases")
        dump(folder/"medium.json",dict(seconds=seconds, summary=result["summary"]))
