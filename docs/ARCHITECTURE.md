# Application interface and hosting preparation

Use dguard.application.inspect for a profile or deterministic summary (supply
reference for validation). dguard.application.assess accepts paths and named scope,
mode, reference, history, model directory and private output directory. It returns
a dict with physical counts, workload, review split, model warning, reuse, timings
and output path. dguard.demo.run(home) returns initialization and assessment dicts.
dguard.doctor.diagnose(home) returns blocking checks and optional warnings. Use these
objects directly. The CLI is a presenter. Never parse terminal output in a dashboard.

The Streamlit workspace uses ingestion.parse, schema_mapping and dashboard.resolution for private uploads.
The frozen pipeline delegates validation, historical features, model scoring and
decision policy to existing modules. Read audit.jsonl by ID for five scores,
score_status, reasons, explanations and evidence. Use silver.jsonl, flagged.jsonl,
quarantine.jsonl and replay.jsonl for dispositions. queue.jsonl and routing.review
support reviewer actions. Show research aggregates separately from live data.
Protect exports using the security guide. The [dashboard](DASHBOARD.md) includes [private calibration](REFERENCE.md). Hosting requires separate setup.

The adapter scopes legacy module paths under a process lock and restores them on
exit. Use one isolated worker per private workspace. Never mix direct pipeline,
training or research calls with this adapter in concurrent threads. Demo generation
stages files in the same home and renames a completed directory. Never initialize
concurrently. The publication lock protects one local scope. There is no cluster
transaction protocol.

## Windows observations from isolated installed wheel

CLI help startup took 1.06 s. The small demo took 2.61 s to initialize including
0.31/0.22 s for the two forest fits. Assessment took 0.91 s including 0.277 s
inference. The repeat took 0.11 s. Peak process working set across these separate
invocations reached 166 MiB. On disk the small workspace used 2,401,768 bytes.
The 1,000-row demo took 2.21 s to initialize, 0.19/0.21 s fitting, 1.51 s assessment,
0.035 s inference, 168.48 MiB peak and 9,355,425 bytes on disk. It routed
988 Silver, 8 flags, 3 quarantines and 1 replay. These are individual stage
observations excluding interpreter startup, subject to caching and machine load.

Start future experiments with one small synthetic session, one numerical thread,
at least 512 MiB process headroom and 128 MiB writable space, then measure the
actual UI separately. These are planning estimates. Verify hosting limits later.
Avoid repeated training, imports, history construction and full audit reads on
every interaction. Cache only trusted immutable synthetic resources keyed by
configuration, model digest, history digest, scope and mode. Never share cached
uploads, historical evidence or decisions between users. Linux has not been tested.
