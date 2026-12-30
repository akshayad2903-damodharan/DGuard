"""One-shot independent benchmark. No performance metrics or outcome inspection."""
from hashlib import sha256
from pathlib import Path
import csv
import json
import platform

import numpy
import pandas

from dguard.ingestion import ingest
from dguard.synthetic_data import generate

SEED = 73021
ROOT = Path("data/locked-73021")


def main():
    ROOT.mkdir(exist_ok=False, parents=True)
    rows, truth = generate(seed=SEED)
    orders = ROOT/"orders.csv"
    with orders.open("x", newline="", encoding="utf8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    result = ingest(orders, organization="demo", dataset="locked-73021")
    if result.errors:
        raise ValueError(result.errors)
    labels = {r.record_id:t for r,t in zip(result.batch.records,truth,strict=True)}
    target = ROOT/"labels.json"
    target.write_text(json.dumps(labels),encoding="utf8")
    files = [orders,target,Path("config/settings.yaml"),Path("src/dguard/synthetic_data.py"),
             Path("config/model.yaml"),Path("config/statistics.yaml"),Path("config/rules.yaml")]
    manifest = dict(seed=SEED, organization="demo", dataset="locked-73021",
                    python=platform.python_version(),numpy=numpy.__version__,pandas=pandas.__version__,
                    sha256={str(p):sha256(p.read_bytes()).hexdigest() for p in files})
    (ROOT/"lock.json").write_text(json.dumps(manifest,indent=2),encoding="utf8")
    print("Locked benchmark created",ROOT)


if __name__ == "__main__":
    main()
