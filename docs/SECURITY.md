# Local trust boundary

Use one private OS account and restrict each workspace to trusted operators. Keep
DGUARD_HOME, DGUARD_CONFIG, DGUARD_MODELS, TEMP and TMP away from uploads,
shared folders and synchronization. Git ignores do not prevent OneDrive sync.
Raw Bronze, audit, reasons, reports, failure files and model metadata are sensitive.
Keep separate workspaces and trusted model directories for different customers.
Scope checks and reviewer names provide no authentication or authorization.

Never run demo in an untrusted existing directory. Joblib deserialization executes
trusted Python content. Never accept a supplied pickle, bundle, configuration,
manifest or workspace as an upload. File hashes detect corruption but an attacker
with write access can replace both file and hash. Verify provenance independently.
The CLI accepts no model upload. External CLI assessment uses the administrator's
DGUARD_MODELS path. The local dashboard can also activate a privately trained
[reference](REFERENCE.md). Protect its key and the assessment summary export,
which can contain the full key. A foreign scope is checked before loading. The frozen loader
checks package versions, configuration, feature order, model integrity and feature
count. The pipeline also checks the exact historical source and cutoff. A missing
or incompatible model blocks automatic release. A changed demo fails integrity
checks and requires a fresh home. Never point a training command at frozen artifacts.

Reject untrusted formulas and Excel errors. Current CLI reports are JSON and JSONL.
Use application.spreadsheet_cell for each untrusted text field and header before
CSV export with a proper quoting writer. It prefixes formula-like values with an
apostrophe. Retain original evidence separately. Recheck handling in the intended
spreadsheet before enabling downloads. Prefer typed text cells for spreadsheets.

Resource limits reduce accidental misuse. They do not sandbox malicious parsers,
prevent all archive expansion attacks or guarantee confidentiality. Use synthetic
data only for any future public demo. Real uploads require separate review, access
controls, per-session storage isolation, quotas, retention and verified deletion.
No distributed locks, enterprise security or durable hosted storage are provided.
