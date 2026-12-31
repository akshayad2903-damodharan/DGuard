# DGuard — Project Specification

## 1. Project Overview

DGuard is an intelligent data-reliability gate for B2B procurement data.

It is designed to sit between the Bronze and Silver layers of a data pipeline and evaluate incoming procurement data before it reaches downstream systems.

DGuard combines:

- Deterministic data-quality validation
- Contextual anomaly detection
- Risk and trust scoring
- Explainable anomaly detection
- Accept, Flag, and Quarantine decisions

### High-Level Flow

Source Systems
↓
Bronze
↓
DGuard
↓
Silver
↓
Gold

DGuard acts as an additional reliability layer rather than replacing the existing data pipeline.

---

## 2. Problem Statement

Traditional data-quality systems primarily rely on predefined rules such as:

- Missing-value checks
- Duplicate detection
- Data-type validation
- Range validation
- Schema validation

These rules can identify technically invalid records, but some data can be technically valid while still being unusual or suspicious in its business context.

For example, a supplier may normally sell a product for ₹900–₹1,200, while a new transaction contains a unit price of ₹8,900.

The record may pass basic schema, type, and range validation, but its price may be highly unusual compared with the supplier's historical behaviour.

DGuard aims to identify such contextual anomalies before the data moves into the Silver layer.
---

## 3. Core Research Question

Can contextual ML-based anomaly detection complement deterministic data-quality validation to improve the reliability of B2B procurement data before it reaches downstream systems?

The central experiment will compare three approaches:

### Approach A — Traditional Rules Only

Procurement Data
↓
Deterministic Data-Quality Rules
↓
Decision

### Approach B — Rules + contextual statistics

Apply historical comparisons to valid lines using the same review budget as C.

### Approach C — Rules + contextual statistics + Isolation Forest

Procurement Data
↓
Deterministic Data-Quality Rules
+
Contextual ML Anomaly Detection
↓
Decision

The purpose of this comparison is to determine whether the ML layer can identify useful anomalies that deterministic validation alone may miss.

---

## 4. Target Domain — B2B Procurement

The initial implementation of DGuard will focus on B2B procurement transactions.

A procurement record may contain fields such as:

- Purchase Order ID
- Supplier ID
- Product ID
- Department
- Warehouse
- Order Date
- Quantity
- Unit Price
- Total Amount
- Delivery Days
- Region
- Currency

Procurement data is suitable for contextual anomaly detection because transaction behaviour can depend on relationships between:

- Supplier
- Product
- Supplier + Product
- Quantity
- Price
- Department
- Warehouse
- Region
- Delivery behaviour

DGuard will use these relationships to identify records that appear unusual compared with historical or contextual behaviour.

### Initial Project Boundary

The first implementation will focus on:

B2B Procurement Data
↓
Bronze
↓
DGuard
↓
Silver

The initial goal is to demonstrate:

Data Quality
+
Contextual Anomaly Detection
+
Risk / Trust Scoring
+
Explainable Decisions
+
Accept / Flag / Quarantine

---

## 5. Input contract and validation

Support CSV, Excel and JSON ingestion. Use configurable schema mapping and
column aliases to translate each source into canonical fields. Preserve original
headers and hold batches with ambiguous mappings or missing required fields.

Start with local batches of ordinary purchase order lines. Bronze keeps the original
input unchanged. Silver receives accepted lines only. Returns and amendments remain outside the initial contract.
The Phase 2 schema defines gross total_amount as quantity times unit_price
before separate tax and discount amounts. Synthetic bulk pricing is already
reflected in unit_price. Synthetic taxes and separate discounts are zero.
Use exact decimal amounts. Source-specific rounding and checks belong to Phase 3.

- Require source, order ID and line ID as a composite key. Multiple lines per order
  are normal. Keep IDs as strings to preserve leading zeros.
- Require supplier, product, order date, quantity, unit of measure, unit price,
  currency and line amount. Capture arrival time and batch ID. Use only fields
  known on arrival. Actual delivery days are unavailable when ordering.
- Check headers before processing. Hold unreadable batches or missing required
  columns with a batch error. Never publish partial results.
- Check blanks, valid dates, supported codes and finite positive quantities and
  prices. Compare line amount with quantity times price using decimal arithmetic
  and the agreed currency rounding rule. Document supported units, currencies
  and rounding before ingestion.
- Detect duplicates within and across batches. Record identical replays without
  writing twice. Quarantine conflicting versions for investigation. Preserve
  prior decisions and alert reviewers if a published line is affected.

### Phase 2 foundation

The editable package reads config/schema.yaml and config/settings.yaml.
Within an organization and dataset, the default business key is order plus
line. Bronze IDs identify a source snapshot and its logical rows independently
of business keys. Keep rejected files separate from successful batches with
field-level conversion issues. See README.md for formats and limitations.

The synthetic benchmark uses seeded supplier networks, randomly selected
injections and an evaluation-only label file. Split on original day before
corruption, targeting 70/15/15, keeping all ties together. The profiling
histogram counts distinct earlier comparable keys excluding the current key.
It measures potential coverage only. Never use this unreviewed history as a
training baseline. Do not supply labels, generated dates, actual delivery
outcomes or record IDs to an order-time model.

## 6. Context and Isolation Forest

Freeze a reference snapshot before each batch. Start with reviewed, valid history.
Use only earlier order dates with evidence available before the batch arrived.
Exclude the current batch, unresolved cases and known errors. Admit new examples
after review. Late arrivals must obey both dates. Version every snapshot.

1. Compare prices within supplier, product, currency and unit. If history is
   sparse, try the same product, currency and unit across comparable suppliers.
   Record the fallback. Never pool incompatible units or currencies.
2. As a starting experiment require 20 distinct historical orders per group.
   Compute median price and quantity and their median absolute deviations
   (MAD, the typical distance from the median). Measure signed deviations
   divided by MAD. If MAD is zero, use percentage change from a positive
   median with a separately validated threshold. Avoid division by zero.
3. Check whether bulk discounts explain price differences. Validate quantity
   bands on past data before using them. Show historical sample size and scope.
   For example, ₹8,900 against a ₹1,000 median is 8.9 times typical price.
   This warrants investigation if above the chosen threshold.
4. Train Isolation Forest on valid historical rows with complete, past-only
   features such as price and quantity ratios to their respective medians.
   Exclude raw IDs, labels and future outcomes. Fix the random seed and save
   feature order, training cutoff, library version and model version.
   Use negative score_samples so higher means more unusual. This score ranks
   observations and gives no probability of error. Set review thresholds on
   validation data. Avoid assuming a fixed fraction of bad records.

## 7. Decisions and explanations

Apply the first matching outcome to each new line after batch and replay checks.

| Condition | Outcome | Destination |
|---|---|---|
| Hard validation failure or conflicting key | Quarantine | Investigation |
| Unknown supplier, insufficient comparable history or required scoring unavailable | Flag | Review with explicit reason |
| Statistical threshold or enabled model threshold reached | Flag | Review |
| All required checks passed | Accept | Silver |

Run rules alone as the baseline. Require context in B and C and the model only
in C. During cold start, bootstrap reviewed history before enabling context.
If review volume exceeds capacity, hold excess cases and report the backlog.
Never quarantine solely on a model score. For unknown suppliers, show
product comparisons as supporting evidence only. Never infer trust from missing
history or treat a new supplier as an error.

The final system must provide five explainable scores. Quality summarizes
deterministic checks. Anomaly measures unusualness. Risk estimates review
priority based on severity and potential impact. Trust summarizes verified
historical reliability. Confidence describes the strength of available evidence
including sample size and comparison scope. Mark unsupported scores unavailable.
Document inputs, scales and versions, validate cutoffs on historical examples
and never let a score override a hard failure.

Record batch and line keys, all reason codes, observed and expected values,
group, count, scores, cutoffs, versions and final route. Explain statistical
comparisons separately from the model score. Log reviewer, time and resolution.
Release approved flags once. Revalidate corrections as linked revisions.
Reconcile input counts against the three routes plus replays before publication.

## 8. Proposed architecture and free tools

Use one local Python command and small modules under src/dguard/. Keep training
separate from batch scoring. Pass explicit inputs between modules.

| Module | Responsibility |
|---|---|
| pipeline | Read Bronze, coordinate checks, reconcile and publish once |
| validation | Contract, duplicates and business rules |
| context | Historical snapshots, group selection and statistics |
| model | Offline fitting and versioned Isolation Forest scoring |
| decisions | Ordered policy, reason codes and review records |
| evaluation | Replay identical batches and compare outcomes |

Use Python standard library files and decimal arithmetic, pytest for tests,
pandas for grouped statistics when needed and scikit-learn for Isolation Forest.
Use Git locally. Keep private data in approved storage outside the checkout.
Use synthetic examples for tests. Local execution must remain free.
The final release requires a Streamlit dashboard for batch outcomes, scores,
reasons and review queues, plus GitHub Actions for automated tests within
free usage limits. Target free online deployment of the synthetic demo on
Streamlit Community Cloud, subject to available free-tier resources. If capacity
is unavailable, document the pending deployment and keep local execution working.
FastAPI remains optional. Publish only with explicit approval.

## 9. Evaluation strategy

Split by time into training, validation and untouched final test periods.
Keep order lines together and prevent duplicate leakage across splits.
Rebuild historical features as of each batch. Tune history requirements,
thresholds and review capacity on validation only. Freeze settings before testing.

Compare A, B and C on the same lines. Include reviewed normal orders, legitimate
bulk discounts, new suppliers, malformed lines and plausible price errors.
Report injected synthetic errors separately from independently reviewed cases.
Review a sample of accepts to find missed issues. Keep unknown labels separate.

Report precision (share of alerts confirmed wrong), recall (share of known
errors caught), false flags per 1,000 valid lines, review volume, context
coverage and missed errors reaching Silver. Break down by supplier and history
availability. Compare B and C on valid lines at matched review volume.
Retain Isolation Forest for the three-way research evaluation. Enable it for
live decisions only if it catches additional confirmed errors within the
agreed false alert and workload limits. Recheck coverage and alert rates
over time. Investigate shifts before retraining.

## 10. Implementation roadmap

Test each phase as it is built. These are proposals pending approval.

| Phase | Deliverable and completion check |
|---|---|
| 0 | Review specification, repository and ignore rules. Stop for approval. |
| 1 | Confirm working root and environment, define package and run a smoke test. |
| 2 | Agree input contract and build synthetic batches with chronological splits. Verify lossless Bronze ingestion. |
| 3 | Implement rules and replay handling. Prove invalid lines cannot reach Silver. |
| 4 | Build contextual statistics. Test sparse groups, zero MAD and future data exclusion. |
| 5 | Train Isolation Forest offline. Verify repeatable scores and missing model handling. |
| 6 | Integrate all five scores, explanations, decisions and review logs. Test precedence, reconciliation and safe retries. |
| 7 | Compare A, B and C on held-out data. Document whether ML earns inclusion. |
| 8 | Package local execution and document monitoring, recovery and a synthetic demo. |
| 9 | Build the Streamlit dashboard and GitHub Actions tests. Verify parity with local decisions. |
| 10 | With approval, deploy the synthetic demo to Streamlit Community Cloud within free-tier availability. Verify startup and sample results. |

## 11. Phase 3 implementation contract

The versioned policy in config/rules.yaml and the rule catalogue in README.md
define deterministic validation. After ingestion, check required fields,
types, keys, business limits, currency and unit compatibility, rounded gross,
adjustments and date policy. Use an explicit reference date. Keep Bronze
immutable and report all independent violations with skipped prerequisites.
Decimal gross is rounded to configured currency precision before comparison.
The default permits scheduled orders and excludes returns and free items.

Within a scoped in-memory registry, collapse identical repeats for eligibility
while retaining each audit record. Hold all conflicting versions without an
independently reviewed reference. Finalize the registry session before using
its candidates. No Silver writes or trusted history updates occur here.

Report exclusive primary statuses separately from overlapping issues. Compare
strictly earlier coverage using the same target population before and after
filtering reference rows. Report candidate-only coverage separately.
Full-sample diagnostics join unchanged labels only after validation. Count
both conflict-group detection and legitimate counterparts held in error.
The synthetic evaluation does not demonstrate production accuracy.

## 12. Phase 4 statistical baseline

The executable contract is config/statistics.yaml and the Phase 4 section of
README.md. Replay by order day with a scoped registry, exclude same-day history
and revoke conflicts prospectively. Delay historical availability through
delivery when known. Screened training history is provisional. Reviewed history
requires external evidence. Freeze admissions at the training boundary and
retain rolling lookbacks. Do not infer trust from deterministic or statistical
passes. Real arrival-time replay remains future work.

Use compatible supplier-product then product price and quantity groups, and
supplier fallback for delivery. Require both modified Z and IQR breaches per
numerical signal, or a configured tolerance for zero dispersion. Assess
supported rare relationships separately from novelty. Preserve missing evidence
and fallback quality. The feature interface excludes hidden benchmark metadata.
Use chronological validation for research comparisons and report insufficient
cases, legitimate novelty costs and assessed-only metrics separately. The
full novelty audit covers test cohorts but test anomaly metrics remain reserved.
The completed-order benchmark is retrospective and cannot establish real-time
order accuracy. No final routing, risk or model fitting is part of Phase 4.

## 13. Phase 5 research implementation

The Phase 5 comparison adds a rules-plus-forest arm to isolate the effect
of ML, a quantity-conditioned statistical control and experimental union
and intersection policies. See README.md for the feature contract, formulas,
time assumptions, CLI and locked evaluation protocol. No policy here makes
Silver or business risk decisions.

The primary mode replicates Phase 4 retrospective evidence. Order-time
comparison removes delivery before deterministic validation and historical
screening. Keep the two modes separate. Fit preprocessing and forest only on
eligible training data. Treat screened history as potentially biased provisional
data. Fit the primary core model without selection by error labels. Calibrate
the negated score_samples threshold on validation labels for maximum precision
at recall >= 75 percent when achievable. Preserve abstentions and overlapping
novelty costs. Version the ordered feature schema, configuration, package
versions, source scope, training fingerprint and threshold in a trusted local
manifest. Reload for scoring without retraining.

Reserve original test detection metrics for Phase 7. Phase 4 exposed some
test novelty behavior. The separate seed 73021 benchmark is locked for an
additional one-shot chronological comparison after all policies are frozen.

## 14. Phase 6 decision contract

The default gate assesses orders without future delivery information.
Retrospective assessment is explicit. Reuse versioned Phase 5 artifacts and
compatible training history without retraining. The [README reliability scores section](README.md#reliability-scores)
and config/decision.yaml define score formulas, controls and audit contracts.
Quality is weighted structural compliance. Unusualness combines bounded
statistical and forest signals. Risk is the larger of structural concern and
unusualness. Confidence measures scoped available evidence. Trust discounts
the inverse of risk by confidence. Scores are policy indices only.

Quarantine critical failures and conflicts. Preserve identical replays in
a separate audit disposition. Hold uncertainty, unresolved warnings, unseen
entities and inadequate evidence. Require confidence >= 60, trust >= 25 and
risk < 55 for automatic acceptance. Weighted 30% statistical and 70% forest
evidence was selected separately in both modes at the validation recall floor
of 75%, minimizing flags among eligible decision candidates. Budget affects
prioritization only. Preserve original parsed records and reconcile all IDs
before publishing a local batch. Append reviewer events without automatic release.

Use config/phase6_lock.yaml as the pre-Phase-7 policy record. Phase 6 compared
training and validation only. Phase 4 had inspected some original test novelty.
Keep seed 73021 separate for one-shot synthetic evaluation. Actual arrival
events, distributed publication, authenticated review and corrected-version
release remain outside this implementation.

## Phase 7 | Completed frozen evaluation

The one-shot evaluation is complete. Preserve config/final_evaluation.yaml and the local
registration under reports/final_evaluation/20261230T170543Z. Reproduce with
.\.venv\Scripts\python.exe scripts\evaluate_final.py from the inner repository using
the retained private inputs listed in README.md. Keep run directories isolated.
Label fields may enter metric computation only after physical scoring and reconciliation.
Use split membership and generated day only for partition construction and checks.
Seed 42 (34976/7501/7523) had prior novelty exposure. Seed 73021 (34955/7472/7573)
used new compatible training-only fits with unchanged original thresholds. Neither
test set is available for future model selection. Scope prevents direct model transfer.

All confirmed structural errors were quarantined and all IDs conserved. Contextual
hybrid recall was 70.37% and 74.44% at order time, 71.30% and 72.18% retrospectively
(original then replication). Precision remained below 12%. Under shared uncertainty
holds hybrid required fewer reviews than statistics but released more suspicious lines.
Report detector hits separately from uncertainty and quarantine. Retain the frozen
methodology and failed targets. Require a fresh development protocol and independent
population for redesign. Synthetic evidence does not establish enterprise readiness.
Restrict access to all local evidence, including replicated artifacts and reports.
Git exclusions provide no authentication, encryption or protection from folder sync.

## Phase 9.2B - Dual-dataset reference intelligence

Historical learning is a core local workflow. Screen a mapped reference using
chronological features, fit only on eligible historical rows after explicit
confirmation and publish a new immutable local version. Preserve original
source bytes and mapping choices. Store selection in the current session only.
Reopening a version requires its private key and validation of the stored
history, model, contracts, mode and saved calibration policy. Do not discover or train
models from assessment inputs, reviews, evaluation labels or public uploads.

The separate assessment input may arrive before or after history. Its scope
and schema must match and every dated order must follow the reference cutoff.
Check unit and currency compatibility. Use conservative uncertainty holds when
evidence is missing. Record the assessed version separately from any later
selection. Preserve the published-batch replay policy and frozen research.
See [operating instructions](docs/REFERENCE.md) for local storage and limits.

### Private model calibration

Split on distinct historical order dates before fitting. Reserve the last
20% (rounded up) for calibration. Exclude training deliveries unavailable by
the training boundary in retrospective mode. Remove delivery in order mode.
Fit varying-column selection, median imputation and Isolation Forest on the
earlier eligible rows only. Score subsequent eligible history chronologically
with that fixed estimator. Assessment data and labels never enter calibration.

For n calibration scores and configured historical alert fraction r
(DGUARD_ALERT_RATE, default 0.05, range [0.0002, 1)), allow floor(n*r)
alerts. The inclusive threshold is the next representable float above the
largest excluded score. Ties crossing the budget stay below threshold.
Require at least max(100, ceil(1/r)) eligible calibration rows, varying finite
scores and at least one supported alert. Report limited readiness on failure.
Store periods, counts, distribution percentiles, threshold, policy and observed
rate with the model and reference. This rate is historical workload, not a
prevalence estimate. Require disjoint business keys and later assessment
dates. Preserve separate frozen research settings and hybrid routing policy.
