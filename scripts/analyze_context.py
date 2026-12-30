"""Stream contextual evidence to a private local directory."""
import argparse
from collections import Counter
from datetime import date
import json
from pathlib import Path
from time import perf_counter

import yaml

from dguard.contextual import analyze
from dguard.context_metrics import benchmark
from dguard.ingestion import ingest, pairs
from dguard.rules import read_policy
from dguard.schema_mapping import CONFIG
from dguard.statistics import policy


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("file", nargs="?", type=Path)
    for key in ("organization", "dataset", "sheet"):
        parser.add_argument("--"+key)
    for key in ("schema", "rules", "statistics"):
        parser.add_argument("--"+key, type=Path, default=CONFIG/(key+".yaml"))
    parser.add_argument("--reference", required=True, type=date.fromisoformat)
    parser.add_argument("--output", type=Path, default=Path("reports/context"))
    parser.add_argument("--evaluate", action="store_true")
    args = parser.parse_args()
    start = perf_counter()
    if args.file and not (args.organization and args.dataset):
        raise ValueError("Supply --organization and --dataset for custom files")
    c = policy(args.statistics)
    if c["reference"] == "reviewed":
        raise ValueError("Use analyze with independently reviewed IDs for reviewed mode")
    if args.evaluate and (args.file or c["freeze_after"] != date(2024, 5, 25)):
        raise ValueError("Evaluation requires the original synthetic batch and training cutoff")
    schema = yaml.safe_load(args.schema.read_text(encoding="utf8"))
    rules = read_policy(args.rules)
    loaded = ingest(args.file or Path("data/synthetic/orders.csv"), organization=args.organization or "demo",
                    dataset=args.dataset or "synthetic", sheet=args.sheet, schema=schema)
    if loaded.errors:
        print(json.dumps(dict(file_rejected=loaded.errors)))
        return 2
    batch = loaded.batch
    folder = args.output / batch.metadata["batch_id"]
    folder.mkdir(parents=True, exist_ok=True)
    counts, usage, levels = Counter(), Counter(), Counter()
    complete = 0
    path = folder / "context.jsonl"
    admitted = 0
    with path.open("w", encoding="utf8") as stream:
        for r in analyze(batch, reference=args.reference, config=c, schema=schema, rules=rules):
            counts[r["status"]] += 1
            admitted += r["admitted"]
            complete += r["complete"]
            for name, f in r["features"].items():
                usage[name+"."+f["status"]] += 1
                if f["quality"] != "limited":
                    levels[name+"."+f["level"]] += 1
            stream.write(json.dumps(r, default=str, separators=(",", ":"))+"\n")
    if sum(counts.values()) != len(batch.records):
        raise ValueError("Outcome reconciliation failed")
    report = dict(records=len(batch.records), statuses=counts, usage=usage, levels=levels, complete=complete, admissions=admitted,
                  seconds=round(perf_counter()-start, 3), statistics=c, reference=args.reference,
                  rule_version=rules["version"], schema_version=schema["version"])
    if not counts["normal"] and not counts["anomalous"]:
        report["warning"] = "No assessments. Check dates, freeze_after, comparable support and eligibility."
    if args.evaluate:
        labels = json.loads(Path("data/synthetic/labels.json").read_text(encoding="utf8"),
                            object_pairs_hook=pairs)
        report["metrics"] = benchmark(path, labels)
    report["total_seconds"] = round(perf_counter()-start, 3)
    (folder/"summary.json").write_text(json.dumps(report, default=str, indent=2), encoding="utf8")
    print(json.dumps({k:v for k,v in report.items() if k not in ("statistics","metrics")}, default=str))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, TypeError, KeyError, OSError, yaml.YAMLError) as exc:
        print(json.dumps({"error": str(exc) if type(exc) is ValueError else "Check configuration, files and permissions"}))
        raise SystemExit(2)
