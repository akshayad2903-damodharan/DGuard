# DGuard public release checklist

## Before hosting

Use a reviewed revision containing the root launcher, requirements.txt, pyproject.toml, .streamlit/config.toml, config YAML and the complete src/dguard package including dashboard/public_demo.py, design.css and research.yaml. Keep secrets.toml, generated CSVs, virtual environments, models, private references, reports and review exports out of Git. Confirm GitHub Actions passed for that revision on both operating systems. A previous commit's checks do not verify pending edits.

In a fresh checkout, run the following from the repository root using Python 3.12.

~~~sh
python -m pip install -r requirements.txt
python -m pip check
python -m streamlit run streamlit_app.py --server.address 127.0.0.1
~~~

Leave all DGuard environment overrides unset. For the full test suite install the test extra as described in the [README](../README.md#installation). Research Lab uses packaged aggregates. Verifying the original research archive is a separate local check.

## Community Cloud settings

After release approval, use [Streamlit Community Cloud](https://share.streamlit.io/) and open the existing app settings. Follow the [deployment instructions](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy).

| Field | Value |
| --- | --- |
| Repository | akshayad2903-damodharan/DGuard |
| Branch | main after the reviewed release is present |
| Main file path | streamlit_app.py |
| Advanced settings | Python 3.12 |
| Secrets | Optional top-level mode below |
| App URL | Keep the existing address |
| Sharing | Public demonstration with non-confidential data only |

No environment variables are required. The launcher defaults to public_interactive when DGUARD_MODE is absent. Explicit public selects synthetic-only behavior. Never set it to local on a hosted server. Leave DGUARD_HISTORY, DGUARD_MODELS, DGUARD_CONFIG, DGUARD_HOME and DGUARD_ALERT_RATE unset. The launcher limits numerical threads. No account credentials or database are needed by the app.

Community Cloud [dependency discovery](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies) selects requirements.txt ahead of pyproject.toml. Its local package requirement installs the dashboard extra using the pinned project metadata. Keep the root entrypoint and configuration together. No Windows-specific constraints file is required.

## Interactive acceptance check

After approval, publish the reviewed revision to the configured branch. The updated launcher needs no mode secret. To pin interactive mode on the existing app, open Settings and edit Secrets. Replace any existing top-level DGUARD_MODE value with the following above any TOML tables. A stale public override disables both uploaders.

~~~toml
DGUARD_MODE = "public_interactive"
~~~

Streamlit exports root secrets to the server environment. The dashboard checks this exact value for both widgets and operations. Never commit secrets.toml. Restart the app and verify the Public interactive badge in a fresh session. To disable uploads set the value to "public" and restart.

Public demonstration environment. Upload only synthetic or non-confidential procurement data. Do not upload sensitive organizational information.

1. Download the generated Northwind example pair from Reference Intelligence. Upload the 5,000 earlier lines there. Use Northwind and purchasing, confirm mappings, validate, train in order mode, inspect calibration and choose Activate session reference.
2. Upload the 100 later lines in Data Intake with the same identifiers. Activate, profile and assess using the session reference. Check the routes and export as in steps 4 and 5 below. Home also offers synthetic runs.
3. Open a separate browser session while the first is active. Confirm no data, reference or review carries over. Use Reset session then Clear Session Data in the first and verify the empty workspace.

The server ceilings can be lowered with positive integer root settings DGUARD_MAX_UPLOAD_MB (10 MiB per file), DGUARD_MAX_HISTORY_ROWS (5000), DGUARD_MAX_ASSESSMENT_ROWS (1000) and DGUARD_MAX_COLUMNS (50). Use UTF-8 CSV, flat JSON arrays or simple XLSX. Export plain values for complex spreadsheets. Workbook checks include 128 archive members, 20 MiB expanded, bounded XML complexity and sparse coordinates. Use headers up to 128 characters and cells up to 512. The general server transport cap remains 32 MiB for local use. Interactive checks apply per file.

One worker admits one expensive screening, fit or assessment at a time with at least 30 seconds between public training starts. Busy visitors may need to retry. Sessions retain their own history and estimator. The assessment adapter stages only its own fitted model in temporary storage. Never upload model files or share download URLs. Temporary files, memory and download links depend on runtime cleanup. There is no authentication, secure erasure guarantee, distributed rate limit or aggregate visitor memory quota. Check cloud memory and latency before wider sharing.

### Local capacity observations

In a Windows service-level check with 5,000 generated historical lines and 1,000 assessment lines (ten copies of the example with distinct order prefixes), screening took 8.54 s, fitting through activation took 0.20 s and assessment took 5.89 s. The process peaked at 204.3 MiB. The Streamlit process in the separate 5,000/100 Edge walkthrough with the Secrets setting peaked at about 269 MiB. These are local observations for CSV, not Cloud capacity guarantees or worst-case workbook estimates. Keep the reduced row ceilings until hosted concurrency and memory are measured.

## Synthetic-only acceptance check

For this check explicitly set DGUARD_MODE to "public" on a separate local test run.

1. Open a fresh session. Confirm the public notice and absence of company upload, private key and model selection controls.
2. Select Data Intake, then Load synthetic orders. Profile 100 generated lines.
3. Select Reference Intelligence, then Prepare synthetic reference. Expect 5,000 historical lines, 3,840 used for fitting and 1,000 for calibration. The default order threshold is approximately 0.492676.
4. Select Reliability Assessment, then Assess synthetic orders. Reconcile 64 accepts, 24 flags, 11 quarantines and one replay. Export Accept and count 64 data rows.
5. Inspect each route, open Model & scores, record a fictional review and check that a second session sees no event. Check Research Lab and System Health. Confirm reset clears the active session.
6. Check resource use during cold initialization and concurrent visits. Verify the actual hosted URL in a new browser before adding it to the README.

## Runtime boundaries

Only fixed synthetic CSV bytes and the serialized synthetic model, manifest and statistics are cached per process. No private store is opened for this workflow. The reference is generated on demand and reused until the worker restarts. Quick demos use their own session workspaces. The server serializes expensive synthetic operations. Simultaneous visitors may wait. Model loading uses files created by DGuard in server-owned temporary storage.

Review text and assessment outputs are session-specific and ephemeral. Use fictional names and notes. Reset is not a secure deletion guarantee. Never enter confidential information. For approved private uploads use the [trusted local workflow](REFERENCE.md) on a separate loopback server.

Free-tier capacity and uptime depend on the hosting service. Do not rely on persistent files or uninterrupted availability. If a release fails, restrict access and restore a previously reviewed revision through the normal approval process. Do not disable the public-mode guard to troubleshoot.

