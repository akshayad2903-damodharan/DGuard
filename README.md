<p align="center"><img src="docs/screenshots/guide/shield.svg" alt="DGuard shield" width="68"></p>

# DGuard

**Explainable procurement data reliability with organization-specific historical learning**

## Live Application

[![Launch DGuard](https://img.shields.io/badge/Launch%20DGuard-0D9488?style=for-the-badge)](https://dguard-intelligence.onrender.com/)

**Primary Deployment:** [Render](https://dguard-intelligence.onrender.com/) · **Backup Deployment:** [Streamlit Community Cloud](https://dguard-intelligence.streamlit.app/)

Upload historical purchases and train a reference model in **Reference Intelligence**. Then upload a separate assessment dataset in **Data Intake**, run **Reliability Assessment** to detect anomalies, and review **Accept**, **Flag** and **Quarantine** decisions in **Decision Center**.

Use only synthetic or non-confidential data. If Render is waking up after inactivity, allow about a minute for the app to open.

![Python](https://img.shields.io/badge/Python-3.12%2B-0F172A)
![Streamlit](https://img.shields.io/badge/Streamlit-1.69.0-0D9488)
![pandas](https://img.shields.io/badge/pandas-3.1.2-0F172A)
![NumPy](https://img.shields.io/badge/NumPy-2.6.0-2563EB)
![scikit-learn](https://img.shields.io/badge/scikit--learn-1.10.0-0D9488)
![pytest](https://img.shields.io/badge/pytest-9.2.0-0F172A)

An order for 26 units at 1,630 INR can total exactly 42,380 INR and still deserve a second look. If the same supplier usually charges 325 INR, **what should reach the purchasing report?**

DGuard checks each purchase order line before it enters Silver. It preserves the source, checks business rules, compares earlier purchases, scores unusual combinations with Isolation Forest and records why the line was released, held or isolated.

[Deployment](#deployment) | [Run the dashboard](#installation) · [Try two files](#guided-example) · [Investigate a decision](#decision-center) · [Inspect the evidence](#evaluation)

![Synthetic company assessment with four reconciled routes and review drivers](docs/screenshots/guide/integrated.png)

## Contents

| Start here | Operate the dashboard | Understand the engine |
|---|---|---|
| [Purpose](#purpose) | [Home](#home) · [Data Intake](#data-intake) | [Procurement schema](#procurement-schema) |
| [Architecture](#architecture) | [Data Profiling](#data-profiling) · [Reference Intelligence](#reference-intelligence) | [Deterministic validation](#deterministic-validation) |
| [Two datasets](#two-datasets) | [Reliability Assessment](#reliability-assessment) · [Decision Overview](#decision-overview) | [Contextual statistics](#contextual-statistics) |
| [Installation](#installation) | [Decision Center](#decision-center) · [Transaction Explainability](#transaction-explainability) | [Isolation Forest](#isolation-forest) · [Calibration](#calibration) |
| [Guided example](#guided-example) | [Human Review](#human-review) · [Research Lab](#research-lab) · [System Health](#system-health) | [Reliability scores](#reliability-scores) |

[Dashboard guide](#dashboard-guide) · [Acceptance](#accept) · [Flags](#flag) · [Quarantine](#quarantine) · [Replays](#replay) · [Routing](#routing) · [Evaluation](#evaluation) · [Frozen research](#frozen-research) · [Technology](#technology) · [Repository](#repository) · [Verification](#verification) · [Security](#security) · [Limitations](#limitations) · [Future work](#future-work)

## Purpose

Procurement feeds combine order systems, supplier codes, spreadsheets and repeated exports. Missing IDs can break joins. Conflicting versions inflate spend. A negative quantity, a wrong total or an unexpected shift from individual units to boxes can distort budgets and supplier comparisons.

A validation script can reject bad arithmetic but needs historical context to recognize an unusual volume. An anomaly model can highlight rare patterns but cannot establish whether a missing key is acceptable. A reporting dashboard can summarize spend after bad lines have already entered the totals. DGuard puts these checks **before release** and gives reviewers the evidence behind each route.

The objectives are to intercept structural defects, learn local purchasing patterns without looking ahead, preserve traceability, limit unnecessary review and support repeatable comparisons. A legitimate bulk discount and a first purchase from a new supplier illustrate the trade-off. One may look unusual and the other may have no baseline. Both can need review for different reasons. DGuard cannot establish fraud or verify the commercial terms of an order.

## Architecture

~~~mermaid
flowchart TB
  subgraph Historical
    H["Organization-approved past purchases"] --> I["Ingest, map and normalize"]
    I --> V["Validate and screen earlier evidence"]
    V --> P["Check readiness and split whole dates"]
    P --> T["Earlier contextual features"]
    T --> F["Fit preprocessing and Isolation Forest"]
    P --> C["Later eligible historical features"]
    F --> K["Calibrate score threshold"]
    C --> K
    K --> B["Save versioned source, model and policy"]
  end
  subgraph Assessment
    A["New purchases"] --> R["Preserve raw Bronze lines and metadata"]
    R --> N["Map and normalize"]
    N --> D["Validate rules and business keys"]
    D --> X["Compare against earlier statistical baselines"]
    X --> M["Score eligible lines with the fitted forest"]
    M --> S["Compute scores and evidence gaps"]
    S --> O["Decide, explain and audit"]
    O --> L["Accept to Silver"]
    O --> G["Flag for review"]
    O --> Q["Quarantine invalid lines"]
    O --> Y["Suppress replay and retain audit"]
  end
  B --> J["Explicit activation and compatibility checks"]
  J --> X
  J --> M
~~~

**Bronze** retains original parsed values, including extra fields, alongside record identity, mapping and source metadata. Normalized fields and confirmed defaults are derived separately. A rejected file may never become a batch. Archive originals separately when byte-for-byte retention is required.

**The gate** rebuilds statistical groups from compatible historical lines, applies the trained estimator where eligible and records unavailable checks. Excluded rows still get a disposition. The diagram shows the processing stages, not a requirement to evaluate every detector on every line.

**Silver** contains normalized accepted lines for downstream use. A reconciled publication accounts for every input ID exactly once. Review and quarantine keep unresolved records outside Silver. Replays retain evidence without a second release. Passing policy cannot guarantee that a supplier actually delivered the goods.

## Two datasets

| Question | Historical reference | Assessment |
|---|---|---|
| What belongs here? | Earlier purchases the organization authorizes for learning | New orders awaiting a decision |
| How is it checked? | Mapping, rules, date boundaries, prior support and fit eligibility | Independent mapping, structural checks, duplicate registry and compatible evidence |
| How is it used? | Reconstruct screened statistics, fit the forest and calibrate its threshold | Score and route lines with the selected resources |
| How long does it last? | Explicitly saved private versions survive restart | Dashboard batch, outputs and reviews live in the session workspace |
| What changes the model? | An explicit fit and save of a new version | Neither assessment nor review retrains it |

Use the **same organization and dataset identifiers** for both files. The dataset identifies the feed, not the filename. Upload order is flexible. The reference cutoff must precede every dated assessment order. Keep purchase order and line keys disjoint. History can contain mistakes even when approved. DGuard screens it but cannot independently certify its origin.

## Installation

Use Git and 64-bit Python 3.12 for the tested Windows setup. Run from the directory containing `pyproject.toml` and `streamlit_app.py`. Skip cloning when already in a checkout. The commands assume a revision containing the dashboard files.

~~~sh
git clone https://github.com/akshayad2903-damodharan/DGuard.git
cd DGuard
~~~

### Windows PowerShell

~~~powershell
if (!(Test-Path .venv\Scripts\python.exe)) { py -3.12 -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -e ".[dashboard,test]"
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\dguard.exe doctor
$env:DGUARD_MODE = "public"
.\.venv\Scripts\python.exe -m streamlit run streamlit_app.py --server.address 127.0.0.1
~~~

Open the local URL printed by Streamlit. **Public** means synthetic-only functionality. The loopback command does not publish the server. Choose **Small**, **Order-time**, then **Run Synthetic Demo**. The built-in example uses 960 historical lines and isolated demo models. Expect 98 inputs, 90 accepted, 4 flags, 3 quarantines and 1 replay. Missing demo resources before initialization are normal.

For **private local mode**, stop the process with Ctrl+C, then run the following in the same checkout.

~~~powershell
.\.venv\Scripts\python.exe scripts\company_pair.py
$env:DGUARD_MODE = "local"
$env:DGUARD_ALERT_RATE = "0.05"
.\.venv\Scripts\python.exe -m streamlit run streamlit_app.py --server.address 127.0.0.1
~~~

### Linux or macOS

Equivalent commands for a compatible Python 3.12 installation are below. These platforms were not exercised in the Windows documentation check.

~~~bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dashboard,test]"
python -m pip check
dguard doctor
python scripts/company_pair.py
DGUARD_MODE=local python -m streamlit run streamlit_app.py --server.address 127.0.0.1
~~~

Use `DGUARD_MODE=public` instead for synthetic-only access. The dashboard requires no paid API. Package installation needs a package index or local wheels.

## Deployment

### Render (primary)

[DGuard on Render](https://dguard-intelligence.onrender.com/) uses the root [Streamlit entrypoint](streamlit_app.py). It defaults to **public interactive** mode with session-scoped uploads, reference training and optional synthetic demos. To select this mode explicitly, set the Render environment variable `DGUARD_MODE=public_interactive`. Setting `DGUARD_MODE=public` restricts the app to synthetic data. The root `requirements.txt` installs this package with its dashboard dependencies.

[Render's free tier](https://render.com/docs/free) puts the service to sleep after 15 minutes without incoming traffic. The next request can take about a minute to wake it. Free services share 750 instance hours per workspace each calendar month. Local files are temporary, so download results before leaving. A restart or spin-down can end your session and discard your trained reference.

### Streamlit Community Cloud (backup)

Use the [backup application](https://dguard-intelligence.streamlit.app/) if Render is unavailable. Start a new session there and upload your files again. The two deployments do not share trained references or results.

For Community Cloud, use the approved revision on branch `main`, file `streamlit_app.py`, Python 3.12 and the optional server setting below. See the [deployment checklist](docs/DEPLOYMENT.md).

**Public interactive mode.** In the existing Community Cloud app settings, use this top-level Secrets entry.

```toml
DGUARD_MODE = "public_interactive"
```

Public demonstration environment. Upload only synthetic or non-confidential procurement data. Do not upload sensitive organizational information.

In **Reference Intelligence**, upload earlier orders, identify the organization and dataset, map and resolve fields, validate, train and choose **Activate session reference**. Check the chronological calibration dates and threshold. In **Data Intake**, upload later orders for the same source and activate them. Profile, assess with the session reference, inspect the routes, review flagged lines and download Accept from Decision Overview. Home still offers **Run Synthetic Demo**.

CSV, flat JSON and simple values-only XLSX files are limited to 10 MiB each, 50 columns, 5,000 historical or 1,000 assessment rows. Training is explicit and rate limited. References stay in the visitor session. No private key or administrator bundle is available. Use **Reset session** then **Clear Session Data** when finished. Refresh or restart can lose work. Clearing is not a secure erasure guarantee. See [deployment](docs/DEPLOYMENT.md) for capacity and upload restrictions.

**Synthetic-only public walkthrough.** In Data Intake click **Load synthetic orders**. Inspect Data Profiling, then open Reference Intelligence and click **Prepare synthetic reference**. Review the historical screening and calibration. In Reliability Assessment click **Assess synthetic orders**. Explore all four routes, inspect a transaction, record a fictional review and export Accept lines in Decision Overview. The quick Home examples remain separate.

![Public synthetic assessment with 100 reconciled lines](docs/screenshots/guide/public-overview.png)

In synthetic-only mode visitors cannot supply uploads, private keys, model files, training choices or filesystem paths. Only the fixed generated pair feeds the public calibrated workflow. The first preparation takes longer than reuse. Concurrent work can queue. Session results and review notes are temporary. Use fictitious text only.

**Private local operation.** Run the [local launch commands](#windows-powershell) on a trusted machine. Use the [guided example](#guided-example) with approved historical and later company files in place of the example CSVs. Keep scope identifiers identical and use the appropriate assessment date. Never enable local mode on a public deployment.

## Guided example

The generator writes synthetic files under `data/company/`. Git excludes them. Alternatively open **Reference Intelligence → Download synthetic company example**. Keep `assessment_labels.csv` aside for evaluation. Never upload it as either input.

1. In private mode open **Reference Intelligence**. Upload `dguard_company_historical.csv`. In **Source**, enter `Northwind` for Organization and `purchasing` for Dataset.
2. Check **Mapping** and **Resolve**. Under **Validate**, select `order` and **Validate historical records**. Expect 5,000 rows, 3,840 training examples, 1,000 calibration examples and 160 excluded rows.
3. Click **Train reference model**. Inspect the threshold, date range and observed alert rate. Choose **Save and activate reference**. Keep the full private key in secure storage.
4. In **Data Intake**, upload `dguard_company_assessment.csv`. Use exactly the same two identifiers. Check the mapping and resolve any missing fields. Under **Activate**, choose **Validate mapping and load**. Confirm 100 active lines.
5. Choose **Go to Data Profiling** to inspect the batch. Open **Reliability Assessment**, select `order`, use 1 January 2026 as the assessment reference date and confirm **Active private reference**. Click **Assess active input**.
6. On **Decision Overview**, reconcile the counts. Select **Investigate decisions** and follow the [investigation steps](#investigation-walkthrough). Record a confirmed event for a flag in **Human Review**.
7. Return to **Decision Overview → Downloads**. Select **Accept** and click **Download Accept** for `silver.csv`. Export any required audit evidence before resetting.
8. After restarting, open **Reference Intelligence → Activate saved reference**, paste the key and click **Activate reference**. Load a separate compatible later file. No new fit is necessary.

## Dashboard guide

The **Workspace** group runs from Home through Data Profiling, **Intelligence** from Reference Intelligence through Transaction Explainability and **Governance** from Human Review through System Health. The sidebar shows the active assessment batch, access mode and app version. A pending upload is separate. **Reset session → Confirm reset** clears the temporary workspace, including reviews. Download evidence first. Saved private versions survive. The screenshots below use synthetic data. Expand a page capture to inspect its controls.

### Home

**Start a session.** No input file is needed. Choose **Batch** (Small or Medium) and **Assessment** (Order-time or Retrospective). **Run Synthetic Demo** initializes or reuses isolated resources for that size and runs the pipeline. Medium has 1,000 inputs. Running a demo changes the active batch.

**Current workspace** shows the scope, source and line count. With results it adds accepted, review workload and replay counts and **View decisions**. An unassessed batch offers **Profile active dataset**. **Data Intake** is available locally and **Research Lab** opens the frozen comparisons. The Bronze-to-Silver strip explains the workflow. For example, start with Small and check that the sidebar says Synthetic before interpreting its results.

<details>
<summary>Screenshot · Home with the synthetic batch selector and current workspace</summary>

![Home with the synthetic batch selector and current workspace](docs/screenshots/guide/home.png)

</details>


### Data Intake

**Prepare the new lines.** In synthetic-only mode use the synthetic controls. In local mode the wizard accepts up to 5,000 records, 100 columns and 32 MiB per file. Expanded XLSX content is capped at 128 MiB.

| Step | Action and consequence |
|---|---|
| Upload | Download the procurement CSV template or select UTF-8 CSV, flat JSON array or values-only XLSX. Choose the worksheet when applicable. Inspect size, row count and the first ten original rows. |
| Source | Enter both identifiers. For example, use `Northwind` and `purchasing`, not a fresh dataset name for every month. |
| Mapping | Check each source header against its suggested alias. Asterisks mark required destinations. Resolve collisions and map recognized columns. Extra columns remain in Bronze. |
| Resolve | Read the available/missing field indicator. Only confirm line 1 for unique nonblank single-line orders. Repeated orders require authentic line IDs. Use a supported currency default for an absent column and either a confirmed common unit or a complete product-to-unit JSON map such as `{"SKU-1":"KG","SKU-2":"EA"}`. |
| Activate | Review mappings, extras and generated values. **Validate mapping and load** checks the schema and scope. Correct listed errors and retry. Success replaces the previous assessment input, clears prior results and shows the normalized preview. |

Use the numbered tabs or **Continue to…** controls. Defaults fill absent columns, not blank cells in existing columns. An incorrect price mapping can pass type checks and still invalidate comparisons. **Download normalized CSV** exports the prepared data before routing. Choose **Go to Data Profiling** or **Go to Reliability Assessment**. This file is not a Silver export.

<details>
<summary>Screenshot · Assessment upload wizard with source requirements and template</summary>

![Assessment upload wizard with source requirements and template](docs/screenshots/guide/intake.png)

</details>


### Data Profiling

**Check the active batch before running rules.** Profiling computes and caches descriptive summaries. Rows and source fields describe input size. Schema counts represented destinations out of ten. Missing values include failed conversions. Repeated key lines count all lines in repeated complete keys, including the first.

- **Column quality** lists types, missing, invalid and unique counts. Populated is one minus missing divided by rows. **Inspect a field → Column** opens the underlying summary.
- **Supplier & product mix** shows unique counts and the eight most frequent suppliers, products, currencies and units by line count.
- **Order distributions** bins quantity, unit price and gross total, with available counts. No currency or unit conversion occurs.
- The header reports date range, supplier-product pairs and the percentage of all lines with at least 20 distinct earlier keys in the same supplier/product/currency/unit group, excluding the current key. This counts within-file support before screening.

For example, inspect repeated order lines before treating them as errors. Only validation can separate replays and conflicts. Low within-file support can coexist with excellent external reference coverage.

<details>
<summary>Screenshot · Column coverage and duplicate candidates in the 100-line batch</summary>

![Column coverage and duplicate candidates in the 100-line batch](docs/screenshots/guide/profile.png)

</details>


### Reference Intelligence

**Build a reusable private baseline.** Interactive visitors can train and activate a session reference. Saving or reopening a private bundle requires local mode. Choose purchases approved by the organization. Approval is an operational responsibility. There is no independent approval check in the file picker.

**Create a reference version.** Use the same Upload, Source, Mapping and Resolve controls as Data Intake, but select the historical file. Under **Validate**, choose **Training mode** and **Validate historical records**. This reconstructs chronological evidence and determines usable examples without fitting the model.

| Readiness signal | Interpretation |
|---|---|
| Historical, Eligible, Excluded | Total rows, eligible rows across both partitions and the remainder. Inspect the exclusion breakdown for conflicts, structural failures or insufficient earlier support. |
| Training coverage | Eligible divided by historical, including calibration. In the example 4,840 / 5,000 = 96.8%. Only 3,840 rows fit the forest. |
| Suppliers, Products, Relationships | Distinct nonmissing IDs and supplier-product pairs in the file. Counts alone cannot guarantee comparable observations. |
| Dates and cutoff | First and last order, training boundary, calibration range and final availability boundary. Retrospective completion can move the cutoff later. |

**Train and inspect.** For Northwind the historical orders span 7 March through 22 September 2025. Training ends on 13 August. The subsequent 1,000 eligible lines calibrate the score. Earlier observations can support later context even when they lack enough evidence for fitting. If readiness is limited, provide earlier comparable transactions or additional recent calibration dates. Do not append assessment targets.

**Train reference model** fits preprocessing and the forest, scores the reserved history and derives the [organization threshold](#calibration). Inspect fitted count, elapsed seconds, feature names, training fingerprint prefix, threshold, calibration dates, sample size, target budget and measured rate. **Model details** exposes configuration, contracts, dependency versions and training fingerprint. The calibration summary gives the operative threshold. A configuration default is not the calibrated value.

**Save and activate reference** persists the source, mapping choices, model and integrity metadata as a new version. Statistics are rebuilt from that history at assessment. Keep the private key. **Active reference readiness** shows the selected version's evidence. **Deactivate reference** removes the selection without deleting its files. **Activate saved reference** restores a known key after reset or restart. The **Activate reference** button verifies the bundle and checks any active external input. A changed configuration, incompatible environment, damaged artifact or legacy uncalibrated bundle may require restoring the original resources or explicitly training a new version.

<details>
<summary>Screenshot · Historical screening, training and calibrated threshold before saving a private version</summary>

![Historical screening, training and calibrated threshold before saving a private version](docs/screenshots/guide/calibrated.png)

</details>


### Reliability Assessment

**Choose when the decision is being made.** With the fixed Northwind example loaded, use **Assess synthetic orders** after preparing its reference. Without a selected company input the page offers demo controls. With an active external batch, check the scope, line count, policy version and selected reference. Select **Mode**, **Assessment reference date** and **Evidence source**.

| Mode | Evidence available |
|---|---|
| `order` | Excludes actual delivery before validation, comparison and order-time identity. Use this when placing an order. |
| `retrospective` | Uses completed-order evidence. Training history needs delivery durations. Known deliveries after the as-of date prevent assessment. |

A private reference must match organization, dataset, mode, schema, business key and supported currency/unit pairs. Dated orders must follow the cutoff. A previously used historical order/line key is rejected even with a later date. An operator-provisioned compatible source may also appear. Choose **No history** for validation with conservative holds when no compatible resources exist. Demo evidence never substitutes for private history.

**Assess active input** runs validation, chronological comparisons, inference, scoring, routing and audit publication. The status panel describes planned work. Decision Overview reports completion and runtime. For example, a September reference cannot assess an August order. Correct the source or choose earlier history. Do not change the date on the order to bypass the check.

<details>
<summary>Screenshot · Local order-time assessment with compatible historical resources</summary>

![Local order-time assessment with compatible historical resources](docs/screenshots/guide/assessment.png)

</details>


### Decision Overview

**Reconcile the publication.** Open this page after assessment. Check the assessed version and whether the result was published or reused. All counts are lines, not distinct purchase orders.

| KPI | Computation | Company example |
|---|---|---:|
| Inputs | Total audited lines N | 100 |
| Accept, Flag, Quarantine, Replay | Counts by physical route. Their sum must equal N | 64, 24, 11, 1 |
| Auto-accept | Accept / N | 64.0% |
| Human workload | Flag + Quarantine | 35 |
| Evidence coverage | Deterministic passes with no required evidence gaps / all deterministic passes. Unavailable if none pass | 86/88 |
| Anomaly alerts | Flagged lines reaching the risk review threshold | 20 |
| Uncertainty holds | Other physical flags | 4 |
| Runtime | Elapsed assessment call in seconds, including publication or reuse checks | Varies |

**Physical routing** compares counts against N. **Review drivers** separates both flag types and quarantines. **Most frequent rules** counts the top three violation codes. One row can contribute to several codes.

- **Scores & risk** offers a five-score histogram and scored count, median and maximum risk by route. Missing risk is excluded from numeric summaries.
- **Historical evidence** shows gaps, direct/fallback/limited counts by feature and statistics/ML component distributions among passes.
- **Suppliers & products** cross-tabulates each ID against physical routes. Look for concentrated issues before assuming a company-wide problem.
- **Downloads → Export** selects a route CSV, Assessment summary JSON, Audit JSONL, Review history JSON or external Intake provenance JSON. Click **Download** followed by the selection. Replay CSV contains only record ID, decision, route and reasons. Protect all exports, especially the summary.
- **Investigate decisions** opens Decision Center. A 64% auto-accept rate measures release volume. Accuracy requires independent labels.

See the [overview screenshot](docs/screenshots/guide/integrated.png).

### Decision Center

This is the operational investigation workspace. Start with a published assessment. The four **Disposition** choices select physical destinations. They answer where the line went. The decision, reasons and individual evidence answer why. Searching, sorting and inspecting read the existing publication without scoring again.

![Decision Center showing Flag matches, filters, transaction identifiers and selection controls](docs/screenshots/guide/company-center.png)

#### Find the right line

| Control | Behavior | Investigation tip |
|---|---|---|
| Accept / Flag / Quarantine / Replay | Selects one physical route at a time | A suppressed row will not appear in the normal Flag queue. |
| Search ID, purchase order, supplier or product | Case-insensitive literal substring across record ID, order ID, supplier ID and product ID | `ORDER-9` can also match `ORDER-90`. Check the complete ID and line. |
| Filter and sort → Triggered rules | Matches any selected violation ID | Find `GROSS` in Quarantine. An expensive but arithmetically correct line need not have a violation. |
| Required evidence | All, Available, Missing or Not evaluated | Available/Missing partition deterministic passes. Not evaluated covers other statuses. An unseen entity can still have numerical evidence. |
| Supplier Id / Product Id | Multi-select within each field | Combine the two to isolate a purchasing relationship. |
| Reasons | Any selected reason code | Compare `RISK_THRESHOLD` with `MISSING_EVIDENCE` and `UNSEEN_ENTITY`. One line may have several reasons. |
| Risk | Inclusive 0–100 slider | Narrowing the default range drops unavailable scores. Restore the full range to find uncertainty holds. |
| Order date range | Inclusive when both endpoints are set | Use the purchase date rather than the publication time. |
| Sort by / Ascending | Stable sort on risk, trust, order date or purchase order ID. Default risk descending | Sort trust ascending for weaker scored lines. |
| Page / Select line | Up to 40 matches per page. Selection uses the full record ID behind the source-line label | Confirm the order, supplier, product and reason summary before opening a line. |
| Inspect transaction | Carries the selected record into Transaction Explainability | Compare observations, model signals and rule outcomes together. |
| Export matches | Downloads `matches.csv` for all filtered pages, excluding the nested violations column | This can include held data. Use Overview's Accept export for a full Silver CSV. |

Different filter groups intersect. If the selection is empty, clear the search, restore the risk range and remove earlier filters. The table shows **Order**, **Line**, **Supplier**, **Product**, **Date**, **Decision**, **Route**, **Risk**, **Trust**, **reasons** and **record_id**. Risk and trust display to two decimal places. Decisions use underlying values. The record ID ties a batch and source position to its audit entry. A business key identifies a purchase across submissions.

Ask four separate questions. Did the line pass structural rules? How far is it from comparable purchases? Is its combination of features unusual to the forest? Is enough evidence available to release it? A correct total answers only the first question in part.

#### Accept

**Accept authorizes a normalized Silver write under the configured policy.** The line must pass deterministic validation without a blocking violation or replay. Required price, quantity, aggregate statistical and model evidence must exist. The current policy also blocks unseen suppliers or products. Confidence must be at least 60, risk below 55 and trust at least 25. Missing scores cannot satisfy the gate.

A compatible model and usable prior observations are therefore necessary. A single detector signal is recorded separately from the final fused risk. Inspect the evidence even for accepted orders when sampling the release for quality assurance.

**Example — ORDER-34, line 1.** Supplier SUP-2 sold 23 units of SKU-0 at 144 INR, gross 3,312 INR. The median across 157 exact comparisons was 151 INR. The forest score was 0.464513 against 0.492676. Quality and confidence were 100, risk 31.89 and trust 68.11. DGuard published the line and retained its evidence. A correctly formed but unauthorized purchase could still satisfy the policy.

#### Flag

**Flag holds a line outside Silver for investigation.** The flagged route has two review categories. The risk comparison determines which label is stored, even if additional reasons apply.

- **Anomaly review** means available risk reached 55. Price, volume, unusual combinations and relatively rare supported relationships can contribute. A statistical alert tests a group comparison. A forest alert tests a pattern of features.
- **Uncertainty hold** covers other flags. Possible causes include missing compatible history or model, insufficient observations, unseen entities, warnings, low confidence and low or unknown trust. Check the complete reason list. The label alone cannot establish the cause.

| Company case | What to check | Recommended investigation |
|---|---|---|
| `ORDER-9`, unusually expensive | 26 × 1,630 = 42,380 INR is correct. The historical median is 325 INR. | Check contract revisions, pack size, currency, item substitution and the original quotation. |
| `ORDER-25`, legitimate bulk | 180 units at 731 INR give a valid 131,580 INR total. The volume is unusual in this fixture. | Compare the purchase authorization, consolidated demand and quantity discount. Record supporting evidence even when the alert is a false positive. |
| `ORDER-29`, new supplier | NEW-29 offers SKU-7. Product-level observations cannot establish that supplier's track record. | Confirm supplier onboarding and the contract. Check fallback support and missing evidence before drawing conclusions. |

A flag is a request for evidence. It establishes neither fraud nor a confirmed accounting error. Recording a disposition does not promote a line to Silver.

#### Quarantine

**Quarantine isolates a deterministic failure or conflict.** Critical validation, failed or conflicting status and mandatory rule violations take precedence over model scores. A familiar supplier cannot rescue an invalid quantity or an incorrect total.

For `ORDER-0`, 29 × 94 INR is 2,726 INR. The source reports 3,126 INR. Inspect `GROSS` under **Rule checks**, compare the original and normalized values and reconcile the source invoice. The same route can result from a missing mandatory ID, invalid calendar date, malformed decimal, nonpositive quantity, unsupported code or incompatible versions of the same business key.

A blank optional department is permitted. An unusually large positive quantity can be structurally valid. Correct confirmed defects upstream and preserve the original audit. Submit corrections through a controlled new assessment, accounting for the existing key ledger. Reusing an identity with changed values can create a conflict. There is no quarantine override in Human Review.

#### Replay

**Replay suppresses a repeated physical write.** Within a scope, DGuard compares the order and line key with prior versions. For valid lines, matching normalized business content identifies a replay. A divergent version under the same key is a conflict. Within one open batch the registry can mark both conflicting versions. A later submission does not rewrite an earlier publication.

The durable workspace ledger uses scoped key and content digests. Order-time comparisons omit delivery. Retrospective comparisons include it. An identical repeat of a published batch with the same run identity reuses its result. This differs from an extra duplicate line inside a batch, which receives its own audit ID. The company example repeats `ORDER-96` once.

Read the **route** for physical counts. Replay can retain a logical Flag decision and `REPLAY` reason. It does not produce a second Silver line, another anomaly classification or a review task. Keep the link to the original for reconciliation.

#### Decision comparison

| Question | Accept | Flag | Quarantine | Replay |
|---|---|---|---|---|
| Meaning | Release | Investigate | Isolate | Suppress repeat |
| Structure | Passed | Passed or warning | Failed or conflict | Repeated content |
| Context | Required comparisons supported | Unusual or uncertain | Cannot override failure | No new release decision needed |
| Forest | Available | Alert, normal or missing | Cannot rescue | No extra review from replay |
| Evidence | Meets gates | Risk or another gate blocks | Rule evidence decisive | Key and signature match |
| Human action | Optional sampling | Gather evidence and record review | Reconcile and correct source | Check resubmission |
| New Silver write | Yes | No | No | No |
| Example | ORDER-34 | ORDER-9 | ORDER-0 | Repeat of ORDER-96 |

#### Routing

The [decision function](src/dguard/decisions.py) computes scores first, then applies precedence. It accumulates all noncritical reasons before choosing a review category. The final replay check controls the physical route even when a logical decision was already assigned.

~~~mermaid
flowchart TD
  A["Compute available scores and gaps"] --> B{"Critical, failed, conflict or mandatory violation?"}
  B -->|Yes| Q["Quarantine decision, risk 100, trust unavailable"]
  B -->|No| C{"Replay status?"}
  C -->|Yes| F["Logical Flag for replay"]
  C -->|No| D["Collect warning, missing context or model, unknown risk, unseen entity, low or absent confidence and trust"]
  D --> E{"Known risk at least 55?"}
  E -->|Yes| H["Add risk reason and Flag for anomaly"]
  E -->|No| I{"Any blocking reason?"}
  I -->|Yes| U["Flag for uncertainty"]
  I -->|No| S["Accept to Silver"]
  F --> R["Replay audit only"]
  Q --> J{"Replay status?"}
  J -->|Yes| R
  J -->|No| K["Quarantine output"]
  H --> W["Flagged output and review queue"]
  U --> W
~~~

#### Investigation walkthrough

1. Open **Decision Center → Accept**, search `ORDER-34` and verify line 1. Check risk and trust.
2. Clear the search, choose **Flag**, expand **Filter and sort** and select `RISK_THRESHOLD` under **Reasons**. Find `ORDER-9` and use **Select line → Inspect transaction**.
3. Return to **Flag**. Clear the risk reason, select `UNSEEN_ENTITY` and compare **Required evidence → Missing** with **Available**. A new entity can be held in either view.
4. Clear the filters. Open **Quarantine**, select `GROSS` under **Triggered rules** and inspect `ORDER-0`. Then check **Replay** separately.
5. In **Human Review**, reselect the intended flagged source line, document the action and confirm it. Use **Export matches** for a working list or **Decision Overview → Downloads → Accept → Download Accept** for released records.

### Transaction Explainability

**Reconstruct one decision.** Use **Transaction** to select the source line or arrive from Decision Center. Check the assessed version prefix, PO and line, supplier, product, physical badge, logical decision and reasons. Five score cards and a missing-evidence warning precede the suggested next action.

| Tab | Audit evidence |
|---|---|
| Price & quantity | Observed versus median bars, explanations and feature table with count, comparison level, median, MAD, IQR, fences, relative change, status and group |
| Model & scores | Component bars, statistics and forest status, transformed score, threshold, signals, limitations and availability. Calibrated private results include the training fingerprint prefix, period, count, budget and observed rate. |
| Rule checks | Passed, skipped, failed and inapplicable checks plus detailed violations |
| Source record | Record ID, original and normalized values and external mapping provenance |

For ORDER-9, the price exceeds the upper fence of 338.50 INR and the forest score exceeds its threshold. Those are two observations, not a causal explanation. The [worked scores](#reliability-scores) show why the line crossed the review boundary. Use the assessed version rather than whichever reference was selected later.

<details>
<summary>Screenshot · Transaction evidence and observed versus historical comparisons</summary>

![Transaction evidence and observed versus historical comparisons](docs/screenshots/guide/company-explain.png)

</details>

<details>
<summary>Screenshot · Calibrated model evidence, threshold and score availability</summary>

![Calibrated model evidence, threshold and score availability](docs/screenshots/guide/scores.png)

</details>


### Human Review

**Record a decision about a physical flag.** A batch with no flags has no reviewable entries. Expand **Review queue** for flagged orders, suppliers, risk, review category, record ID and Pending/Recorded status. The cards count flagged lines, those with no event, distinct reviewed IDs and all events. Multiple events can describe one line.

Choose **Flagged line** and check its embedded explanation. Enter **Reviewer**, **Disposition** and **Comment**. Select `further_evidence`, `confirmed_legitimate`, `confirmed_error` or `correction_required`. Check **Confirm this review event**, then **Record review**. For a documented bulk order, record the authorization reference and why it supports the quantity. Inspect the automated flag timestamp and subsequent events in **Audit timeline**.

A reviewer name is self-reported. Events are appended to the session's audit history. A correction request does not edit Bronze, rewrite the decision, train the model or release a held line.

<details>
<summary>Screenshot · Flagged-line queue, evidence and review counts</summary>

![Flagged-line queue, evidence and review counts](docs/screenshots/guide/company-review.png)

</details>


### Research Lab

**Compare frozen populations without loading a live batch.** Select **Population** (Original reserved or Independent 73021) and **Mode** (order or retrospective). Structural validation cards describe the chosen test cell. **Detection metric** switches among recall, precision, F1 and FPR. Bars use percentages and the table uses fractions. **Operational measure** compares workload or suspicious releases.

Read the method table alongside legitimate novelty false-positive rates and suspicious cohort recall. Matched reviews compare rankings at matched statistical hits on common scored lines, including ties. Expand **Source fingerprints** for provenance. This page reads packaged aggregates. Missing aggregates do not prevent assessment. For example, compare Stats and Hybrid on the original order test before drawing conclusions about workload. See [frozen research](#frozen-research).

<details>
<summary>Screenshot · Frozen test metrics and comparison of detection and operational outcomes</summary>

![Frozen test metrics and comparison of detection and operational outcomes](docs/screenshots/guide/research.png)

</details>


### System Health

**Check the runtime before troubleshooting an assessment.** No input is required. Inspect DGuard and Python versions, Local or Demo mode, dependency failures, warnings, configuration, writable output and demo model/history checks. Session activity reports no batch, readiness or reconciliation, plus the last model warning or match, runtime, observable peak process memory and numerical thread settings.

The administrator-directory warning can appear even after a private reference matched. Check Session activity and the assessed version before concluding that the batch lacked evidence. A missing demo before initialization is expected. Demo checks cover the last selected demo size. For example, if a private model appears unavailable, return to Reference Intelligence to verify its key, scope and cutoff. A healthy runtime does not establish private model compatibility or verify the research archive. Use the separate verification command below.

<details>
<summary>Screenshot · System diagnostics with session activity and process information</summary>

![System diagnostics with session activity and process information](docs/screenshots/guide/health.png)

</details>


## Procurement schema

One row represents one order line. The [schema](config/schema.yaml) requires eight source concepts plus two codes that may come from explicit defaults. All ten must be resolved. Supply IDs as text to retain leading zeros. Trimmed blanks become missing. Codes are uppercased. Use ordinary decimal notation without thousands separators or exponents. Booleans are invalid field values.

| Field | Required | Type | Example | Meaning and checks |
|---|---|---|---|---|
| `purchase_order_id` | Yes | Text | PO12 | Order identity, nonblank key component |
| `line_item_id` | Yes | Text | 01 | Line within order, nonblank key component |
| `supplier_id` | Yes | Text | S1 | Supplier identity for comparisons |
| `product_id` | Yes | Text | P7 | Product identity for comparisons |
| `order_date` | Yes | Date | 2025-02-01 | Valid ISO calendar date or midnight workbook datetime |
| `quantity` | Yes | Decimal | 3 | Positive, fractions permitted |
| `unit_price` | Yes | Decimal | 5.00 | Positive cost per stated unit |
| `total_amount` | Yes | Decimal | 15.00 | Gross amount after currency rounding |
| `currency` | Resolved | Code | USD | INR, USD, EUR or JPY |
| `unit_of_measure` | Resolved | Code | EA | EA each, KG kilogram, L litre, M metre, BOX box |
| `product_category` | No | Text | Hardware | Product grouping, trimmed |
| `department` | No | Text | Operations | Buying department, trimmed |
| `warehouse` | No | Text | WH1 | Receiving location, trimmed |
| `region` | No | Text | South | Geographic grouping, trimmed |
| `delivery_days` | No | Integer | 4 | Nonnegative when evaluated, removed in order mode |
| `discount_amount` | No | Decimal | 1.00 | Nonnegative discount no greater than gross |
| `tax_amount` | No | Decimal | 0.50 | Nonnegative additional tax |

Aliases include `po_id` for purchase order, `vendor_id`, `vendor_code` or `supplier_code` for supplier, `item_id` or `item_code` for product, `order_qty` or `units` for quantity, `price_per_unit` or `item_cost` for price and `uom` for unit. See the [data dictionary](docs/DATA_SCHEMA.md) for mapping details.

~~~csv
po_id,line_item_id,vendor_code,item_code,order_date,units,item_cost,total_amount,currency,uom,discount_amount,tax_amount
PO12,01,S1,P7,2025-02-01,3,5.00,15.00,USD,EA,1.00,0.50
~~~

This line has gross 15.00 and net payable 14.50. Do not put the net value in `total_amount`. CSV needs a consistent header and record width. JSON must be an array of flat objects. Export spreadsheet formulas and errors as corrected values before uploading.

## Deterministic validation

File parsing and schema resolution run before row validation. A missing destination can block activation. A mapped column with a bad value can produce an auditable quarantine. [Rule definitions](config/rules.yaml) and [validation code](src/dguard/validation.py) determine what is checked.

| Rule | Current behavior |
|---|---|
| REQUIRED, TYPE, KEY | Reject missing mandatory values, failed conversions, invalid types and incomplete order/line keys. Scope includes organization and dataset. |
| QUANTITY, PRICE | Zero and negative values fail. Fractional quantity is allowed. Returns and zero prices are disabled. |
| CODE_FORMAT, SUPPORTED | Currency needs three letters. Unit starts with a letter followed by letters or digits. Check the configured lists after syntax. |
| GROSS | Round quantity × unit price half up to two decimals for INR, USD and EUR or zero for JPY. Compare to supplied gross with zero tolerance. Skip when prerequisites fail. |
| ADJUSTMENT | Enforce nonnegative gross, discount and tax, discount within gross and nonnegative payable. Missing adjustments count as zero. |
| DATE, DELIVERY | Validate configured date bounds and nonnegative duration when applicable. Invalid calendar strings fail TYPE. Default DATE has no min, max or future-day bound. Historical cutoff and delivery availability are separate safeguards. |
| CONFLICT, REPLAY | Divergent versions are critical. Identical repeats are informational and physically suppressed. |

The shipped checks except REPLAY are critical. The rule system also supports warnings. A warning blocks automatic acceptance. Disabled, skipped and inapplicable checks are separated in the audit. Disabling a prerequisite does not create evidence that it passed. Validate identity and arithmetic before trusting any statistical interpretation.

## Contextual statistics

Suppose a buyer wants to check a price. DGuard starts with earlier observations for the same organization, dataset, currency, unit, supplier and product. It needs **20 comparable observations**. Price and quantity can fall back to the product across suppliers. Delivery can fall back to the supplier across products. Currency and unit boundaries remain in force.

The [history index](src/dguard/history.py) processes orders by day, excludes same-day observations and uses only available records within the lookback. With delivery known in retrospective mode, availability is delayed through completion. The screened policy admits eligible normal or insufficient-history observations, excludes warnings and anomalies and revokes conflicting keys prospectively. Feature extraction sets the freeze boundary for the operation. Assessment targets after a private cutoff cannot extend that history.

For sorted finite values, quantiles interpolate linearly at zero-based position $(n-1)p$. For observation $x$, median $m$ and difference $d=x-m$,

$$
m=Q_{0.5},\quad MAD=\mathrm{median}(|x_i-m|),\quad IQR=Q_{0.75}-Q_{0.25}
$$

$$
z^*=0.67448975\,d/MAD,\qquad \text{relative change}=d/|m|
$$

The relative change is unavailable at zero median. With both spreads positive, a trigger requires **both** $|z^*|>3.5$ and an observation strictly outside $[Q_1-1.5IQR,Q_3+1.5IQR]$. If either spread is zero, the trigger becomes $|d|>\max(a,b|m|)$.

| Feature | Lookback | Absolute tolerance a | Relative tolerance b |
|---|---:|---:|---:|
| Unit price | 365 days | 0.01 | 10% |
| Quantity | 730 days | 0 | 25% |
| Delivery duration | 730 days | 2 days | 20% |

**Worked price comparison.** ORDER-9 has 156 exact observations, median 325, MAD 4, quartiles 321 and 328, and IQR 7. Its price of 1,630 is 401.54% above the median. The modified z-score is 220.05 and the fences are 310.50 and 338.50. Both tests trigger.

**Relationships** use a 730-day window. The share is the exact pair count divided by comparable product count. With known entities, at least 40 product observations and 10 supplier observations, a positive share below 2.5% is rare. A supported zero-count pair is classified separately as a new pair. An unseen supplier or product gives limited evidence and blocks release. An anomalous feature makes the overall context anomalous. Otherwise at least two assessed features are needed for normal status. See [statistical policy](config/statistics.yaml) and [context evaluation](src/dguard/contextual.py).

## Isolation Forest

A purchase can be unremarkable on one field and unusual in combination. Isolation Forest partitions feature space with random splits. Observations isolated in fewer splits tend to look more unusual. No error labels are required for this fit.

- **Core features.** `price` and `volume` derive from price and quantity deviations. Retrospective mode adds `duration`. Use the modified z-score when available, otherwise the relative change. Map finite deviations $v$ to $\mathrm{sign}(v)\log(1+|v|)$. `share` is the supported relationship frequency. Limited share is missing. The core models do not use raw supplier IDs or assessment labels as predictors.
- **Eligibility.** Require deterministic pass and at least two finite numeric deviation features. Fit on eligible historical examples available by the training boundary. Keep only columns with more than one distinct finite training value. Fit a median imputer exclusively there and reuse its statistics and feature order.
- **Estimator.** Both [order](config/model_order.yaml) and [retrospective](config/model.yaml) use 200 trees, 256 samples per tree, `max_features=1.0`, `contamination="auto"`, `bootstrap=False`, `random_state=42` and one job. The model configuration also supports feature variants. The shipped core model does not consume the optional band-price feature.
- **Direction.** Scikit-learn gives more unusual lines lower `score_samples`. DGuard uses $s=-\mathrm{score\_samples}(X)$ and records a model alert when $s\ge t$. Larger transformed scores are more unusual. Neither this quantity nor the 0–100 ML component is a fraud probability.

Model restoration checks versions, feature order, configuration, contracts, integrity and dimensions. A missing or incompatible model cannot authorize release. See [feature engineering](src/dguard/features.py) and [estimator implementation](src/dguard/ml_model.py).

## Calibration

Two organizations can have different price volatility, purchasing frequency and supplier mix. A common numerical cutoff can therefore produce different review volumes. The private workflow estimates a boundary from each organization's own later historical scores.

1. Sort the distinct historical dates. For $D$ dates use the first $\lfloor 4D/5\rfloor$ for fitting and reserve the remainder. Never split a date. The fit requires at least 256 eligible rows and varying training evidence.
2. Extract training features separately so later conflicts cannot change earlier fit examples. Retrospective training excludes deliveries unavailable at the boundary. Score the later eligible history with the fitted pipeline. The final cutoff covers the reference period including known retrospective completions.
3. Set `DGUARD_ALERT_RATE` before validation. The default fraction $r=0.05$ can be changed within $0.0002\le r<1$. Require $n\ge\max(100,\lceil 1/r\rceil)$ valid, varying calibration scores in $(0,1]$.
4. Sort scores ascending as $s_1,\ldots,s_n$. Allow $k=\lfloor nr\rfloor$ alerts. The threshold is the next floating-point value above $s_{n-k}$ toward positive infinity. The detector uses an inclusive comparison, so scores tied across the boundary stay out together. If no alerts can be supported, calibration stops with limited readiness.
5. Persist the policy, periods, count, threshold, observed count and rate, distribution percentiles and training fingerprint with the reference. Reopening checks the saved policy. Changing the environment does not recalibrate an active version.

For the two seeded examples, 50 of 1,000 calibration scores met the threshold. Their empirical distributions differed, giving **0.492676** and **0.503922**. The budget controls historical detector volume. It estimates neither true prevalence nor a future rate of final flags. Insufficient history requires more evidence or conservative assessment without a model. Older uncalibrated private bundles require explicit retraining. See [reference lifecycle](src/dguard/dashboard/reference.py).

## Reliability scores

The default [decision configuration](config/decision.yaml) uses the same fusion and review threshold in both modes. All displayed scores below are on 0–100 when available. Let $C(x)=\min(100,\max(0,x))$.

| Score | Computation and interpretation |
|---|---|
| Quality $Q$ | $100(1-\sum w_i e_i/\sum w_i)$ over applicable checks. Higher means fewer weighted failures. Unavailable if the denominator is zero. |
| Anomaly $A$ | $C(0.30S+0.70M)$ for complete required evidence. Higher means greater combined concern. Missing required evidence leaves it unavailable. |
| Risk $R$ | $\max(100-Q,A)$ when both exist. Higher means greater review concern. Critical failure overrides to 100. |
| Confidence $B$ | $100(\sum c_j+I_M)/(f+1)$ for eligible outcomes. Higher means better evidence support. Missing features contribute zero. |
| Trust $T$ | $(100-R)B/100$ when both are available. Higher means greater suitability for release. Critical failure clears trust. |

**Quality weights.** REQUIRED, TYPE, KEY, GROSS and CONFLICT weigh 2 each. QUANTITY, PRICE, CODE_FORMAT, SUPPORTED, ADJUSTMENT, DATE and DELIVERY weigh 1 each. A failed check contributes once per rule with severity 1 for critical, 0.5 for warning and 0 for informational. Passing contributes zero penalty. REPLAY has no weight. Skip disabled or inapplicable checks, unavailable prerequisites and redundant KEY penalties caused by TYPE or REQUIRED. The audit lists the checks used.

**Statistical component.** For each supported numeric feature let $w$ be the distance from the median to the fence in the direction of the observation. Strength is $\min(|z^*|/3.5,|d|/w)$, substituting 2 for the second term if width is zero. For zero spread use absolute deviation divided by tolerance, or 2 for a nonzero change and 0 otherwise if tolerance is zero. A rare relationship contributes $2-\mathrm{share}/0.025$, other assessed relationships zero. $S=C(50\max_j \mathrm{strength}_j)$ requires normal or anomalous aggregate context and a usable strength.

**Forest component.** With a usable model result, $M=C(50+50(s-t)/0.10)$. The threshold maps to 50. Required evidence includes unit price, quantity, aggregate statistics and model. Detector disagreement is recorded. The weighted policy applies no agreement bonus.

**Confidence and routing.** For $f$ enabled context features, each assessed feature contributes $c_j=\min(1,n_j/20)$ times 1 for exact evidence or 0.8 for fallback. $I_M$ is 1 when the model component is available and 0 otherwise. Unavailable scores are never replaced with zero to permit release. [Scoring code](src/dguard/scoring.py) computes the indices and [decision code](src/dguard/decisions.py) applies the gates.

**Audited example — ORDER-9.** Quality 100 and confidence 100 reflect valid arithmetic and full support. The price deviation saturates $S$ at 100. Using $s=0.51252533$ and $t=0.49267638$ yields $M=59.9245$. Anomaly is $0.30(100)+0.70(59.9245)=71.9471$. Risk is 71.9471 and trust is 28.0529. Risk alone crosses 55, so the final result is **Flag** despite complete evidence.

## Evaluation

### Company example

The [generator](src/dguard/dashboard/company.py) creates separate historical and assessment CSVs plus one-based scenario labels. The first demonstration had already been inspected. The repeat changes the seeds but retains the same scenario design. Both are regression examples. Neither is an untouched real-world benchmark.

| Measurement | Original seeds 92021 / 92022 | Repeat seeds 93021 / 93022 |
|---|---:|---:|
| Historical / trained / calibration / excluded | 5,000 / 3,840 / 1,000 / 160 | 5,000 / 3,840 / 1,000 / 160 |
| Threshold | 0.492676 | 0.503922 |
| Calibration alerts | 50 / 1,000 | 50 / 1,000 |
| Inputs / accounted for | 100 / 100 | 100 / 100 |
| Accept / Flag / Quarantine / Replay | 64 / 24 / 11 / 1 | 64 / 24 / 11 / 1 |
| Required evidence on passes | 86 / 88 (97.73%) | 86 / 88 (97.73%) |

**Before and after compatible history.** In independent workspaces the original assessment without history yielded 0 accepts, 88 uncertainty holds, 11 quarantines and 1 replay. With history, 64 lines passed, 20 went to anomaly review and 4 to uncertainty review. Workload fell from 99 to 35. The same structural errors and replay were intercepted. Eleven failures comprise four bad totals, three invalid quantities, two missing suppliers and both sides of one conflicting key.

**Confusion matrix per run.** On the 88 deterministic passes, mark price, volume and combination scenarios as positive. A positive prediction means an anomaly review under the full routing policy. This measures a specific detection task, not standalone forest quality.

| Scenario label | Anomaly review | No anomaly review |
|---|---:|---:|
| Injected unusual behavior | 16 TP | 0 FN |
| Ordinary, bulk or novelty | 4 FP | 68 TN |

Six price, six volume and four combination scenarios triggered reviews. All four legitimate bulk purchases were false positives. The 68 true negatives include 64 accepts and four novelty holds. Those four still require human attention. Required evidence covers two more lines than automatic-release eligibility might suggest because entity novelty can independently block release.

- Precision = TP / (TP + FP) = **80%**.
- Recall = TP / (TP + FN) = **100%**.
- F1 = 2TP / (2TP + FP + FN) = **88.89%**.
- False-positive rate = FP / (FP + TN) = **5.56%**.

To regenerate the alternate pair in a separate ignored directory, run this Python snippet in the installed environment. Keep labels separate until after both assessments. Join scenario row numbers to the source-position suffix of `record_id` in Audit JSONL. Use validation status `passed` and review value `anomaly`, not every logical Flag.

~~~python
from pathlib import Path
from dguard.dashboard.company import generate

generate(Path("data/company-repeat"), history_seed=93021, assessment_seed=93022)
~~~

## Frozen research

The [registered comparison](config/final_evaluation.yaml) asks how many confirmed structural errors are intercepted and how statistics, forest and hybrid policies trade contextual detection against workload and suspicious releases. It predates private historical-tail calibration.

Two synthetic 50,000-line populations use seeds 42 and 73021. Stored chronological assignments approximate 70% training, 15% validation and 15% test by day with duplicate groups together. The original study selected settings on development evidence and froze them for final evaluation. Neither validation nor test augments the reference. Earlier work inspected novelty on the original 7,523 reserved rows. Seed 73021 used its own training-only fit because model source and scope prevented transfer. Its 7,573 test rows form the other population. Both modes assess the same lines.

Across 15,096 distinct test lines, all 311 confirmed structural errors were intercepted. All 30,192 mode-specific outcomes reconciled. The structural comparison also recorded 17 false positives on the original population and 18 on the independent population per mode. Detector rates below use contextual targets among deterministic passes. Operational workload and suspicious releases include the shared safeguards. An undefined precision means no positive prediction.

**Original order-time comparison** from the [packaged results](src/dguard/dashboard/research.yaml).

| Method | Precision | Recall | F1 | FPR | Workload | Suspicious releases |
|---|---:|---:|---:|---:|---:|---:|
| Rules | Undefined | 0% | 0% | 0% | 1,308 | 48 |
| Statistics | 4.57% | 56.48% | 8.45% | 17.63% | 2,028 | 28 |
| Isolation Forest | 5.70% | 66.67% | 10.50% | 16.48% | 1,986 | 36 |
| Either detector | 4.65% | 75.00% | 8.76% | 23.00% | 2,406 | 27 |
| Both detectors | 6.08% | 48.15% | 10.80% | 11.49% | 1,608 | 37 |
| Hybrid | 7.14% | 70.37% | 12.96% | 13.69% | 1,780 | 32 |

**Hybrid across populations and modes**

| Population and mode | Precision | Recall | F1 | FPR | Workload | Suspicious releases |
|---|---:|---:|---:|---:|---:|---:|
| Original order | 7.14% | 70.37% | 12.96% | 13.69% | 1,780 | 32 |
| Original retrospective | 11.32% | 71.30% | 19.54% | 8.35% | 1,466 | 27 |
| 73021 order | 8.75% | 74.44% | 15.65% | 14.18% | 1,853 | 34 |
| 73021 retrospective | 11.88% | 72.18% | 20.40% | 9.77% | 1,568 | 34 |

**The predictive targets were missed.** Hybrid reduced workload compared with safeguarded statistics but released more suspicious lines in all four comparisons. In original order mode it saved 248 reviews at the cost of four more suspicious releases. The much easier company example cannot supersede these results.

## Technology

| Component | Use |
|---|---|
| Python 3.12+ | Typed records, Decimal arithmetic, date handling, local CLI and workspace orchestration |
| Streamlit and Altair | Session-based dashboard, controls and interactive histograms |
| pandas and NumPy | Profiling, tabulation, numeric feature matrices and scoring |
| scikit-learn and joblib | Training-only imputation, Isolation Forest and trusted model persistence |
| openpyxl and PyYAML | Workbook input and versioned configuration |
| Pytest | Unit, integration and Streamlit AppTest regression checks |
| Git, GitHub and GitHub Actions | Source history, documentation and automated verification configuration |

See [package metadata](pyproject.toml) for pinned versions and optional extras.

## Repository

~~~text
DGuard/
├── streamlit_app.py             Dashboard entry point
├── pyproject.toml               Packaging, dependencies and CLI
├── PROJECT_SPEC.md              Design constraints and phase history
├── .streamlit/config.toml       Approved visual settings
├── .github/workflows/ci.yml     Windows and Ubuntu verification
├── config/                      Schema, rules, statistics, models and policies
├── src/dguard/
│   ├── ingestion.py, schema_mapping.py, normalization.py, bronze.py
│   ├── profiling.py, rules.py, validation.py, duplicates.py
│   ├── history.py, contextual.py, statistics.py, features.py, ml_model.py
│   ├── scoring.py, decisions.py, routing.py, pipeline.py
│   ├── application.py, cli.py, doctor.py, demo.py
│   ├── evaluation.py, research_metrics.py, research_reporting.py
│   └── dashboard/
│       ├── app.py, views.py, theme.py, design.css
│       ├── services.py, resolution.py, intelligence.py, reference.py
│       └── company.py, research.yaml
├── scripts/                     Demonstration and research commands
├── tests/                       Engine, lifecycle and dashboard tests
└── docs/                        Operator guides, research index and screenshots
~~~

This is a selected source map. Generated datasets, private model bundles, reports and virtual environments are deliberately omitted. See [architecture](docs/ARCHITECTURE.md), [dashboard operation](docs/DASHBOARD.md), [CLI examples](docs/USER_GUIDE.md) and [troubleshooting](docs/TROUBLESHOOTING.md).

## Verification

The Windows release candidate passed **213 tests** (199 existing and 14 interactive checks) with zero failures and **200/200 retained research fingerprints**. The package dependency check reported no broken requirements. These are local observations. The [workflow](.github/workflows/ci.yml) configures Python 3.12 on Windows and Ubuntu for tests, public-mode smoke checks, synthetic CLI routing and reuse, builds and wheel inspection. Check the workflow on the exact release commit before publishing.

~~~powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\dguard.exe --help
.\.venv\Scripts\dguard.exe demo
~~~

Tests cover ingestion, normalization, structural rules, statistical groups, feature engineering, training and calibration, chronological boundaries, scope isolation, corrupted or missing models, persistence, scoring, decision precedence, dashboard workflows, public restrictions, conservation and idempotency. The CLI also exposes `doctor`, `init-demo`, `profile`, `validate`, `assess`, `review` and `evaluate`. Its default workspace is `~/.dguard`. Use a separate trusted `--home` per demo size.

**Research verification requires the retained private artifacts.** A clean clone can run the small demo and tests but cannot reconstruct the original archive from the aggregate YAML. Follow the [research restoration guide](docs/RESEARCH.md) before attempting either command sequence.

~~~powershell
.\.venv\Scripts\dguard.exe evaluate
~~~

The command above verifies retained evidence. The following optional reproduction step requires the trusted research checkout and inputs, installs the declared research extra and writes a new timestamped report. Keep the original results intact.

~~~powershell
.\.venv\Scripts\python.exe -m pip install -e ".[test,research]"
.\.venv\Scripts\python.exe scripts\evaluate_final.py
~~~

## Security

- **Public mode** (`public`) explicitly restricts access to synthetic data. Public interactive mode also accepts non-confidential demonstration uploads. Only the exact setting `DGUARD_MODE=local` enables private dashboard operations. Keep local mode on loopback with a trusted operator. The mode setting is not authentication.
- **Private history** persists under `%LOCALAPPDATA%\DGuard\references` on Windows, falling back to `~/DGuard/references` when LOCALAPPDATA is absent. Restrict access. Bundles include the original uploaded source. Use only locally trusted keys and joblib artifacts. Integrity hashes do not authenticate the creator.
- **Scope and time** are checked independently. A reference cannot be used simply because its headers match. Training is explicit. The built-in synthetic demo initializes its own resources separately.
- **Retention** differs by interface. Dashboard assessment files are temporary. Reset removes the session workspace. Saved references persist. Replay protection applies within the relevant workspace, scope and mode. Separate dashboard sessions do not share a release ledger. Use a fixed private CLI workspace when persistent publication history is required.
- **Exports** can disclose identifiers, raw data, explanations and reviewer notes. The assessment summary can contain the full private reference key in `reference_version`. Keep it private. CSV exports escape spreadsheet formula prefixes, which is separate from redaction. Git exclusions are a safety net, not encryption. See [security guidance](docs/SECURITY.md).

## Limitations

Legitimate bulk orders can look anomalous. New suppliers, sparse products and incompatible units can force holds. Poorly screened history, seasonal shifts and commercial changes can make a baseline misleading. Private models need enough varied, compatible history and explicit replacement when the purchasing environment changes. A historical alert budget cannot guarantee future workload.

The evaluations are synthetic. Neither the dashboard nor passing tests establish production accuracy, enterprise access controls, encryption, regulatory compliance or secure multi-tenancy. Large workbooks and concurrent runs can exhaust memory. Validate capacity, privacy and release policy before considering operational use.

## Future work

Potential extensions include quantity-aware bulk baselines, drift monitoring, governed updates from reviewed history, trials with real procurement teams, authenticated role-based workflows, ERP integration and larger-scale deployment testing. These are future possibilities.
