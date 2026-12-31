"""Produce aggregate-only research cards from the original verified run."""
import json
from pathlib import Path

import yaml

from dguard.evaluation import BASE, REGISTERED, PIN, digest, verify
from dguard.research_metrics import METHODS


def summary():
    root = BASE/REGISTERED
    verify(root)
    path = root/"metrics.json"
    fingerprint = digest(path)
    if fingerprint != json.loads((root/"manifest.json").read_text())["outputs"][path.name]:
        raise ValueError("Metrics fingerprint mismatch")
    output = {}
    for key, cell in json.loads(path.read_text()).items():
        methods = []
        for name in METHODS:
            detection = cell["context"][name]
            ops = cell["operations"][name]
            matched = cell["ranking"].get(name, {}).get("matched")
            methods.append(dict(method=name, **{k:detection[k] for k in ("precision","recall","F1","FPR")},
                                workload=ops["workload"], releases=ops["suspicious_silver"],
                                matched_reviews=matched["alerts"] if matched else None,
                                matched_hits=matched["TP"] if matched else None))
        cohorts = [dict(group=name,kind=c["kind"],n=c["Hybrid"]["n"],
                        **{m:c[m]["rate"] for m in ("Stats","Forest","Hybrid")})
                   for name,c in cell["cohorts"].items()]
        output[key] = dict(methods=methods,cohorts=cohorts,
                           structural={k:cell["structural"][k] for k in ("N","TP","FP","TN","FN")})
    return dict(run=REGISTERED,protocol_sha256=PIN,metrics_sha256=fingerprint,cells=output)


if __name__ == "__main__":
    Path("src/dguard/dashboard/research.yaml").write_text(yaml.safe_dump(summary(),sort_keys=False),encoding="utf8")
