"""Render the locked experiment locally from reconciled audit measurements."""
import csv
import json
import os
import platform
from importlib.metadata import version
from pathlib import Path

from .evaluation import PIN, digest, dump, verify, reconcile, require
from .research_figures import figures
from .research_metrics import METHODS

COMMAND = r".\.venv\Scripts\python.exe scripts\evaluate_final.py"


def table(rows, fields=None):
    fields = fields.split() if fields else list(rows[0])
    def fmt(x):
        return "NA" if x is None else f"{x:.5f}" if isinstance(x,float) else str(x)
    def line(values):
        return "| " + " | ".join(map(fmt,values)) + " |"
    return "\n".join([line(fields),line(["---"]*len(fields))] +
                     [line(r.get(k) for k in fields) for r in rows])


def write_csv(path, rows):
    fields = dict.fromkeys(k for row in rows for k in row)
    with path.open("w", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fieldnames=list(fields))
        writer.writeheader()
        writer.writerows(rows)


def example(kind, audit, raw):
    e = audit["evidence"]
    scores = ", ".join(f'{k}={v if v is not None else "NA"} ({audit["score_status"][k]})'
                       for k,v in audit["scores"].items())
    history = " ".join(v["explanation"] for v in e["context"]["features"].values())
    action = {"silver":"Retain the audit trail and sample released lines for quality checks.",
              "quarantine":"Resolve the source validation failure or conflicting versions before resubmission.",
              "flagged":"Check purchase terms, supplier identity and supporting history before release.",
              "replay":"Follow the linked original. No duplicate write or separate review."}
    return f"""#### {kind} / line {audit['record_id'].split(':')[-1]}

Input {json.dumps(raw)}. Historical evidence (statistics {e['context']['status']}) {history or 'unavailable'}.

Forest {e['status']}, score {e['anomaly_score']}, cutoff {e['threshold']}. {scores}.

**{audit['decision']} / {audit['route']}** {', '.join(audit['reasons'])}. {audit['explanation']}

Action | {action[audit['route']]}"""


def machine():
    cpu = platform.processor()
    if os.name == "nt":
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            cpu = winreg.QueryValueEx(key,"ProcessorNameString")[0]
    return dict(os=platform.platform(), cpu=cpu, logical_processors=os.cpu_count(),
                python=platform.python_version(), versions={k:version(k) for k in
                "pillow pandas numpy scipy scikit-learn joblib openpyxl pytest PyYAML threadpoolctl".split()})


INTRO = """# DGuard | Final comparative research evaluation

## Abstract

Procurement lines can pass arithmetic checks and still warrant investigation. Across two synthetic populations,
DGuard intercepted all confirmed structural errors. At order time, fusion detected more suspicious lines
than statistical alerts and reduced review volume under shared safeguards. Yet statistics with those safeguards
released fewer suspicious records in every comparison. The distinction matters when choosing a gate.

## Study design and architecture

The objective was to test integrity, detection, analyst effort and release safety on the same lines.
Each seeded simulation spans 24 months with 50,000 records, 100 suppliers, 200 products, ten categories,
eight departments and five warehouses in generator settings, a 0.04 injection setting, legitimate events,
structural corruption and contextual perturbations. Observed class shares are reported below.
The original seed 42 reserved test had Phase 4 novelty-cohort exposure. Seed 73021 is a separate draw
from the same generator. All seven benchmark hashes and the Phase 6 lock were checked before scoring.
The Phase 6 validation reference (7,501 lines) matched the archived results. Order A/F/Q was 6555/735/211
and TP/FP/TN/FN was 100/635/6523/32. Retrospective was 6713/577/211 and 99/426/6732/33.

Bronze preserves source IDs. Validation checks fields, types, keys, codes, arithmetic, dates and conflicts.
Critical failures quarantine, identical replays are suppressed. Robust medians, modified z scores, IQR limits,
tolerances and relationship frequency use earlier compatible evidence scoped by organization, dataset,
currency and unit. Numeric support requires 20 observations, with compatible fallback credit 0.8.
Only training history feeds the reference index. Original source views preserve chronological membership
and business keys. Split metadata comes from the label files. The adapter discards outcome fields before
scoring. Truth joins by ID after routing. Order projection removes delivery before checks. Retrospective
uses completed records through 2025-12-31. No real ingestion timestamps exist to reconstruct late arrivals.

Isolation Forest uses training medians, 200 trees, seed 42 and subsamples of 256. The original artifacts
were restored. Direct transfer to locked-73021 failed the scope and source prerequisites, so the separate
replicas used only their own eligible training rows and the original absolute mode thresholds. No test
fitting, rescaling or threshold search. Evidence scores are scaled policy signals, not probabilities.
Given quality Q, statistics S, ML M and confidence C, A = 0.30S + 0.70M, R = max(100 - Q, A),
T = (100 - R) * C / 100 where available. Risk at least 55 flags. Missing required evidence, unseen entities,
warnings, confidence below 60 or insufficient trust (floor 25) block release. Context alone cannot quarantine.
The 846 review budget never forces release.

## Reading the results

Rates are fractions. NA and empty CSV cells denote unavailable or undefined values. Structural positives
are injected errors on all rows. Quarantined counterparts can be false positives. Context uses passed rows,
including unscored misses. Either and Both are the union and intersection of raw alerts. Rules gives no
contextual alarm. AP weights precision by recall increments, ROC uses trapezoids on scored rows only.
The ranking section also restricts to common finite scores. Full metric definitions are in the protocol.

Raw decisions retain deterministic checks. Shared decisions add identical non-alarm vetoes from the
frozen policy, including trust derived from fused risk. These controls can therefore use both detectors.
Alarm takes precedence for attribution. Only Hybrid with safeguards was physically executed.
Workload counts physical flags and quarantine. Operational yield credits confirmed errors and anomaly hits
per 100 interventions. The operational false_per_hit column counts all other interventions per credited hit,
including uncertainty. Coverage measures required hybrid inputs across eligible lines. Protection includes
all suspicious holds. See CSV files for all fields and metrics.json for curves and audit excerpts.
"""


DISCUSSION = """## Research questions and targets

1. Structural protection reached 100% recall with complete conservation. Counterpart holds still cost effort.
2. Statistics found suspicious lines after all integrity checks passed. Rules alone provided no such signal.
3. Forest beat statistics on common average precision in all four cases and improved order recall. It lost
retrospective recall. It did not consistently reduce review volume.
4. Fusion cut legitimate holds versus safeguarded statistics but allowed more suspicious releases in all
four cells. Independent retrospective recall fell by about 13.5 percentage points. Order-time improvement
in anomaly recall can coexist with poorer release safety because shared vetoes also catch statistical misses.
5. Uncertainty alone saved zero suspicious order releases and four original and three independent
retrospective releases. The confidence floor mattered retrospectively. Removing trust alone changed no
routes. Unseen vetoes cost order reviews without extra suspicious protection here. Overlapping vetoes
can mask individual effects. Removing integrity is a pass-all bound. Dropping either detector substitutes
the other's operating point with shared safeguards, so this cannot isolate independent causal effects.
6. Seed 73021 reproduced the broad trade-off under refitting. Direct model portability remains untested.
7. Delivery delays usually escaped order-time alarms because elapsed delivery was unknowable.
Completed-order evidence raised delay recall but some other anomaly types lost recall.
8. About three quarters or more of legitimate bulk lines triggered hybrid alarms. New products lacked
coverage and were held. Unfamiliarity warrants verification and carries no presumption of misconduct.
Small relationship cohorts and overlapping events preclude general conclusions.

No hybrid cell achieved precision >=40%, recall >=75%, F1 >=50% or FPR <2%. Every flag queue exceeded
846. Safeguards blocked missing evidence and all confirmed errors stayed out of Silver. Suspicious
acceptances remain. Integrated validation, explainable fusion, compatible history, explicit abstention,
mode separation and auditable routing are engineering contributions. Reduced reviews versus safeguarded
statistics and conditional recall gains are measured findings. Neither universal superiority nor global
algorithmic novelty follows.

## Threats, next research and conclusion

Intervals condition on fitted models and short synthetic time series. Weekly clusters cannot capture
all cross-week supplier dependence. No significance tests, enterprise validation, guaranteed correctness
or fraud diagnoses are implied. The two modes reuse lines and cannot be pooled as independent observations.
The single-run timings include instrumentation and filesystem effects. No scaling law follows.
A new development protocol should study bulk-aware references, onboarding evidence, separate delay
monitoring and explicit review costs, then use fresh independent data. Preserve this frozen evaluation.
The gate provides traceability and selective acceptance, with substantial review cost and residual risk.
"""

def render(root):
    plan, frozen, lock = verify(root)
    data = json.loads((root/"metrics.json").read_text())
    cold = json.loads((root/"fixture/checks.json").read_text())
    medium = json.loads((root/"fixture/medium.json").read_text())
    hardware = machine()
    sections = [INTRO, f"Registration SHA-256 {PIN}. [Protocol](protocol.json) | [Manifest](manifest.json)",
                f"Reproduce from the project root with {COMMAND} using the existing local frozen artifacts.",
                "## Robustness and runtime conventions",
                f"Environment {hardware}.",
                f"""The separate four-line alias fixture took {cold['seconds']:.4f} s including checks.
One unsupported code pair and one negative quantity quarantined. One duplicate was suppressed.
The unseen, unsupported-history line had null risk and went to review. A supplemental timing fixture
of 1,000 distinct cold lines took {medium['seconds']:.4f} s. All were flagged without a compatible model.
Neither timing estimates warm inference. Automated fixtures cover empty and single inputs, optional and
mandatory fields, CSV, Excel, JSON, aliases, invalid configurations, scope, model failures, conflicting
versions, replay, currency and unit separation, temporal projection and interrupted writes.

All stage times are seconds except lines_per_second. file_ingest parses the full CSV. ingestion measures
the view adapter. index_updates measures History.admit within context. Remaining context includes history
queries, feature extraction and serialization. Stage timers overlap. inference_pipeline_with_ingest
includes full CSV loading and physical routing, excluding replica fit and repeat verification.
total_with_checks includes setup, any replication, reconciliation and repeat but excludes analysis and
rendering. Peak working set is cumulative for the routing process.

Bootstrap intervals use {plan['draws']} paired replacement draws of seven-day clusters, seed {plan['bootstrap_seed']}.
Bounds are approximate 2.5th and 97.5th percentiles. Differences are Hybrid minus comparator.
Relative change divides by comparator. Flag, missed and Silver shares in intervals condition on eligible
lines. For flags per input multiply by eligible N / total N since quarantines are fixed.
See operations.csv for unconditional rates and counts."""]
    files = {k:[] for k in ("comparisons","operations","ablations","cohort_metrics","intervals","ranking")}
    for key,r in data.items():
        run = r["run"]
        ledger = root/run["directory"]
        with (ledger/"bronze.jsonl").open(encoding="utf8") as stream:
            bronze = {a["record_id"]:a["raw"] for a in map(json.loads,stream)}
        require(reconcile(ledger,bronze)==run["physical"], "Changed output")
        figures(root,key,r)
        sections.extend([f"## {key}", table([dict(split=k,**v) for k,v in run["splits"].items()],"split n start end"),
            f"""CSV {run['source_bytes']} bytes. Eligible fit count {run['model']['trained']}.
Forest cutoff score {run['model']['threshold']}. Peak {run['process_peak_mib']:.1f} MiB.
Repeated publication reused the original with byte-identical Silver. Each Bronze ID has one audit and
one exclusive disposition. Review queue IDs equal physical flags.""",
            table([run["physical"]]), table([dict(stage=k,value=v) for k,v in run["times"].items()])])
        rows = [dict(method=k,**v) for k,v in dict(Structural=r["structural"],**r["context"]).items()]
        sections.extend(["### Confusion and ranking",table(rows,"method N prevalence TP FP TN FN accuracy precision recall F1"),
                         table(rows,"method specificity balanced FPR FNR MCC scored AP ROC_AUC correct_per_100 false_per_hit")])
        files["comparisons"].extend(dict(cell=key,**v) for v in rows)
        for section,title in [("raw","Raw with integrity only"),("operations","Shared safeguards"),
                              ("ablations","Counterfactual ablations")]:
            rows = [dict(method=k,**v) for k,v in r[section].items()]
            sections.extend(["### "+title,
                table(rows,"method N accepted flagged quarantine replay anomaly uncertainty workload legitimate_held error_silver suspicious_silver"),
                table(rows,"method acceptance legitimate_accept_rate protection suspicious_share workload_rate yield_per_100 false_per_hit coverage")])
            files["ablations" if section=="ablations" else "operations"].extend(
                dict(cell=key,policy=section,flags_per_input=v["physical_flags"]/v["N"],**v) for v in rows)
        sections.extend(["### Diagnostic comparisons",
            """On common scored rows, baseline uses original statistical alerts. Budget takes the same number
in descending score order, breaking ties by source order. Matched includes the entire tie at the statistical
hit target and can overshoot. FP saved uses baseline FP minus diagnostic FP. No operational changes."""])
        rows = []
        for method,v in r["ranking"].items():
            for name in ("baseline","budget","matched"):
                if name=="baseline" and method!="Stats":
                    continue
                row=v[name]
                rows.append(dict(method=method,comparison=name,AP_common=v["common_AP"],ROC_common=v["common_ROC"],
                                 FP_saved=v["baseline"]["FP"]-row["FP"],**row))
        sections.append(table(rows,"method comparison N alerts TP FP FP_saved precision recall AP_common ROC_common"))
        files["ranking"].extend(dict(cell=key,**v) for v in rows)
        sections.append(f"### Approximate paired intervals / {r['ci']['blocks']} blocks")
        rows=[]
        for name,group in r["ci"]["estimates"].items():
            for metric,v in group.items():
                lo,hi=v["bounds"] or [None,None]
                rows.append(dict(method=name,metric=metric,point=v["point"],lower=lo,upper=hi,
                                 relative=v.get("relative"),valid=v["valid"]))
        sections.append(table(rows))
        files["intervals"].extend(dict(cell=key,**v) for v in rows)
        sections.extend(["### Overlapping cohorts",
            f"""{r['overlapping_events']} test rows had multiple event tags. {r['incompatible']} rows had
unsupported or malformed code violations. Sparse means fewer than 20 exact price observations.
Rates are FPR for eligible legitimate groups and recall for eligible suspicious types.
Counts, uncertainty-only holds, acceptance and coverage below refer to Hybrid.
The cohort CSV includes these fields for every comparator. Do not sum groups."""])
        rows=[]
        for group,v in r["cohorts"].items():
            rows.append(dict(group=group,kind=v["kind"],**{m:v[m]["rate"] for m in METHODS},**v["Hybrid"]))
            files["cohort_metrics"].extend(dict(cell=key,group=group,kind=v["kind"],method=m,**v[m]) for m in METHODS)
        sections.extend([table(rows,"kind group n Stats Forest Hybrid uncertainty accept_rate coverage"),
                         table([dict(group=k,**dict(zip(["both","Stats_only","Forest_only","neither"],v)))
                                for k,v in r["overlap"].items()]),"### Figures"])
        for path in sorted((root/"figures"/key).glob("*.png")):
            base=path.relative_to(root).with_suffix("").as_posix()
            sections.append(f"[{path.stem} PNG]({base}.png) | [SVG]({base}.svg)")
        sections.append("### First matching cases in source order")
        for kind,case in r["examples"].items():
            audit=case["audit"]
            raw=bronze[audit["record_id"]].copy()
            if run["mode"]=="order":
                raw.pop("delivery_days",None)
            sections.append(example(kind+" "+str(case["truth"]["types"]),audit,raw))
    sections.append(example("Separate fixture replay",cold["replay"],
                            dict(supplier="A",product="P",quantity=2,unit="EA",price=5,currency="USD")))
    sections.append(DISCUSSION)
    for name,rows in files.items():
        write_csv(root/(name+".csv"),rows)
    (root/"FINAL_RESEARCH_REPORT.md").write_text("\n\n".join(sections)+"\n",encoding="utf8")
    sources = {path.as_posix():digest(path) for pattern in ("src/dguard/*.py","scripts/*.py","tests/*.py","config/*.yaml")
               for path in Path(".").glob(pattern)}
    outputs = {path.relative_to(root).as_posix():digest(path) for path in root.rglob("*") if path.is_file()}
    dump(root/"manifest.json",dict(protocol_sha256=PIN, registration=json.loads((root/"protocol.json").read_text()),
         phase6=frozen, independent=lock, environment=hardware, sources=sources,
         runs={k:v["run"] for k,v in data.items()}, routing_seconds=sum(v["run"]["times"]["total_with_checks"] for v in data.values()),
         commands=[COMMAND,r".\.venv\Scripts\python.exe -m pytest -q"], directory=str(root), outputs=outputs))

