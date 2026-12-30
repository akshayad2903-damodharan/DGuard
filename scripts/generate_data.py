"""Local synthetic generation and profiling entry point."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
from time import perf_counter

from dguard.ingestion import ingest
from dguard.profiling import profile
from dguard.synthetic_data import generate


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile-only", action="store_true")
    parser.add_argument("--output", type=Path, default=Path("data/synthetic"))
    args = parser.parse_args()
    folder = args.output
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "orders.csv"
    start = perf_counter()
    if not args.profile_only:
        rows, truth = generate()
        with path.open("w", encoding="utf8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        print(f"Generation including CSV write: {perf_counter()-start:.3f}s")
        del rows
    result = ingest(path, organization="demo", dataset="synthetic")
    if result.errors:
        raise SystemExit(result.errors)
    batch = result.batch
    if not args.profile_only:
        labels = {r.record_id: label for r, label in zip(batch.records, truth, strict=True)}
        (folder / "labels.json").write_text(json.dumps(labels), encoding="utf8")
        for field in ("category", "severity", "split"):
            print(field, Counter(x[field] for x in truth))
        print("types", Counter(t for x in truth for t in x["types"]))
        print("events", Counter(t for x in truth for t in x["events"]))
    report = profile(batch)
    report["batch_id"] = batch.metadata["batch_id"]
    (folder / "profile.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    h = report["history"]
    print("records, columns, dates, pairs", report["records"], report["column_count"],
          report["dates"], len(report["pairs"]))
    print("history", {k: v for k, v in h.items() if k != "prior_counts"})
    for lo, hi in [(0, 1), (1, 5), (5, 20), (20, 50), (50, 100), (100, float("inf"))]:
        print(lo, hi, sum(n for size, n in h["prior_counts"].items() if lo <= size < hi))
    print(f"Total: {perf_counter()-start:.3f}s")


if __name__ == "__main__":
    main()
