"""Three independent commands sharing a chronological feature extraction pass."""
import argparse
from collections import Counter
from datetime import date
import json
from pathlib import Path
from time import perf_counter

import numpy as np
import yaml

from dguard.features import extract, names
from dguard.ingestion import ingest, pairs
from dguard.ml_metrics import calibrate, compare, describe
from dguard.ml_model import configuration, fit, outcome, restore, save, scores
from dguard.schema_mapping import CONFIG


def read(path, args):
    result = ingest(path, organization=args.organization, dataset=args.dataset, sheet=args.sheet)
    if result.errors:
        raise ValueError("Ingestion failed: "+" ".join(result.errors))
    return result.batch


def experiment(rows, c, cutoff, labels, root, report):
    val = [r for r in rows if labels[r.key]["split"]=="validation" and r.deterministic=="passed"]
    truth = [labels[r.key] for r in val]
    y = np.array([l["category"]=="suspicious" for l in truth])
    train = [r for r in rows if labels[r.key]["split"]=="train"]
    report["training_partition"] = len(train)
    report["training_passed"] = sum(r.deterministic=="passed" for r in train)
    report["experiments"] = {}
    for features in ("core","band","extended"):
        for training in ("eligible","screened"):
            variant = c | dict(features=features, training=training)
            model, info = fit(train,variant,cutoff)
            t = perf_counter()
            score = scores(val,model,info)
            inference = perf_counter()-t
            threshold = calibrate(y,score,c["target_recall"])
            key = features+"-"+training
            detail = describe(y, score>=threshold, np.isfinite(score), truth,
                              np.nan_to_num(score,nan=-1),root/(key+"-pr.csv"))
            report["experiments"][key] = dict(**detail, threshold=threshold, trained=info["trained"],
                excluded=len(train)-info["trained"], fit_seconds=info["fit_seconds"],
                preprocessing_seconds=info["preprocessing_seconds"], inference_seconds=inference)
            if features==c["features"] and training==c["training"]:
                info["threshold"] = threshold
                info["calibration"] = "validation precision at recall floor"
                chosen = model, info
                report["validation"] = compare(val,truth,score,threshold,root,"validation")
    return chosen


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["train","score","evaluate"])
    parser.add_argument("--file",type=Path)
    parser.add_argument("--history",type=Path)
    parser.add_argument("--sheet")
    parser.add_argument("--organization")
    parser.add_argument("--dataset")
    parser.add_argument("--config",type=Path,default=CONFIG/"model.yaml")
    parser.add_argument("--cutoff",type=date.fromisoformat)
    parser.add_argument("--reference",type=date.fromisoformat,required=True)
    args = parser.parse_args()
    start = perf_counter()
    c = configuration(args.config)
    research = args.action=="evaluate"
    scoring = args.action=="score"
    if research:
        if args.file or args.history or args.cutoff or args.organization or args.dataset:
            raise ValueError("Evaluation uses the fixed original development benchmark")
        args.file = Path("data/synthetic/orders.csv")
        args.organization, args.dataset = "demo","synthetic"
        args.cutoff = date(2024,5,25)
    elif not all([args.file,args.organization,args.dataset]) or (not scoring and not args.cutoff):
        raise ValueError("Supply --file --organization --dataset and a training --cutoff")
    if args.action == "train" and c["artifact"] in ("phase5","phase5_order"):
        raise ValueError("Use a private config with a distinct artifact name to preserve benchmark models")
    root = Path("reports/ml")/c["artifact"]/args.action
    root.mkdir(parents=True,exist_ok=True)
    batch = read(args.file,args)
    scope = [args.organization,args.dataset]
    history = None
    unavailable = False
    report = {}
    if scoring:
        if not args.history:
            raise ValueError("Supply the original --history file for frozen references")
        history = read(args.history,args)
        try:
            model,info = restore(c)
            if info["scope"]!=scope or history.metadata["batch_id"]!=info["source_batch"]:
                raise ValueError("Use the original historical file, organization and dataset")
            args.cutoff = date.fromisoformat(info["cutoff"])
        except Exception as exc:
            unavailable = True
            model,info = None,dict(config=c,columns=names(c),threshold=c["threshold"])
            report["error"] = "Check local artifact, configuration and original historical batch: "+type(exc).__name__
            args.cutoff = args.cutoff or args.reference
            history = None
    if research:
        labels = json.loads(Path("data/synthetic/labels.json").read_text(),object_pairs_hook=pairs)
        if set(labels)!={r.record_id for r in batch.records}:
            raise ValueError("Synthetic IDs do not match")
        batch.records = [r for r in batch.records if labels[r.record_id]["split"] in ("train","validation")]

    if args.cutoff > args.reference:
        raise ValueError("Reference date must not precede the training cutoff")
    before = perf_counter()
    evidence = root/"evidence.jsonl"
    with evidence.open("w",encoding="utf8") as stream:
        rows = extract(batch,c,args.cutoff,args.reference,stream,history)
    report["feature_seconds"] = perf_counter()-before
    if not scoring:
        model,info = experiment(rows,c,args.cutoff,labels,root,report) if research else fit(rows,c,args.cutoff)
        info.update(scope=scope,source_batch=batch.metadata["batch_id"],reference=str(args.reference))
        save(model,info)
        model,info = restore(c)
        report["manifest"] = info
    before = perf_counter()
    predictions = scores(rows,model,info)
    report["inference_seconds"] = perf_counter()-before
    if research:
        train = [i for i,r in enumerate(rows) if labels[r.key]["split"]=="train" and r.deterministic=="passed"]
        report["train_in_sample"] = compare([rows[i] for i in train],[labels[rows[i].key] for i in train],
                                              predictions[train],info["threshold"],root,"train")
    counts = Counter()
    with evidence.open(encoding="utf8") as stream, (root/"outcomes.jsonl").open("w",encoding="utf8") as output:
        for r,score,line in zip(rows,predictions,stream,strict=True):
            record = outcome(r,score,info,json.loads(line),unavailable)
            counts[record["status"]] += 1
            output.write(json.dumps(record, separators=(",",":"))+"\n")
    if not np.isfinite(predictions).any():
        report.setdefault("error","No scores. Check historical coverage, dates and compatible groups")
    if args.action=="score" and not unavailable:
        report["training_fingerprint"] = info["training_fingerprint"]
    report.update(statuses=counts,total=len(rows),elapsed=perf_counter()-start)
    import sys
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        class Counters(ctypes.Structure):
            _fields_ = [("size",wintypes.DWORD),("faults",wintypes.DWORD)] + [
                (name,ctypes.c_size_t) for name in ("peak","current","a","b","c","d","e","f")]
        memory = Counters()
        memory.size = ctypes.sizeof(memory)
        if ctypes.windll.psapi.GetProcessMemoryInfo(wintypes.HANDLE(-1),ctypes.byref(memory),memory.size):
            report["peak_working_set_mib"] = memory.peak / 2**20
    (root/"summary.json").write_text(json.dumps(report,indent=2),encoding="utf8")
    print(root, counts, report["elapsed"],report.get("error",""))
    return 2 if "error" in report else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError,ValueError,KeyError,TypeError,yaml.YAMLError) as exc:
        print(json.dumps({"error":str(exc) if type(exc) is ValueError else "Check files and configuration"}))
        raise SystemExit(2)
