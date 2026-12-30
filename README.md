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

## Phase 3 deterministic checks

From the repository root in PowerShell, use an explicit reference date.

```powershell
.\.venv\Scripts\python.exe scripts\validate_data.py --reference 2024-12-31
.\.venv\Scripts\python.exe scripts\validate_data.py --reference 2024-12-31 --evaluate
.\.venv\Scripts\python.exe scripts\validate_data.py "C:\private\orders.xlsx" --organization acme --dataset procurement --sheet Orders --schema config\schema.yaml --rules config\rules.yaml --reference 2024-12-31
.\.venv\Scripts\python.exe -m pytest -q
Get-Content reports\validation\*\summary.json
Get-Content reports\validation\*\outcomes.jsonl -TotalCount 1
```

Successful runs write summary.json and outcomes.jsonl under reports/validation/<batch_id>.
The same batch replaces its reports. Use --output to separate policy runs or
choose private storage. Outcomes include business keys and amounts. Restrict
access and avoid sharing reports. File rejection produces JSON and exit 2.
A completed run exits 0 even when individual rows fail.

rules.py checks the versioned safe YAML policy before validation.py inspects
Bronze rows. Keep quoted ISO date limits and decimal tolerance strings.
Change the policy version when editing. IDs and field bindings are fixed.
REQUIRED, TYPE and KEY enforce nonblank values, successful finite conversions
and complete schema keys. These and CONFLICT are mandatory critical checks.
REPLAY is mandatory informational. Other checks default to critical and support
warning or informational severity. Disabled checks cannot raise violations.

- QUANTITY and PRICE support inclusive bounds with no default maximum.
  Quantities may be fractional. Explicit allow_zero permits free lines.
  returns permits negative quantity with signed gross and no adjustments.
  Quantity bounds apply to magnitude. Mixed credit conventions, amendments
  and tax-inclusive source totals need a separate agreed contract.
- CODE_FORMAT checks syntax. SUPPORTED lists units and currency precision.
  Only trim and uppercase codes. Extend the lists for other contracts.
- GROSS rounds the exact Decimal product once using currency precision
  and ROUND_HALF_UP by default. Compare the unmodified reported gross to
  the rounded product with inclusive absolute tolerance (default zero).
  ROUND_HALF_EVEN and ROUND_DOWN are also available. ADJUSTMENT checks
  signs, discount ceiling and net payable. Absent optional adjustments
  contribute zero. Invalid inputs remain TYPE issues.
- DATE checks inclusive bounds and optional future_days relative to --reference.
  Null allows scheduled orders. DELIVERY checks nonnegative whole days.
  See the ingestion section for supported formats.

duplicates.Registry compares normalized canonical fields within organization,
dataset and configured key. Unknown extras do not distinguish versions.
Conversion failures include original content in comparisons. Identical repeats
retain a related ID and are excluded. Disagreement holds every version unless
an independently reviewed outcome was seeded with registry.register(outcome,
trust=True). A trusted match is a replay. Divergent incoming rows are conflicts.
Reuse one Registry via validate(..., registry=registry) across related batches
with a fixed policy and schema. Earlier outcomes can change when conflicts
arrive. Recompute candidates and summaries after all batches. Each CLI call
starts fresh. No durable registry, automatic trust promotion or publication.

Primary statuses are conflict or replay first, then failed, warning or passed.
Informational findings alone pass. not_evaluated is reserved for pending work.
Critical issue totals can overlap duplicate statuses. candidates(outcomes)
returns deterministic-pass reference candidates including warning-only rows.
They may still contain contextual anomalies. Coverage is descriptive within
a single batch. It counts distinct eligible keys on strictly earlier order
dates by supplier, product, currency and unit. It does not reconstruct arrival
times or historical review decisions.

--evaluate reads sibling labels.json only after validation and coverage.
It verifies the exact record ID set. Failed and conflict rows are positives,
confirmed errors are the target, and legitimate counterparts count as false
positives. Per-type counts are [held, labelled] and may overlap. These are
full-sample synthetic diagnostics. Reserve held-out research claims for later.

## Phase 4 contextual statistics

Run the existing benchmark from the editable checkout in PowerShell.

```powershell
.\.venv\Scripts\python.exe scripts\analyze_context.py --reference 2024-12-31
.\.venv\Scripts\python.exe scripts\analyze_context.py --reference 2024-12-31 --evaluate
.\.venv\Scripts\python.exe -m pytest -q
Get-Content reports\context\*\summary.json
Get-Content reports\context\*\context.jsonl -TotalCount 1
```

For a separate chronological batch, copy config/statistics.yaml and change
freeze_after to your training cutoff (quoted ISO date) or null for rolling
admissions. Use a private output folder. Supply enough earlier history in the
same file. Use --sheet for XLSX. CSV and flat records JSON work identically.

```powershell
.\.venv\Scripts\python.exe scripts\analyze_context.py C:\private\orders.csv --organization acme --dataset orders --reference 2026-12-30 --schema config\schema.yaml --rules config\rules.yaml --statistics C:\private\statistics.yaml --output C:\private\reports
```

Every run writes summary.json and context.jsonl beneath the batch ID, replacing
the previous run there. Use separate output directories to retain comparisons.
Protect the evidence file because it contains prices and identifiers. Each
feature inherits record ID, date and version from its enclosing outcome.
A zero-support warning means the file needs more earlier comparable rows or
a suitable cutoff. A future-only batch cannot initialize a frozen baseline.

### Time, reference selection and evidence

contextual.analyze groups by order day and validates each day with a shared
scoped registry. The synthetic experiment assumes order-day arrival. A day's
conflicts affect that day's duplicate decisions. Earlier output stays fixed.
Conflicted earlier keys stop contributing on following days. Undated failures
are processed last without entering history. Real late arrivals require actual
availability timestamps. The CLI reference date controls deterministic policy,
not the statistical lookback.

History indexes separate organization, dataset, currency and unit. Numeric
features require 20 observations. Price uses 365 earlier days and quantity
730, first supplier-product then product if product_fallback is enabled.
Never pool raw category prices. Optional quantity_band splits price references
below versus at/above a configured quantity within each level if supported.
It is off by default. Delivery uses 730 days, exact then supplier. This
retrospective benchmark measures completed orders. An order with reported
duration enters comparisons only after its inferred delivery day. Missing
duration contributes no delivery measurement. Order-time applications must
omit actual delivery from the target. feature_vector excludes it by default.
The benchmark has no reliable multi-year seasonal adjustment.

Deterministic passes are unreviewed candidates. Under screened policy, normal
and insufficient-history records can seed provisional history. Alerts, replays,
conflicts, failures and by default warnings cannot. This bootstrap may admit
undetected anomalies and preferentially retain ordinary orders. Median and MAD
limit but cannot eliminate this bias. Setting allow_warnings changes admission.
The default freezes new admissions after 2024-05-25, including the inferred
delivery cutoff. Windows still age and later conflicts can revoke evidence.
Rolling mode can drift. For independently verified data set reference to
reviewed and pass reviewed_ids to analyze from Python. Only supply reviews
known by admission time. The caller owns review provenance. No automatic trust.

### Mathematics and outcomes

For ordered finite values use linear quantiles at index (n-1)p. With median m,
MAD = median(abs(x_i-m)), modified z = 0.67448975*(x-m)/MAD and relative
change = (x-m)/abs(m) when m is nonzero. IQR = Q3-Q1. Both abs(z)>3.5
and a value outside [Q1-1.5 IQR,Q3+1.5 IQR] are required for one numerical
alert. When either dispersion is zero use abs(x-m)>max(absolute,relative*abs(m)).
The price, quantity and delivery tolerances are configured separately.
Threshold equality is consistent. Decimal arithmetic uses 512 working digits
and 28 for displayed ratios. Values beyond 100 significant digits or adjusted
exponent magnitude 100 are unavailable. Undefined ratios are null.

Relationship frequency is observed supplier-product count divided by compatible
product count over 730 days, without smoothing. Require 40 product and 10
supplier observations. A previously observed share below 2.5% triggers rarity.
A new pair alone never triggers. Unseen supplier or product identity uses the
source-wide window and yields insufficient relationship evidence.
One anomalous feature suffices. Otherwise min_features (default two) supported
features are required for normal. Inspect complete, assessed and per-feature
statuses for partial evidence. No aggregate risk score or downstream decision.

### Research protocol

Use the original splits. Training is chronological warm-up. Configuration
defaults were fixed before validation, without optimizing on test labels.
--evaluate joins labels after assessment and checks all IDs. Compare rules only
(no additional contextual alerts among eligible rows) with statistics on
identical eligible populations. Inclusive metrics count insufficient positives
as misses. Assessed metrics restrict to normal and anomalous. hits_total counts
row alerts by overlapping labels, not just the matching detector. Full novelty
audit includes test cohorts, so their behavior has been inspected. Test positive
detection metrics are reserved for Phase 7. Do not tune using that audit.
The detector overflags legitimate bulk orders, may miss new pair injections,
and can lag seasonal shifts. Treat alerts as review candidates only.

## Phase 5 Isolation Forest

Use Python 3.12 and the existing editable environment. The forest and imputer
are local. The following PowerShell commands reproduce the development runs.

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
.\.venv\Scripts\python.exe scripts\model.py evaluate --reference 2024-12-31
.\.venv\Scripts\python.exe scripts\model.py evaluate --reference 2024-12-31 --config config\model_order.yaml
.\.venv\Scripts\python.exe -m pytest -q
Get-Content reports\ml\phase5\evaluate\summary.json -Raw
Get-Content reports\ml\phase5\evaluate\outcomes.jsonl -TotalCount 1
Import-Csv reports\ml\phase5\evaluate\validation-forest-pr.csv | Select-Object -First 5
```

### Separate private training and scoring

Use a dedicated local config and artifact name for each source and version.
Use order mode for orders placed today. Use retrospective mode only with
completed records as of the reference date. Choose your own cutoff. Only use
training history that was available then. Example commands assume the private
files already exist and incoming dates are later than the cutoff.

```powershell
(Get-Content config\model_order.yaml) -replace 'artifact: phase5_order','artifact: acme_orders_v1' | Set-Content C:\private\orders_model.yaml -Encoding ascii
.\.venv\Scripts\python.exe scripts\model.py train --config C:\private\orders_model.yaml --file C:\private\history.csv --organization acme --dataset orders --cutoff 2025-12-31 --reference 2025-12-31
.\.venv\Scripts\python.exe scripts\model.py score --config C:\private\orders_model.yaml --file C:\private\incoming.xlsx --sheet Orders --history C:\private\history.csv --organization acme --dataset orders --reference 2026-03-31
```

CSV, XLSX and records JSON use the current canonical ingestion contract. If both
inputs are XLSX, use matching sheet names or first sheets. The original history
bytes, scope and selected sheet must match training. Training uses the local
config threshold (0.60 initially). Only benchmark evaluate calibrates it.
The score command reconstructs historical context from the original history
through the cutoff without refitting. A new-only file cannot seed history.
Keep row dates strictly after cutoff for scoring. Very stale history may leave
no comparable evidence. Reports in reports/ml/<artifact>/<action> and models
in models/<artifact> are replaced on reruns. These ignored folders contain
sensitive data. Use approved private storage, including for synced workspaces.

Only use trusted, locally generated joblib bundles. Python deserialization
can execute code. A matching SHA-256 detects corruption but cannot authenticate
a malicious replacement of both manifest and model. Never accept an uploaded
model or external model directory. Restore checks versions, configuration,
contracts, hash and ordered features. Missing or incompatible models yield
model_unavailable for otherwise eligible rows. Exit 2 indicates a failed run
or no usable scores. Inspect summary and errors before consuming outcomes.

### Features and reference time

features.py calls the existing Phase 4 evidence engine once per run, adding
a separate quantity band comparison without changing historical admissions.
The original Phase 4 policy remains intact. Chronological day grouping
excludes same-day and future evidence. Training replay ends new admissions
at cutoff. Context is recomputed for inference. A later conflict can revoke
an earlier key prospectively and exclude it from fitting if known by cutoff,
without rewriting earlier feature evidence. Orders are assumed to arrive on
their order date. There is no source arrival timestamp or durable registry.

Primary research uses completed orders. Delivery is assumed available on
order date plus delivery_days. Historical admission and model fit wait for
that evidence. Missing optional durations are allowed. Validation diagnostics
represent completed orders as of the reference date. Order mode removes
delivery from normalized rows, conversion issues and raw comparison data
before validation, replay detection and reference admission. Its statistical
comparison disables the delivery detector. Evaluate each mode separately.

The numeric matrix uses float64, with float32 conversion inside the forest.
Decimal inputs remain intact at the validation and evidence boundary.
S(x) = sign(x) * log1p(abs(x)). Missing or nonfinite model values remain NaN
until preprocessing. No IDs, split, labels, event types or final detector
verdicts are features. The ordered schema is assembled as follows.

| Feature | Definition and availability |
|---|---|
| price, volume, duration | S(modified Z) for supported price, quantity and retrospective delivery. Use S(relative change) if MAD gives no Z. Missing if both are undefined. |
| share | Pair count / compatible product count when relationship support suffices. Zero is a real observed absence of a pairing. |
| band_price | Band and extended variants add S(relative price change) using 20 earlier compatible observations on the same side of 100 quantity units. Exact then product fallback. Otherwise missing. |
| pair_n, supplier_n, product_n | Extended adds log1p of observed comparable support for each relationship group. |
| new_pair, new_supplier, new_product | Extended binary indicators from the earlier identity and pairing evidence. |
| price_fallback, volume_fallback | Extended binary indicators for broader supported comparisons. |
| *_missing | Extended binary missingness indicators for price, volume, share, band_price and retrospective duration. |

Two supported numerical deviations are required before scoring. Share and
band evidence cannot bypass this gate. Missing constant-zero relative changes
remain undefined. Remove columns with fewer than two distinct finite training
values, then fit median imputation on the remaining training columns only.
Inference reuses that exact ordering and the fitted imputer. Core uses price,
volume, share and optional duration. The manifest records actual kept columns.

### Model and evaluation

Each isolation tree recursively selects a random feature and split within
the observed range. Points isolated in fewer steps tend to be unusual. The
ensemble score uses depth plus the expected remaining path in a non-singleton
leaf, normalized by the expected path for a subsample. In the usual notation
s = 2^(-mean(path)/c(sample_size)). scikit-learn score_samples is lower for
more unusual records. decision_function = score_samples - offset_. predict
uses that zero boundary (-1 outlier, +1 inlier). Here anomaly_score is
-score_samples and alerts use >= the stored custom threshold. It is an
uncalibrated ranking. Context explanations describe comparisons, not causal
tree attribution. No business routing is implemented.

Use seed 42, 200 trees, 256 samples per tree without replacement, all features
available per tree, contamination auto. Fit six combinations of core, band
and extended with eligible and screened training. Eligible means deterministic
pass, sufficient evidence, no known unresolved conflict and completed by
cutoff. Screened also requires statistical normality. Neither pool is independently
reviewed. Only train records fit the pipeline. The preselected primary is
core eligible. Use validation labels to maximize precision subject to recall
>= 0.75, breaking ties by recall. If infeasible take maximum available recall.
This is supervised threshold selection for an unsupervised fit. Freeze the
manifest threshold before testing. Training metrics are in-sample. Validation
metrics are calibration results, not unbiased generalization estimates.

Rules issue no additional alerts on deterministic passes. The band statistics
variant substitutes supported band price evidence, retaining unconditioned
price when unsupported. It makes no discount assumption. Either/both use
the union/intersection of unchanged statistics and forest alerts. Inclusive
metrics keep abstentions as non-alerts, assessed-only metrics exclude them.
Average precision uses continuous forest scores, binary ranks for Boolean
policies and a bottom tied rank for abstentions. Curve CSV files contain
threshold, precision and recall. Budget comparison takes the highest scores
up to the statistical alert count with stable input ties. Equivalent recall
uses the first score cutoff reaching the statistical hit count. The latter
is a diagnostic, not a chosen deployment threshold. Cohorts may overlap.

### Locked protocol

The original test-only novelty cohorts were inspected in Phase 4. Phase 5
does not report test detection metrics. The separate seed 73021 benchmark
was generated once by scripts/lock_benchmark.py using unchanged settings.
The script refuses an existing destination. Preserve data/locked-73021/lock.json
and verify its file digests before use. It is a procedural lock, not immutable
storage. No performance inspection before Phase 7. Freeze the approach and
thresholds first. Construct history and fit using only that seed's chronological
training records with its own training boundary. Apply the frozen thresholds
without retuning and evaluate the final chronological test once. Report
original and independent results separately. Neither replaces real validation.

## Phase 6 local reliability gate

Use the existing Python 3.12 environment from the checkout root. No extra
packages are needed. A cold start keeps structurally valid rows for review.

```powershell
.\.venv\Scripts\python.exe scripts\run_pipeline.py --file C:\private\incoming.csv --organization acme --dataset orders --reference 2026-03-31 --history C:\private\history.csv --model-config C:\private\orders_model.yaml --decision-config config\decision.yaml
.\.venv\Scripts\python.exe scripts\run_pipeline.py --file data\decision_validation.csv --history data\synthetic\orders.csv --organization demo --dataset synthetic --reference 2024-12-31
.\.venv\Scripts\python.exe scripts\run_pipeline.py --file data\decision_demo.csv --history reports\ml\local_demo\history.csv --organization demo --dataset local --reference 2024-01-23 --mode retrospective --model-config reports\ml\local_demo\local.yaml
.\.venv\Scripts\python.exe scripts\evaluate_decisions.py
.\.venv\Scripts\python.exe -m pytest -q
```

The two local demo commands use ignored files already prepared in this workspace.
The 7,501-row file is the validation split exported in original CSV order.
The 28-row fixture appends a replay, wrong gross, bulk case and unseen product
to the Phase 5 local demo. Identical requests return their existing manifest.
Evaluation reads saved development outcomes only, checks source and configuration
identity and writes a new timestamped reports/decision_research directory.
The original synthetic history file is needed for its Phase 5 batch fingerprint.
Only dated rows through training cutoff enter history. Do not run live scoring
on the original full benchmark or the locked benchmark during development.

### Processing and policy

run_pipeline defaults to order mode. Explicitly pass --mode retrospective
for completed orders. Use --sheet for XLSX. CSV and JSON use the same
canonical aliases. Use the Python run(..., explicit=...) argument for custom
incoming header mappings. Use a compatible model trained separately as
described in Phase 5. Supply its original history bytes, scope and sheet.
New records should follow the training cutoff. The CLI never fits or updates
a model. If no compatible model and history are available, validation and
context still run, with model evidence unavailable. Use the private audit
report to diagnose missing or incompatible references before production use.
A model mismatch with the requested mode is a configuration error.

Pipeline stages are ingestion, Bronze capture, normalization, scoped validation,
chronological history, contextual features, batch forest inference, scores,
decision, explanation, reconciliation and staged publication. Order mode
projects away delivery before validation, signature comparison and historical
eligibility. Original Bronze retains supplied fields. Retrospective mode needs
observed delivery dates within the reference horizon. The benchmark assumes
order-day arrival. Future conflicts revoke evidence prospectively. Previously
computed feature evidence is preserved. Within an unpublished batch a later
conflict can block both versions at publication. A previously published Silver
row is never silently replaced or recalled. Investigate later conflicts manually.

### Scores version 1.0

All indices range from 0 to 100. They express policy, not calibrated probabilities.
Missing scores serialize as null. Each audit records complete, partial or
unavailable status, limitations and original evidence. Let clip bound to [0,100].

- Quality Q = 100 times (1 minus weighted failed fraction). Count each applicable
  rule once. Critical, warning and informational penalties are 1, 0.5 and 0.
  Required, type, key, gross and conflict weights are two, other checks one.
  Exclude disabled checks, absent optional delivery and unavailable prerequisites.
  A key failure already explained by a missing/type check is not charged twice.
  No applicable checks means unavailable. Critical findings always override Q.
- Statistics S = clip(50 times the largest available feature strength).
  For numeric features take the smaller of absolute modified Z divided by its
  threshold and distance from median divided by distance to the directional
  IQR fence. Stable baselines use absolute change divided by tolerance.
  Supported rare share strength is 2 minus share divided by rarity threshold.
  A supported non-rare relationship contributes zero. Missing evidence is
  excluded. An insufficient aggregate assessment has no S.
- Model M = clip(50 + 50 times (negative score_samples minus stored threshold)
  divided by 0.10). This fixed monotone scale uses no incoming batch quantiles.
  Both the raw score and its negation are retained. The manifest identifies
  the model version, active columns, training policy and calibration.
- Combined anomaly A = 0.30 S + 0.70 M. Risk R = max(100-Q,A). Correlated
  signals do not become independent probabilities. Missing required evidence
  leaves A, R and trust unavailable. Critical failures set R to 100 and block trust.
- Confidence C = 100 times (sum of feature credits plus one for usable ML)
  divided by (enabled features plus one). Supported features earn min(count/20,1)
  times 1 for an exact group or 0.8 for fallback. Unsupported features earn no
  adequacy credit. Source, currency and unit compatibility and configured windows
  govern eligibility. Agreement adds no confidence. C is unavailable for exclusions.
- Trust T = (100-R) C / 100. This measures suitability for automatic acceptance,
  not supplier reputation or confirmed correctness.

Critical validation or unresolved conflict means Quarantine. An identical replay
is Flag with audit-only suppression unless a critical failure overrides it.
Review warnings, unknown supplier/product identities, missing required price,
quantity, aggregate statistics or model evidence, C below 60, R at least 55
or T below 25. All other rows qualify for Silver, including some single-detector
alerts below the combined threshold. A statistical alert alone never quarantines.
Review reasons distinguish anomaly threshold breaches from uncertainty alone.
High priority means quarantine or R at least 70. Medium means unavailable risk,
R at least 40, warning or detector disagreement. Other reviews are low.
No cross-currency amount ranking is used. The flagged queue budget of 846 is
a reporting assumption only. No rows are promoted or dropped to fit it.

### Selection and freeze

Use the same development population per mode. Rules, statistics, forest, either
and both are raw alert controls without uncertainty overrides. Compare complete
policies with weighted thresholds 45/50/55, maximum at 55, agreement bonus 10
at 50, rank at 50 (12.5 per detector crossing each 25/50/65/80 tier), provisional
risk 0.4(100-Q)+0.3S+0.3M at 30 and alternative trust min(100-R,C) at 50.
Require structural recall, then at least 75% contextual anomaly recall and
minimize total flags among qualifying decision policies. Both modes selected
weighted 55 using validation labels. Budget and equal-recall diagnostics rank
by risk and do not relax mandatory holds. Count insufficient detections as
misses. Training comparisons are in-sample. Do not use validation selection
metrics as generalization estimates. Neither policy meets every aspiration.

config/phase6_lock.yaml records LF-normalized source hashes and local model
fingerprints, active columns, cutoffs and thresholds. Preserve policies and
training settings for Phase 7. Phase 4 already examined some original test
novelty. The separate seed 73021 benchmark remains synthetic. Only its file
digests were verified during Phase 6. Do not select policies on either test set.

### Storage and review

Output is reports/decisions/<scope hash>/<batch hash>/. Inspect summary.json
and manifest.json, then audit.jsonl, context.jsonl, bronze.jsonl, silver.jsonl,
flagged.jsonl, quarantine.jsonl, replay.jsonl, queue.jsonl and ledger.jsonl.
JSON lines use decimal strings and ISO dates. Join by record_id. Bronze preserves
parsed originals, not the source file bytes. Archive those separately. Counts
must reconcile. Physical flagged rows exclude replay-only holds. The queue
contains flagged work, ordered by priority then descending risk. Quarantine
is a separate investigation queue. Batch ingestion rejections appear under
reports/decisions/failures. Configuration failures stop before publication.

The local single-writer lock and same-directory pending rename prevent ordinary
partial publication. Read only completed batch directories. An interruption
can leave a private .pending directory or stale writer.lock. Check the process,
manifest and files before any authorized recovery. Preserve published ledgers.
A scope-wide key ledger suppresses repeats across files and holds changed
versions. Configuration changes cannot overwrite an existing source batch.
There is no distributed transaction manager, external recall or access-control
service. Use trusted directories only. Git ignore does not prevent cloud sync.
Keep private checkouts, reports and model files in approved storage.

Use the scope and batch hashes printed by the command and the full record ID.

```powershell
.\.venv\Scripts\python.exe scripts\review.py --scope $scope --batch-id $batch --record-id $record --reviewer analyst01 --disposition further_evidence --reason "Request purchase agreement"
```

Other dispositions are confirmed_legitimate, confirmed_error and
correction_required. --correction accepts a private JSON object file.
A new immutable-by-convention event under reviews/ links to the original version.
Reviewer identity is supplied, not authenticated. Events never modify the original
decision, publish corrections, retrain models or admit trusted history.
Critical failures require correction, fresh validation and explicit reconciliation
of the old business key. Automatic release of corrected versions is not implemented.

## Phase 7 | Final research evaluation

The local report is reports/final_evaluation/20261230T170543Z/FINAL_RESEARCH_REPORT.md.
The manifest indexes outputs, environment, hashes, partitions, model settings and timings.
Read comparisons.csv for detector metrics on deterministic passes and operations.csv for
decisions across all rows. Uncertainty holds protect releases without earning detection credit.

From the inner DGuard repository in PowerShell, use the existing editable environment
(Python 3.12.10, Pillow 13.0.0 for charts, dependency versions in manifest.json).

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts\evaluate_final.py
```

The second command reproduces the evaluation in a new timestamp folder. Keep the original
protocol.json and protocol.sha256, both private datasets and label files, benchmark lock,
original trusted model artifacts and Phase 5 evaluation summaries in place. A checkout
alone lacks these ignored inputs. Preserve file bytes including line endings. The command
checks the registration, runs isolated routing, trains only new replica artifacts, verifies
repeated publication, computes paired metrics and generates local charts and tables.
Treat repeat runs as reproduction of known outcomes. No tuning on either test set.

| Test and mode | Hybrid precision | Recall | F1 | FPR | Flags | Suspicious in Silver |
|---|---:|---:|---:|---:|---:|---:|
| Original order | 7.14% | 70.37% | 12.96% | 13.69% | 1590 | 32 |
| Original retrospective | 11.32% | 71.30% | 19.54% | 8.35% | 1276 | 27 |
| 73021 order | 8.75% | 74.44% | 15.65% | 14.18% | 1697 | 34 |
| 73021 retrospective | 11.88% | 72.18% | 20.40% | 9.77% | 1412 | 34 |

Original reserved data had Phase 4 novelty exposure. Seed 73021 replicates the
method with training-only fitting and transferred thresholds because source and scope
block direct transfer. Both are synthetic. The hybrid reduced flags versus statistics
under shared vetoes while releasing more suspicious lines. All confirmed errors were
blocked. Legitimate bulk purchases remain costly. No real arrival timestamps or enterprise
validation are available. Protect local raw records, audit evidence, models and reports
with access controls. Git exclusions do not encrypt files or prevent OneDrive sync.
Load only trusted local joblib files. Do not publish these artifacts.
