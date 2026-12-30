# DGuard

Phase 2 provides procurement ingestion, normalization, synthetic experiments
and descriptive profiling. See [PROJECT_SPEC.md](PROJECT_SPEC.md) for later
validation, modelling and deployment phases.

## Run locally

From the Git root containing pyproject.toml in PowerShell, use the existing
Python 3.12 environment. Leave the independent DGuard subfolder untouched.

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
.\.venv\Scripts\python.exe scripts\generate_data.py
.\.venv\Scripts\python.exe scripts\generate_data.py --profile-only
.\.venv\Scripts\python.exe -m pytest -q
```

The editable install uses the repository config directory. Direct runtime
dependencies are pinned to the tested versions. Generation replaces orders.csv,
labels.json and profile.json under ignored data/synthetic/. Use --output with
a separate, dedicated directory to keep another run. Profiling alone reads
orders.csv and replaces only profile.json. Keep real inputs and sensitive
profiles outside Git. Profiles contain identifiers.

## Import an order batch

```python
from dguard.ingestion import ingest
from dguard.schema_mapping import load
from dguard.profiling import profile

schema = load("schema")
# Only when contractually guaranteed for absent columns
# schema["defaults"] = {"currency": "INR", "unit_of_measure": "EA"}
result = ingest("data/synthetic/orders.csv", organization="demo",
                dataset="synthetic", schema=schema)
if result.errors:
    raise ValueError(result.errors)
report = profile(result.batch)
```

Use a local path or a seekable binary upload with a name or filename argument.
Text streams are re-encoded as UTF-8. Use a separate organization and dataset
for each source. This namespaces IDs but provides no access control. Each
in-memory batch keeps filename, SHA-256, UTC arrival, schema version, mapping,
defaults and keys. Keep original bytes in approved storage for long-term replay.
Record IDs combine the scoped content hash (including selected sheet name)
and one-based logical data position excluding headers. Edited files receive
new IDs. Reuse the same bytes and scope to join evaluation labels.

- CSV uses UTF-8, optional BOM, comma separators and a header. Uneven rows
  reject the file. JSON uses a UTF-8 array of flat objects with unique keys.
  Missing properties become missing fields when the column exists elsewhere.
- XLSX uses the first worksheet or sheet="Orders" by name. Use a header in
  row one. Formula and error cells reject the selected sheet. Macros are never
  run. Use text cells for codes. Formatting cannot restore lost leading zeros.
- Settings limit bytes, decompressed workbook size and records. This is an
  in-memory loader for bounded local data. JSON is parsed before counting.
  Keep untrusted uploads isolated. Treat raw spreadsheet text as untrusted.
- Header case, spaces, hyphens and underscores normalize for matching.
  Vendor Code maps to supplier_id. Pass explicit={"Partner": "supplier_id"}
  for an exact source header override. Conflicts reject the batch. Extra
  columns survive in raw only. See config/schema.yaml for aliases and keys.
- Each record has raw, normalized and issues. For example, raw Vendor Code
  "007", item_cost "12.30" and currency " inr " become supplier_id "007",
  unit_price Decimal("12.30") and currency "INR". Blank or failed conversions
  become None with an issue. No imputation, currency exchange or unit conversion.
  Use YYYY-MM-DD or Excel dates at midnight and plain decimal numbers without
  grouping separators. Currency and unit codes are trimmed and uppercased.
  Gross total excludes separate discounts and taxes. Presence of a parseable
  value says nothing about business validity.

## Synthetic benchmark

Edit config/settings.yaml for scale, seed, rate, time split and history threshold.
Use positive counts, at least four suppliers and products, and enough days
and examples to populate each split. Very small samples can miss rare cases.
The benchmark starts in January 2023. Each order has one line except injected
key conflicts. Products have stable units and INR prices, two frequent vendors
and a sparse vendor. Supplier effects, gradual drift, seasonal orders, volume
discounts and price steps create legitimate variation. Held-back entities
enter in the test period. Novelty events describe cohorts, including repeated
orders from those entities.

Randomly chosen positions cycle through seven error and five suspicious types.
Errors alter fields or reuse a same-day clean key with changed quantity and
recomputed amount. Without an available same-day source the generator uses
a wrong total instead. Only the injected copy is labelled erroneous.
Suspicious examples change prices, volume, delivery, supplier pairing or
combine bulk volume with ordinary pricing. Totals remain consistent. Some
price cases also have slow delivery. Severity describes injection strength,
not verified harm. Legitimate events can overlap.

Labels are separate JSON objects keyed by record ID. Never use them as inputs.
The generated_date and split fields are evaluation metadata. Whole days stay
together, even with corrupted visible dates. No real-data split is inferred.
Profiles count distinct earlier business keys by supplier, product, currency
and unit, excluding the current key and same-day orders. Rows lacking a date
or grouping key are unavailable. Counts include unreviewed history and must
not feed a model. Delivery outcomes are retrospective only.
