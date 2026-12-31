# DGuard dashboard verification

## Visual walkthrough

The [previous home](screenshots/home.png) and [previous overview](screenshots/overview.png) used a plain navigation list and a large routing diagram. The redesigned workspace keeps the dataset, access mode and reset action together. Decision counts and evidence coverage come before the detailed charts. All images below are local Edge captures with synthetic fixtures.

| Page | Workflow |
| --- | --- |
| [Home](screenshots/redesign/home.png) | Start a demo or inspect the current workspace and Bronze-to-Silver flow. |
| [Data Intake](screenshots/redesign/upload.png) | Upload, identify the source, [map](screenshots/redesign/mapping.png), [resolve](screenshots/redesign/resolve.png) and [activate](screenshots/redesign/activate.png). Check the pending status before switching batches. |
| [Data Profiling](screenshots/redesign/profile.png) | Check completeness, duplicate candidates, field types and distributions. |
| [Reliability Assessment](screenshots/redesign/assess.png) | Inspect evidence readiness and choose the assessment date and mode. The synchronous service exposes start and return. The intervening list describes planned work. |
| [Decision Overview](screenshots/redesign/overview.png) | Reconcile physical routes and inspect risk, coverage and workload. |
| [Decision Center](screenshots/redesign/center.png) | Search and filter, select a line or export matches. |
| [Transaction Explainability](screenshots/redesign/explain.png) | Compare observations with historical evidence and inspect rule findings and scores. |
| [Human Review](screenshots/redesign/review.png) | Record a confirmed event. Identity is self-reported. The automated routing decision stays intact. |
| [Research Lab](screenshots/redesign/research.png) | Compare frozen results, operational cost and limitations across populations. |
| [System Health](screenshots/redesign/health.png) | Check environment, configuration and session diagnostics. |

[1920](screenshots/redesign/v1920.png) / [1440](screenshots/redesign/v1440.png) / [1024](screenshots/redesign/v1024.png) / [768](screenshots/redesign/v768.png) / [390](screenshots/redesign/v390.png) / [Mobile menu](screenshots/redesign/phone-menu.png)

## Design and operation

The shared theme module provides the shield, favicon, workspace shell, metric groups, routing flow and horizontal bars. The packaged CSS uses navy text, teal actions, blue focus cues and light slate surfaces. Green, amber, red and slate accompany explicit status labels. Keep the configured light theme. A runtime dark switch would require synchronized native controls, grids, charts and custom SVG colors. Recheck tab and sidebar selectors after Streamlit upgrades.

In PowerShell from the repository root, run

~~~powershell
$env:DGUARD_MODE = "local"
.\.venv\Scripts\python.exe -m streamlit run streamlit_app.py --server.address 127.0.0.1
~~~

Use public mode for synthetic-only access. No historical training interface is installed. Never select a common unit without checking all lines. The external test used an explicit single-line confirmation and EA as a test input. All 25 records were flagged with zero historical coverage. No external record screenshots are included.

## Timing observations

Local Streamlit AppTest wall seconds including imports at startup. These are individual observations under variable machine load. Browser rendering time is excluded.

| Operation | Earlier | Redesigned |
| --- | ---: | ---: |
| Startup | 4.293 | 6.887 |
| Page reruns | 0.008-0.106 | 0.011-0.247 |
| Small demo click | 3.514 | 4.230 |
| Small pipeline | 0.749 | 0.771 |
| Medium demo click | 9.412 | 5.082 |
| Medium pipeline | 4.081 | 1.804 |
| Peak MiB | 250.3 | 250.2 |

Startup and some reruns took longer. Repeat under controlled conditions before attributing differences to the UI. Small and medium route counts stayed identical. Run the regression suite with the environment's python -m pytest -q and verify retained output with dguard evaluate. The browser pass covers Edge emulation and selected keyboard interactions. It cannot establish assistive technology conformance or production readiness.
