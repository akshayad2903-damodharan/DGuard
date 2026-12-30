from datetime import date,datetime,timezone
import json
from pathlib import Path

from dguard.decision_metrics import summarize,detail
from dguard.features import project
from dguard.ingestion import ingest
from dguard.ml_model import contract
from dguard.scoring import policy,components
from dguard.statistics import policy as statistics
from dguard.validation import validate


def main():
    p,stats = policy(),statistics()
    labels = json.loads(Path("data/synthetic/labels.json").read_text())
    dev = {k:v for k,v in labels.items() if v["split"] in ("train","validation")}
    batch = ingest(Path("data/synthetic/orders.csv"),organization="demo",dataset="synthetic").batch
    batch.records = [r for r in batch.records if r.record_id in dev]
    if len(dev)!=42477 or len(batch.records)!=len(dev):
        raise ValueError("Expected original development batch")
    report = {}
    for mode,artifact in [("order","phase5_order"),("retrospective","phase5")]:
        root = Path("reports/ml")/artifact/"evaluate"
        manifest=json.loads((root/"summary.json").read_text())["manifest"]
        if (manifest["contracts"]!=contract() or manifest["config"]["mode"]!=mode or
                manifest["source_batch"]!=batch.metadata["batch_id"]):
            raise ValueError("Incompatible development evidence")
        outcomes={o.record_id:o for o in validate(project(batch,mode),reference=date(2024,12,31))}
        rows=[]
        with (root/"outcomes.jsonl").open(encoding="utf8") as stream:
            for line in stream:
                ml=json.loads(line)
                o=outcomes.pop(ml["record_id"])
                if o.status!=ml["context"]["deterministic"] or ml["threshold"]!=manifest["threshold"]:
                    raise ValueError("Evidence mismatch")
                rows.append((o,components(o,ml,p,stats),dev[o.record_id]))
        if outcomes:
            raise ValueError("Missing outcomes")
        report[mode]={}
        for split in ("validation","train"):
            data=summarize(rows,p,mode,split)
            data["configured"]=detail(rows,p,mode,split)
            report[mode][split]=data
            if split=="validation":
                for k,v in data["policies"].items():
                    print(mode,k,v["TP"],v["FP"],v["flags"],v["uncertainty"],v["suspicious_unheld"])
    folder=Path("reports/decision_research")/datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    folder.mkdir(parents=True)
    (folder/"results.json").write_text(json.dumps(dict(config=p,results=report),indent=2))
    print(folder)


if __name__=="__main__":
    main()
