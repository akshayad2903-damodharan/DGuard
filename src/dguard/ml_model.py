"""Local, version-checked Isolation Forest bundles."""
from hashlib import sha256
import json
import math
from pathlib import Path
import platform
import re
from time import perf_counter

import joblib
import numpy as np
import scipy
import sklearn
from sklearn.ensemble import IsolationForest
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline

from .features import names
from .rules import read_policy
from .schema_mapping import CONFIG


def configuration(path=CONFIG/"model.yaml"):
    c = read_policy(path)
    try:
        f = c["forest"]
        numeric = lambda x: type(x) in (float,int) and math.isfinite(x)
        ok = (set(c) == set("version schema_version mode features training minimum_numeric transform "
                            "missing threshold target_recall band artifact forest".split())
              and set(f) == set("random_state n_estimators max_samples max_features contamination bootstrap".split())
              and all(isinstance(c[k],str) and c[k].strip() for k in ("version","schema_version"))
              and c["mode"] in ("order","retrospective") and c["training"] in ("eligible","screened")
              and c["features"] in ("core","band","extended")
              and c["transform"] == "signed_log1p" and c["missing"] == "training_median"
              and re.fullmatch("[a-zA-Z0-9_-]+", c["artifact"])
              and type(c["minimum_numeric"]) is int
              and 1 <= c["minimum_numeric"] <= (3 if c["mode"] == "retrospective" else 2)
              and numeric(c["band"]) and c["band"] > 0
              and all(numeric(c[k]) and 0 < c[k] <= 1 for k in ("threshold","target_recall"))
              and type(f["bootstrap"]) is bool and type(f["random_state"]) is int
              and 0 <= f["random_state"] < 2**32
              and type(f["max_samples"]) is int and f["max_samples"] >= 2
              and type(f["n_estimators"]) is int and f["n_estimators"] > 0
              and type(f["max_features"]) is float and 0 < f["max_features"] <= 1
              and (f["contamination"] == "auto" or numeric(f["contamination"]) and 0 < f["contamination"] <= .5))
    except (KeyError, TypeError, OverflowError, ValueError):
        ok = False
    if not ok:
        raise ValueError("Invalid model.yaml. Check keys, mode, evidence and forest settings")
    return c


def versions():
    return dict(python=platform.python_version(), sklearn=sklearn.__version__, scipy=scipy.__version__,
                numpy=np.__version__, joblib=joblib.__version__)


def contract():
    return {name: sha256((CONFIG/(name+".yaml")).read_bytes()).hexdigest()
            for name in ("statistics","schema","rules")}


def matrix(rows, columns):
    x = np.asarray([[r.values[name] for name in columns] for r in rows], dtype=float)
    x[~np.isfinite(x)] = np.nan
    return x


def eligible(r, c):
    return r.deterministic == "passed" and r.support >= c["minimum_numeric"]


def fit(rows, c, cutoff):
    train = [r for r in rows if r.day and r.day <= cutoff and r.available <= cutoff.toordinal()
             and not r.conflicted and eligible(r,c)
             and (c["training"] == "eligible" or r.statistical == "normal")]
    if len(train) < c["forest"]["max_samples"]:
        raise ValueError("Too few eligible training rows. Supply longer history or reduce max_samples")
    t = perf_counter()
    x = matrix(train, names(c))
    keep = [i for i in range(x.shape[1]) if len(np.unique(x[np.isfinite(x[:,i]),i])) > 1]
    if not keep:
        raise ValueError("No varying training evidence")
    columns = [names(c)[i] for i in keep]
    imputer = SimpleImputer(strategy="median")
    clean = imputer.fit_transform(x[:,keep])
    mid = perf_counter()
    model = IsolationForest(**c["forest"], n_jobs=1).fit(clean)
    end = perf_counter()
    fingerprint = sha256(clean.tobytes())
    for r in train:
        fingerprint.update(r.key.encode())
    info = dict(format=1, config=c, columns=columns, packages=versions(), contracts=contract(),
                threshold=c["threshold"], training_fingerprint=fingerprint.hexdigest(),
                cutoff=str(cutoff), trained=len(train), preprocessing_seconds=mid-t,
                fit_seconds=end-mid, reference_version="phase4-screened-1.0")
    return Pipeline([("median",imputer),("forest",model)]), info


def scores(rows, pipeline, info):
    output = np.full(len(rows), np.nan)
    positions = [i for i,r in enumerate(rows) if eligible(r,info["config"])]
    if positions and pipeline is not None:
        data = matrix([rows[i] for i in positions], info["columns"])
        output[positions] = -pipeline.score_samples(data)
    return output


def location(c):
    return CONFIG.parent/"models"/c["artifact"]


def save(pipeline, info):
    root = location(info["config"])
    root.mkdir(exist_ok=True, parents=True)
    path = root/"forest.joblib"
    joblib.dump(pipeline, path, compress=3)
    info["sha256"] = sha256(path.read_bytes()).hexdigest()
    info["bytes"] = path.stat().st_size
    (root/"manifest.json").write_text(json.dumps(info, indent=2), encoding="utf8")


def restore(c):
    # Only application-owned local bundles. Never point this at uploaded models.
    root = location(c)
    path = root/"forest.joblib"
    info = json.loads((root/"manifest.json").read_text(encoding="utf8"))
    if (info["format"] != 1 or info["packages"] != versions() or info["contracts"] != contract()
            or info["reference_version"] != "phase4-screened-1.0"
            or info["config"] != c or not 0 < info["threshold"] <= 1
            or not info["columns"] or [x for x in names(c) if x in info["columns"]] != info["columns"]
            or info["sha256"] != sha256(path.read_bytes()).hexdigest()):
        raise ValueError("Incompatible local model. Check versions, configuration and integrity")
    model = joblib.load(path)
    if model.n_features_in_ != len(info["columns"]):
        raise ValueError("Incompatible feature count")
    return model, info


def outcome(row, score, info, evidence, unavailable=False):
    c = info["config"]
    columns = info["columns"]
    missing = [k for k in columns if not math.isfinite(row.values[k])]
    if row.deterministic != "passed":
        status, reason = "not_evaluated", "Excluded by deterministic or warning policy."
    elif unavailable:
        status, reason = "model_unavailable", "Check the trusted local model and reference history."
    elif not math.isfinite(score):
        status, reason = "insufficient_evidence", "Insufficient supported numerical features."
    else:
        status = "anomalous" if score >= info["threshold"] else "normal"
        details = [f["explanation"] for k,f in evidence["features"].items()
                   if k != "relationship" and f.get("median") is not None]
        reason = (f"Score {score:.6f} {'meets' if status == 'anomalous' else 'below'} "
                  f"threshold {info['threshold']:.6f}. Context only, not causal attribution. "
                  + " ".join(details))
    value = float(score) if math.isfinite(score) else None
    limits = [name+"="+f["quality"] for name,f in evidence["features"].items()
              if f["quality"] != "direct"]
    return dict(limitations=limits, record_id=row.key, version=c["version"], schema_version=c["schema_version"],
                mode=c["mode"], status=status, raw_score=None if value is None else -value,
                anomaly_score=value, threshold=info["threshold"], available=len(columns)-len(missing),
                missing_count=len(missing), missing=missing, numeric_support=row.support,
                context=evidence, explanation=reason)
