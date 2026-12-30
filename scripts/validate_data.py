"""Local validation with optional, separate full-dataset diagnostics."""
import argparse
from datetime import date
import json
from pathlib import Path
from time import perf_counter

import yaml

from dguard.diagnostics import coverage, evaluate
from dguard.ingestion import ingest, pairs
from dguard.rules import read_policy
from dguard.schema_mapping import CONFIG
from dguard.validation import validate, summarize


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("file", nargs="?", type=Path)
    parser.add_argument("--organization")
    parser.add_argument("--dataset")
    parser.add_argument("--sheet")
    parser.add_argument("--reference", type=date.fromisoformat, required=True)
    parser.add_argument("--schema", type=Path, default=CONFIG / "schema.yaml")
    parser.add_argument("--rules", type=Path, default=CONFIG / "rules.yaml")
    parser.add_argument("--output", type=Path, default=Path("reports/validation"))
    parser.add_argument("--evaluate", action="store_true")
    args = parser.parse_args()
    start = perf_counter()
    if args.file and not (args.organization and args.dataset):
        raise ValueError("Provide --organization and --dataset for custom files")
    schema = yaml.safe_load(args.schema.read_text(encoding="utf8"))
    config = read_policy(args.rules)
    source = args.file or Path("data/synthetic/orders.csv")
    result = ingest(source, organization=args.organization or "demo",
                    dataset=args.dataset or "synthetic", sheet=args.sheet, schema=schema)
    if result.errors:
        print(json.dumps({"file_rejected": result.errors}))
        return 2
    batch = result.batch
    started = perf_counter()
    outcomes = validate(batch, reference=args.reference, schema=schema, config=config)
    seconds = perf_counter() - started
    report = dict(**summarize(outcomes), validation_seconds=round(seconds, 3),
                  batch_id=batch.metadata["batch_id"], reference=args.reference,
                  schema_version=schema["version"], rules_version=config["version"],
                  coverage=coverage(batch, outcomes))
    if args.evaluate:
        labels = json.loads(source.with_name("labels.json").read_text(encoding="utf8"),
                            object_pairs_hook=pairs)
        report["full_dataset_diagnostic"] = evaluate(outcomes, labels)
    folder = args.output / batch.metadata["batch_id"]
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "outcomes.jsonl").open("w", encoding="utf8") as stream:
        for o in outcomes:
            print(json.dumps(o.export(), default=str), file=stream)
    report["elapsed_seconds"] = round(perf_counter() - start, 3)
    text = json.dumps(report, indent=2, default=str)
    (folder / "summary.json").write_text(text, encoding="utf8")
    print(text)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, yaml.YAMLError, KeyError, TypeError, ValueError) as error:
        message = str(error) if type(error) is ValueError else "Check inputs, labels and configuration"
        print(json.dumps({"error": message}))
        raise SystemExit(2)
