# Private research index

Keep these paths relative to the authoritative source checkout. Frozen work does
not ship in the application wheel apart from configuration and evaluation code.

| Evidence | Local location |
|---|---|
| Original orders and labels | data/synthetic/ |
| Independent orders, labels and seven locked hashes | data/locked-73021/lock.json and adjacent files |
| Original forests and training manifests | models/phase5_order/ and models/phase5/ |
| Model hashes, columns, cutoffs, thresholds and source hashes | config/phase6_lock.yaml |
| Validation and detector reports | reports/validation/, reports/context/, reports/ml/ |
| Policy selection | reports/decision_research/ |
| Registered design | config/final_evaluation.yaml |
| Original final results | reports/final_evaluation/20261230T170543Z/ |

Inside the final directory, protocol.json records dataset fingerprints and protocol.sha256
pins the registration. manifest.json contains all partition, model and output fingerprints.
Read FINAL_RESEARCH_REPORT.md, metrics.json and figures/. comparisons.csv measures
detectors, operations.csv adds uncertainty safeguards. Additional CSV files cover
ablations, ranking, cohorts and intervals. The two modes reuse the same populations.

Original orders SHA-256 48a69495786d3101cc4a4988c63ec3c0417cbece65de216c38b0a35b1d0c0c09.
Independent orders SHA-256 a3a909a49a37d2a8f5487145439e1f403d19f6d93fa40fbcc44a5d48979bc59c.
Original order model 8d57bd9552ba54f181dfd83f0d8c3c016704d6201da0a55832064737bc586f11.
Retrospective model ac0af9bd6ad66a0da057db93d752760145412a67d41f3786f22f6e923339e840.

## Backup and restoration

Stop writers. Copy the listed private trees, the trusted matching checkout and the
original environment/version records to a versioned encrypted offline backup with
restricted access. Save an independent checksum inventory separately. Include ignored
files explicitly. Preserve file bytes, line endings and directory names. Never rely on
Git for private artifacts. Test restoration into an empty isolated location. Compare
checksums with the trusted inventory before loading any Python models. Do not
overwrite a working dataset or regenerate a missing locked benchmark.

Use a trusted repository root and original configuration with no custom overrides.
The first command verifies retained evidence. Only the final command reruns the study.
It creates a new timestamp directory. The editable test extra provides pytest metadata.

~~~powershell
.\.venv\Scripts\dguard.exe evaluate
.\.venv\Scripts\python.exe -m pip install -e ".[test,research]"
.\.venv\Scripts\python.exe scripts\evaluate_final.py
~~~

Retained original artifacts are required for verification and reproduction. A fresh
checkout can run the independent small demo without them. Phase 8 changed ingestion
buffering and portable configuration lookup outside the frozen implementation list.
Keep the original source snapshot for exact historical comparisons. Never tune on
either known final population. Any redesign needs fresh development and evaluation data.
