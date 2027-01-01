# DGuard dashboard

Open PowerShell in the inner repository containing streamlit_app.py. Use Python
3.12 and the existing environment, or on a fresh checkout create one first.

~~~powershell
if (!(Test-Path .venv\Scripts\python.exe)) { py -3.12 -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -e ".[dashboard,test]"
.\.venv\Scripts\python.exe -m pip check
$env:DGUARD_MODE = "public"
.\.venv\Scripts\python.exe -m streamlit run streamlit_app.py --server.address 127.0.0.1
~~~

Visit the Local URL printed in the terminal. Stop with Ctrl+C. No network deployment
is required. The public setting controls input permissions independently of binding.
The launcher defaults to public_interactive when unset. Use public_interactive for temporary visitor uploads and local only for trusted private use. Other values select synthetic-only behavior.

See [deployment](DEPLOYMENT.md) for the calibrated public example and hosting checks.

## First walkthrough

1. On Home choose Small and Order-time, then Run Synthetic Demo. The first run prepares
   seed 8103, fits the two models and runs the chosen mode. Progress lists the execution
   plan. Only successful publication confirms completion. Other pages reuse the result.
2. Decision Overview shows actual physical counts, auto-accept rate, required evidence
   among deterministic passes, human workload, score distributions and historical support.
   Workload adds physical flags and quarantine. A replay consumes no additional review.
3. Open Decision Center, choose Flag and select a line. Search by ID or filter by
   supplier, product, dates, risk and reason. Filters operate before 40-row pagination.
   A restricted risk range omits unavailable scores.
4. Inspect transaction shows the input, checks, decision and actual historical comparisons.
   Quality measures rule compliance. Anomaly fuses statistical and forest evidence.
   Risk takes the greater of quality loss and anomaly. Confidence measures adequacy.
   Trust discounts acceptance suitability when confidence is weak. Scores are policy
   signals on 0-100 scales. N/A indicates unavailable evidence. No alert proves fraud.
5. In Human Review enter a reviewer, disposition and reason. Confirm before recording.
   Events append to the current batch. Neither a review nor a correction automatically
   changes Silver. Identity is self-reported. Use synthetic comments only in public mode.
6. Download results from Decision Overview. Choose a physical route, summary, audit
   or event history. Use the dedicated CSV exports for spreadsheet inspection.
   Formula-like text is escaped for display and CSV. JSON and JSONL retain evidence,
   including potentially sensitive text. Keep downloads private. Never share file URLs.
7. Research Lab compares verified aggregates for two datasets and two modes. System
   Health distinguishes required environment failures from optional capabilities.
8. Reset session discards the current temporary workspace including reviews. Download
   required evidence first. A refresh or disconnect can also lose state. This interface
   provides no durable case management.

## Local-only workflow

Use a private single-operator machine. Stop the public process before running this.

~~~powershell
$env:DGUARD_MODE = "local"
.\.venv\Scripts\python.exe -m streamlit run streamlit_app.py --server.address 127.0.0.1
~~~

Open Data Intake, upload a [supported file](DATA_SCHEMA.md), select an XLSX sheet and
supply organization and dataset. Inspect the original preview and alias suggestions.
Map unfamiliar fields explicitly. Empty mappings on unknown columns preserve extras.
Only use currency or unit defaults when the columns are absent and the source contract
guarantees them. The template download contains canonical headers. The completeness
indicator counts required fields, not rows passing validation. A pending upload does
not replace the active workspace until **Validate mapping and load** succeeds.
Resolve errors listed beneath the button before continuing.

If the line column is absent and every trimmed order ID is nonblank and unique,
confirm that each purchase order really has one line before assigning line 1.
Repeated orders need the original line IDs. Never use row position as a substitute.
If the unit column is absent, type the common unit to confirm it on submission
or choose product mapping and enter a JSON object such as
`{"P001":"KG","P002":"BOX"}` covering every product. EA means each, KG kilogram,
L litre, M metre and BOX box. No unit is preselected. Correct blanks in existing
columns at source. The dashboard does not silently replace individual bad values.

After loading, download the normalized CSV or continue to profiling or assessment.
The normalized CSV contains canonical mapped fields and confirmed additions.
Unmapped extras remain in Bronze. CSV display escaping may prefix formula-like
text with an apostrophe. Keep the original source for exact reconciliation.
The batch manifest records mapping and confirmed additions under source.intake.
Use **Intake provenance** in Overview to download this evidence after assessment.
The selected
input persists when navigating. A new confirmed mapping replaces the active input.
Data Profiling uses the whole file. Previews show at most ten rows. Historical
coverage there measures earlier lines in the file, independently of training eligibility.

Reliability Assessment shows the active scope and takes an explicit date and mode.
Order-time removes delivery information before scoring. Retrospective requires
completed orders. Only a trusted operator can provision DGUARD_HISTORY (exact training
file, recognized headers and first sheet for XLSX) and DGUARD_MODELS (private parent
of trusted versioned bundles) before launching. See [security](SECURITY.md).
A compatible calibrated manifest enables that source. Final compatibility and inference checks remain
in the pipeline. Model uploads are disabled. [Reference Intelligence](REFERENCE.md) supports explicit private training on earlier historical files. Assessment submissions never retrain the model. Without
compatible resources, use No history. Valid lines are held when evidence is missing.
The training/sample synthetic scope is reserved. Reset after a batch to change its
published mapping or settings only after retaining evidence. For persistent replay
protection and operational retention use the CLI with a fixed private workspace.

## Isolation, limits and troubleshooting

The server generates temporary directories per session. Administrator resources
are trusted read-only inputs on a single-operator machine. No user-specified
path or shared data cache is used for decision evidence. Session locks and the
application adapter serialize publications. Separate sessions do not deduplicate
each other's records. A confirmed reset cleans just the owned temporary directory.
Python temporary-directory cleanup also runs on object disposal. A crash may leave
files behind. Stop the server and verify ownership and inactivity before archiving
or cleaning any abandoned workspace. Session separation does not authenticate users.
Never enable local mode on shared or public infrastructure.

The UI limits assessment files to 32 MiB, 5,000 records and 100 columns, subject
to stricter engine settings. Expanded XLSX defaults to 128 MiB. Correct malformed
headers, missing required fields and duplicate mappings before retrying. Oversized
inputs are rejected without truncation. Check disk space, memory, locks and model
versions in [troubleshooting](TROUBLESHOOTING.md). The underlying reason for prior
intermittent MemoryError remains uncertain. Thread limits and bounded ingestion
remain in place. Do not lower evidence requirements to avoid review.

## CI and Phase 10 preparation

.github/workflows/ci.yml runs on pushes, pull requests and manual dispatch. It
uses read-only contents, Windows and Ubuntu runners, Python 3.12, bounded threads
and a 25-minute job timeout. It installs extras, checks dependencies, runs pytest,
checks dashboard startup, verifies CLI routing and repeat publication, builds both
distributions and inspects packaged configuration. It uploads no audit evidence.
Run python -m pytest -q in the editable dashboard test environment for local checks.

The root requirements.txt installs the local package plus dashboard extras without
the Windows constraints file. Use streamlit_app.py as the deployment entry point.
No ignored research assets are required. The optional research.yaml is generated
by scripts/summarize_research.py only from retained verified results. It contains
aggregates, run provenance and hashes. See [research](RESEARCH.md) for limitations.
Before hosting, verify Linux CI, available resources, version resolution, cold-start
behavior and concurrency limits. Choose public or public_interactive and omit external model
and history settings. Start with one small session. Local peaks near 250 MiB exclude
parallel sessions and browser memory. Measure again on the target before scaling.
