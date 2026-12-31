# README verification

Scope covers the local DGuard 0.2.0 checkout with private historical calibration. This is a documentation check. The application, policies and retained research were unchanged.

| Check | Result |
| --- | --- |
| Navigation | All 11 page headings match the names and order in dashboard/app.py. |
| Documentation links | Checked internal heading anchors, relative destinations, the existing shield SVG and 12 synthetic PNG captures. |
| Diagrams | Both flowcharts parsed and rendered as SVG with Streamlit's bundled Mermaid in Edge. |
| Dashboard | Captured all pages from a local synthetic session. Trained and activated a company reference, confirmed 100 inputs, inspected the three primary dispositions and downloaded silver.csv. The calibration image was taken before activation. |
| Examples | Parsed and assessed the inline CSV. Its deterministic checks passed and missing evidence held the line. Recreated the three default files byte-for-byte in temporary storage and generated the alternate seed pair and labels. |
| CLI and dependencies | Help and doctor worked, with no blocking diagnostic. The isolated small demo returned 90 accepted, 4 flagged, 3 quarantined and 1 replay. pip check reported no broken requirements. |
| Tests | python -m pytest -q completed with 197 passing tests and zero failures on Windows. |
| Research | dguard evaluate verified 200 retained fingerprints. Compared the published method tables with the packaged aggregates. No frozen study rerun or tuning. |

## Evidence used

The original company run yielded 64 accepts, 24 flags, 11 quarantines and one suppressed replay. The independent no-history comparison held 88 lines for uncertainty. Checked ORDER-9 and ORDER-34 against actual audit entries. The separately seeded result was checked against the retained local calibration evaluation log. The repeat uses the same scenario design. Only synthetic examples are shown in the [README](../README.md).

## Implementation observations

- The assessment summary export includes reference_version when a private reference is used. Treat it as sensitive because this can be the full reactivation key.
- The first training response can retain the earlier readiness message alongside the completed fit until a rerun.
- System Health can warn about an unset administrator model directory even when the private dashboard reference matched.
- No application changes were made for these findings.

## Verification boundaries

Installation commands were checked against project metadata, the workflow and the existing Windows environment. A fresh remote clone, installation into another environment, macOS or Linux execution, remote badge delivery, hosted GitHub rendering and remote CI were not verified. The repository owner must include the dashboard and documentation assets when publishing a revision. Local paths and untracked assets do not establish remote availability.

