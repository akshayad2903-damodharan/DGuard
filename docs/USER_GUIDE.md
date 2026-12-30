# Local operator guide

Use PowerShell in the repository containing pyproject.toml. After installation the
absolute executable path works from other directories too.

~~~powershell
$dg = (Resolve-Path .venv\Scripts\dguard.exe).Path
$env:DGUARD_HOME = Join-Path $env:LOCALAPPDATA "DGuard private"
& $dg --version
& $dg doctor
& $dg init-demo
& $dg demo
& $dg demo --mode retrospective
& $dg --home "$env:LOCALAPPDATA\DG Medium" demo --size medium
~~~

Use a separate home per demo size. Seed 8103 produces 960 earlier rows across
12 supplier-product combinations. Repeated observations allow direct and fallback
comparisons. The first seven orders illustrate ordinary input, a bad gross amount,
a price spike, a legitimate bulk line, an unseen supplier, an unseen product with
insufficient history and a conflicting key. The last two rows replay the first and
conflict with the seventh. The example labels describe intent only. See demo/demo.json
for input and model hashes. The demonstration has no benchmark interpretation.

## Try external input

~~~powershell
"po_id,line_item_id,partner,item_code,order_date,units,item_cost,total_amount,currency,uom","PO12,01,S1,P7,2025-02-01,3,5.00,15.00,USD,EA" | Set-Content -Encoding ascii "$env:DGUARD_HOME\input.csv"
'{"partner":"supplier_id"}' | Set-Content -Encoding ascii "$env:DGUARD_HOME\map.json"
$common = @("$env:DGUARD_HOME\input.csv","--organization","example","--dataset","orders","--mapping","$env:DGUARD_HOME\map.json")
& $dg profile @common
& $dg validate @common --reference 2025-03-01
& $dg assess @common --reference 2025-03-01 --mode order --no-history
~~~

The sample passes arithmetic but goes to review without evidence. The profile prints
counts only. Success (0) includes valid batches with quarantines or flags. Exit 1
means an operational failure and 2 means invalid command syntax. Run --help after any command.

An assessment contains the new lines. A reference is the original historical source
matching a trusted fitted model. A model contains fitted preprocessing and forest
state, feature order and metadata. Training is a separate administrator operation.
Never set the model directory from an upload. Without a compatible bundle, screening
continues with uncertainty holds. No automatic training occurs.

For an administrator-provisioned model, set DGUARD_MODELS to a trusted parent
containing phase5_order or phase5 subdirectories with forest.joblib and manifest.json.
Replace --no-history with --history followed by the training CSV path. Provide
the exact source bytes and matching organization and dataset. New order dates must
follow the cutoff. A custom --mapping applies to the incoming file only. History
must use recognized headers. --sheet applies to both Excel sources. Use order for
new lines and retrospective only for orders completed by --reference. Use a separate
workspace for comparing modes on the same file.

Reports live under reports/<scope>/<batch> within the workspace. Bronze keeps
original parsed values. Inspect audit.jsonl for scores and reasons, queue.jsonl
for review order and manifest.json for the scope and batch ID. Review appends a
private event without automatic release. Supply values from that external batch.

~~~powershell
& $dg review --scope $scope --batch-id $batch --record-id $record --reviewer analyst01 --disposition further_evidence --reason-file $reasonFile
~~~

Other dispositions are confirmed_legitimate, confirmed_error and correction_required.
Keep the UTF-8 reason file private. A corrected version requires independent reconciliation.
