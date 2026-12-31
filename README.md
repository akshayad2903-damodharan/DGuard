# DGuard

DGuard is a local Python reliability gate for B2B procurement lines. An order can pass
arithmetic checks while its price or quantity still warrants review. DGuard checks
both, records its evidence and separates automatic releases from human decisions.

## Private dual-dataset workflow

Run in local mode on a trusted machine. [Reference Intelligence](docs/REFERENCE.md)
uses earlier purchases to fit a versioned organization-specific model. Data Intake
loads a separate assessment file. Keep the same organization and dataset names
on both files. Only explicitly selected, compatible evidence can support release.
Public mode provides synthetic demonstrations only.

## Interactive dashboard

From the checkout with the environment below, launch the synthetic-only dashboard.

~~~powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dashboard,test]"
$env:DGUARD_MODE = "public"
.\.venv\Scripts\python.exe -m streamlit run streamlit_app.py --server.address 127.0.0.1
~~~

Open the printed local URL and choose **Run Synthetic Demo**. Explore Decision
Overview, filter flagged lines in Decision Center and inspect their historical
evidence. Human Review records confirmed comments without changing Silver.
Download current-batch results from Overview before resetting the session.
Research Lab shows optional aggregate comparisons. System Health checks the runtime.

![DGuard synthetic decision overview](docs/screenshots/overview.png)

External upload requires an explicitly local, private server. Stop the process,
set `$env:DGUARD_MODE = "local"` and repeat the launch command. In Data Intake,
map a CSV, XLSX or JSON file, check Data Profiling and run Reliability Assessment.
Missing compatible evidence triggers holds. Never enable local mode on a public host.
See the [dashboard guide](docs/DASHBOARD.md) for setup, limits, exports, session
lifetime, CI and hosting preparation.

## Quick start on Windows

Use 64-bit Python 3.12 (tested with 3.12.10 on Windows 11). Start in the inner Git
root containing pyproject.toml. Create the environment only on a fresh checkout.
Installation needs package access or a local wheel cache. No service account is needed.

~~~powershell
if (!(Test-Path .venv\Scripts\python.exe)) { py -3.12 -m venv .venv }
$env:OPENBLAS_NUM_THREADS = "1"
$env:OMP_NUM_THREADS = "1"
$env:MKL_NUM_THREADS = "1"
.\.venv\Scripts\python.exe -m pip install -e ".[test,dashboard]"
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\dguard.exe doctor
.\.venv\Scripts\dguard.exe demo
~~~

The last command generates synthetic history, fits two demo models and assesses new
orders. Missing demo files before initialization are expected. The default private
workspace is ~/.dguard. Use a trusted, non-shared location. Run the same command again
to reuse the publication. No research files are needed.

| Input | Silver | Review flags | Quarantine | Replay | Human workload |
|---:|---:|---:|---:|---:|---:|
| 98 | 90 | 4 | 3 | 1 | 7 |

The CLI prints the audit directory. Flags include two anomaly alerts and two uncertainty
holds in the small order demo. Replay is a separate disposition without another release.

## How a line moves through DGuard

~~~text
CSV / XLSX / JSON -> header mapping -> normalized line + raw Bronze evidence
  -> deterministic checks and duplicate handling -> quarantine / replay
  -> earlier compatible history -> robust statistics + Isolation Forest
  -> quality, anomaly, risk, confidence, trust -> Accept (Silver) / Flag
  -> audit evidence for every line and a queue for human review
~~~

Quality summarizes rule compliance. Anomaly combines statistical and model evidence.
Risk takes the larger of quality loss and anomaly. Confidence measures evidence
adequacy. Trust discounts low-risk suitability by confidence. The scores use a 0-100
scale when available. Missing risk stays unavailable. Critical failures quarantine.
Risk >=55, insufficient evidence, unseen entities, warnings, confidence below 60 or
trust below 25 prevent automatic acceptance. An alert is a reason to check the order.

Example input using supported aliases

~~~csv
po_id,line_item_id,vendor_code,item_code,order_date,units,item_cost,total_amount,currency,uom
PO12,01,S1,P7,2025-02-01,3,5.00,15.00,USD,EA
~~~

Run dguard --help through the installed executable for doctor, init-demo, demo,
profile, validate, assess, review and evaluate. See the [user guide](docs/USER_GUIDE.md)
for external files, model setup and examples. The [schema](docs/DATA_SCHEMA.md)
describes aliases, mapping overrides and related amounts.

## Research results and limitations

Two 50,000-line synthetic populations were evaluated chronologically. Original data had
earlier novelty exposure. Independent seed 73021 used training-only replication because
model scope prevented direct transfer. Results are contextual detector rates on passes.

| Population and mode | Precision | Recall | F1 | FPR | Suspicious releases |
|---|---:|---:|---:|---:|---:|
| Original order | 7.14% | 70.37% | 12.96% | 13.69% | 32 |
| Original retrospective | 11.32% | 71.30% | 19.54% | 8.35% | 27 |
| 73021 order | 8.75% | 74.44% | 15.65% | 14.18% | 34 |
| 73021 retrospective | 11.88% | 72.18% | 20.40% | 9.77% | 34 |

All 311 confirmed structural errors were intercepted across 15,096 distinct test lines.
All 30,192 mode-specific outcomes reconciled. Hybrid reduced review volume compared
with safeguarded statistics but released more suspicious lines in all four comparisons.
Predictive targets remain unmet. Legitimate bulk orders often trigger false alerts.
There is no enterprise validation or guarantee of error-free Silver data.
See [research and restoration](docs/RESEARCH.md) and the [prior development guide](docs/DEVELOPMENT.md).

## Development

~~~powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pip wheel . --no-deps --wheel-dir dist
~~~

The editable checkout runs the complete suite. Runtime code lives in src/dguard,
packaged YAML in config, research entry points in scripts and isolated fixtures in tests.
Local datasets, models, reports and builds stay outside version control.
Use synthetic data for demonstrations. Keep private evidence out of shared and synced
folders. See [security](docs/SECURITY.md) and [troubleshooting](docs/TROUBLESHOOTING.md).

Phase 9 adds Streamlit and a Windows/Ubuntu Python 3.12 GitHub Actions workflow.
Remote checks are pending. No research data or model files are required in CI.
Phase 10 considers free hosting subject to available resources. Linux and hosted
operation remain unverified. See [architecture and deployment preparation](docs/ARCHITECTURE.md).
