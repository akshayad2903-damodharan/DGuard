"""One local procurement batch. Models are never trained here."""
from collections import Counter
from datetime import date
import json
from time import perf_counter

from . import routing
from .decisions import decide, audit
from .features import extract, names
from .ingestion import ingest
from .ml_model import configuration, restore, scores, outcome, contract, location
from .schema_mapping import CONFIG
from .rules import read_policy
from .scoring import policy, components
from .statistics import policy as statistics


def ledger(o):
    if "KEY" in o.rule_ids:
        return None
    values={k:v for k,v in o.record.normalized.items() if v is not None}
    full=routing.digest(values)
    values.pop("delivery_days",None)
    return dict(key=routing.digest(o.scope),order=routing.digest(values),
                retrospective=full,record_id=o.record_id)


def run(source, *, organization,dataset,reference,mode="order",history=None,
        model_config=None,decision_config=CONFIG/"decision.yaml",sheet=None,explicit=None):
    start=perf_counter()
    p=policy(decision_config)
    stats=statistics()
    if mode not in p["modes"]:
        raise ValueError("Select order or retrospective")
    c=configuration(model_config or CONFIG/("model_order.yaml" if mode=="order" else "model.yaml"))
    if c["mode"]!=mode:
        raise ValueError("Use the matching assessment mode and model configuration")
    incoming=ingest(source,organization=organization,dataset=dataset,sheet=sheet,explicit=explicit)
    if incoming.errors:
        routing.failure(incoming.errors)
        raise ValueError("File rejected. Inspect the private batch failure report")
    batch=incoming.batch
    timings=dict(ingestion=perf_counter()-start,validation=0.,scoring=0.,decision=0.,routing=0.)
    meta=batch.metadata
    base_info=dict(config=c,columns=names(c),threshold=None)
    model,info,hist,cutoff=None,base_info,None,reference
    limitation="Missing historical reference"
    if history is not None:
        t=perf_counter()
        loaded=ingest(history,organization=organization,dataset=dataset,sheet=sheet)
        timings["ingestion"]+=perf_counter()-t
        try:
            local=location(c)
            if any(f.resolve()!=f.absolute() for f in (local,local/"manifest.json",local/"forest.joblib")):
                raise ValueError("Linked artifacts are not supported")
            candidate,manifest=restore(c)
            boundary=date.fromisoformat(manifest["cutoff"])
            if (loaded.errors or manifest["scope"]!=[organization,dataset] or
                    loaded.batch.metadata["batch_id"]!=manifest["source_batch"] or
                    boundary>reference or any(r.normalized.get("order_date") and
                    r.normalized["order_date"]<=boundary for r in batch.records)):
                raise ValueError("Incompatible reference or overlapping dates")
            model,info,hist,cutoff=candidate,manifest,loaded.batch,boundary
            limitation=None
        except Exception:
            limitation="Unavailable or incompatible model, source scope, historical file or dates"
    if p["mandatory"] and any(not rule["enabled"] for code,rule in
            read_policy()["rules"].items()
            if code in p["mandatory"]):
        raise ValueError("Mandatory check disabled")
    run_id=routing.digest([p,c,contract(),mode,reference,info.get("sha256"),info["threshold"],
                           meta["batch_id"],batch.mapping.columns,hist.metadata["batch_id"] if hist else None])
    scope=routing.digest([organization,dataset])[:32]
    with routing.publication(meta,run_id) as (root,previous,prior):
        if previous is not None:
            return dict(previous,reused=True)
        outcomes=[]
        t=perf_counter()
        path=root/"context.jsonl"
        with path.open("x",encoding="utf8") as stream:
            rows=extract(batch,c,cutoff,reference,stream,hist,outcomes,timings)
        timings["context"]=perf_counter()-t-timings["validation"]
        t=perf_counter()
        try:
            predictions=scores(rows,model,info)
        except Exception:
            model=None
            limitation="Inference failed. Verify model compatibility."
            predictions=scores(rows,None,info)
        timings["inference"]=perf_counter()-t
        originals={r.record_id:r for r in batch.records}
        decisions,routes,priorities,reviews=Counter(),Counter(),Counter(),Counter()
        timestamp=routing.now()
        with routing.Routes(root) as writer,path.open(encoding="utf8") as stream:
            for row,o,score,line in zip(rows,outcomes,predictions,stream,strict=True):
                t=perf_counter()
                entry=ledger(o)
                if entry and entry["key"] in prior and o.status!="conflict":
                    old=prior[entry["key"]]
                    code="REPLAY" if old[mode]==entry[mode] else "CONFLICT"
                    o.duplicate(code,old["record_id"])
                ml=outcome(row,score,info,json.loads(line),model is None)
                x=components(o,ml,p,stats)
                timings["scoring"]+=perf_counter()-t
                t=perf_counter()
                d=decide(o,x,p,mode)
                record=audit(o,ml,x,d,p,timestamp,info)
                if limitation:
                    record["limitations"].append(limitation)
                decisions[d["decision"]]+=1
                routes[d["route"]]+=1
                if d["priority"]:
                    priorities[d["priority"]]+=1
                if d["review"]:
                    reviews[d["review"]]+=1
                timings["decision"]+=perf_counter()-t
                t=perf_counter()
                writer.route(originals[o.record_id],o,record,entry)
                timings["routing"]+=perf_counter()-t
            writer.finish(set(originals))
        n=len(batch.records)
        if sum(decisions.values())!=n or sum(routes.values())!=n:
            raise ValueError("Decision totals do not reconcile")
        summary=dict(total=n,decisions=decisions,routes=routes,priorities=priorities,reviews=reviews,
                     queue_over_budget=max(0,routes["flagged"]-p["review_budget"]),model_issue=limitation)
        routing.write(root/"summary.json",summary)
        timings["total_before_publish"]=perf_counter()-start
        manifest=dict(run=run_id,scope=scope,batch_id=meta["batch_id"],source=meta,reference=str(reference),
                      assessed_at=timestamp,mode=mode,policy=p,contracts=contract(),statistics=stats,
                      model=info,summary=summary,seconds=timings)
        routing.write(root/"manifest.json",manifest)
    return manifest
