# Troubleshooting

* Missing project or environment. Use git rev-parse --show-toplevel in the inner
  DGuard folder. Look for pyproject.toml and config. Follow README setup if the
  environment is missing. Use the exact interpreter from that environment.
* Dependency mismatch. Run python -m pip check and dguard doctor with that environment.
  Reinstall the matching wheel or editable extras. Optional Pillow is only used for
  figures. Use constraints-win312.txt with pip install -c for tested runtime pins.
* Missing model or history. Initialize a synthetic demo, or provide the approved
  model directory and exact historical source for the chosen dataset and mode.
  Review holds instead of lowering thresholds. Do not relabel a different organization.
* Mapping rejected. Check the first row, sheet name, original headers, required
  columns, duplicate aliases, JSON shape and limits. See DATA_SCHEMA.md.
* Existing batch. Identical runs reuse the manifest. A different configuration on
  the same file can be refused. Preserve the original and investigate before using
  a separate experimental workspace. Moving operational batches can defeat deduplication.
* Stale writer.lock. Stop new submissions and confirm with the owner that no worker
  or other process is active. If uncertain leave the lock alone. Back up the full
  scope, inspect .pending-* and completed manifests, then have an administrator
  archive only a confirmed orphan lock and incomplete staging outside the scope.
  Never delete an active lock or completed audit. Retry and reconcile counts.
* MemoryError. Stop competing workloads, restart the process and set numerical
  thread variables before launching Python as in README. Check RAM, Windows commit
  and paging capacity. Keep diagnostics private. Do not disable limits or silently
  discard records. See RELIABILITY.md.

## Resource boundaries

Default limits from settings.yaml apply to each input and reference separately.
32 MiB file bytes, 100,000 rows and 128 MiB declared expanded XLSX size are the
current ceilings. JSON must be a flat array and is parsed in memory before checking
row count. CSV and workbook rows are materialized too. Large jobs can exhaust memory
before a row ceiling is reached. File and row violations reject the batch, with
incompatible history resulting in unavailable evidence. To customize limits, copy
the complete config directory to a private location, edit settings.yaml and set
DGUARD_CONFIG to that directory before process startup. Preserve the original for
research. Changing schema, rules or statistics can invalidate model contracts.

Choose --home before the subcommand. It controls output, demo artifacts and staging.
TEMP/TMP control system scratch storage. DGUARD_MIN_FREE_MIB defaults to 64 and
sets a pre-assessment free-space check only. Use filesystem quotas for hard storage
limits and monitor growth. Reserve more for large jobs. Keep one writer active.
Use a short local path if Windows reports excessively long filenames.
