"""Policy indices, never probabilities."""
import math
from .rules import read_policy, FIELDS
from .schema_mapping import CONFIG

METHODS = ("weighted", "maximum", "agreement", "rank", "ml", "statistics", "either", "both")


def policy(path=CONFIG/"decision.yaml"):
    p = read_policy(path)
    def require(ok):
        if not ok:
            raise ValueError("Invalid decision policy. Check keys, limits and mandatory overrides")
    def bounded(x, lo=0, hi=100):
        return type(x) in (int,float) and math.isfinite(x) and lo <= x <= hi
    try:
        require(isinstance(p,dict) and set(p)==set(("version score_version default_mode required mandatory severity weights "
            "stat_scale ml_width fallback_credit minimum_confidence minimum_trust trust_method risk_method "
            "ml_weight agreement_bonus priority review_budget recall_floor warnings missing model_unavailable "
            "replay flag_unseen output modes").split()))
        require(all(isinstance(p[k],str) and p[k].strip() for k in ("version","score_version")))
        require(p["default_mode"]=="order" and set(p["modes"])=={"order","retrospective"})
        for mode in p["modes"].values():
            require(set(mode)=={"fusion","review"} and mode["fusion"] in METHODS
                    and bounded(mode["review"],1,99))
        require(isinstance(p["required"],list) and set(p["required"])=={"unit_price","quantity","statistics","model"} and len(p["required"])==4)
        require(isinstance(p["mandatory"],list) and len(set(p["mandatory"]))==len(p["mandatory"]))
        require({"REQUIRED","TYPE","KEY","CONFLICT"} <= set(p["mandatory"]) <= set(FIELDS)-{"REPLAY"})
        require(set(p["weights"])==set(FIELDS)-{"REPLAY"} and
                all(bounded(x,.01) for x in p["weights"].values()))
        s = p["severity"]
        require(set(s)=={"critical","warning","informational"} and bounded(s["critical"],1,1)
                and bounded(s["warning"],.01,1) and bounded(s["informational"],0,0))
        for k in ("ml_width","fallback_credit","ml_weight","recall_floor"):
            require(bounded(p[k],.001,1))
        for k in ("stat_scale","minimum_confidence","minimum_trust","agreement_bonus"):
            require(bounded(p[k],1))
        require(p["trust_method"] in ("product","minimum") and p["risk_method"] in ("maximum","provisional"))
        q = p["priority"]
        require(set(q)=={"medium","high"} and all(bounded(v) for v in q.values()) and q["medium"]<q["high"])
        require(type(p["review_budget"]) is int and p["review_budget"]>0 and type(p["flag_unseen"]) is bool)
        require(p["output"]=="decisions" and p["replay"]=="suppress" and
                all(p[k]=="flag" for k in ("warnings","missing","model_unavailable")))
    except (KeyError,TypeError,AttributeError,OverflowError) as e:
        raise ValueError("Malformed decision policy") from e
    return p


def quality(o,p):
    values = o.record.normalized
    failures = {v["rule_id"]:v["severity"] for v in o.violations}
    applicable, skipped, optional = [], [], []
    penalty = total = 0
    for code,w in p["weights"].items():
        fields = FIELDS[code]
        if not o.policy[code]["enabled"] or (code=="DELIVERY" and values.get("delivery_days") is None):
            optional.append(code)
            continue
        if code not in failures and (code in o.skipped or
                code=="CONFLICT" and "KEY" in failures or
                code in ("PRICE","DATE","QUANTITY") and values.get(fields[0]) is None or
                code in ("CODE_FORMAT","SUPPORTED") and any(values.get(k) is None for k in fields) or
                code=="SUPPORTED" and "CODE_FORMAT" in failures or
                code=="ADJUSTMENT" and values.get("total_amount") is None):
            skipped.append(code)
            continue
        if code=="KEY" and code in failures and ("TYPE" in failures or "REQUIRED" in failures):
            skipped.append(code)
            continue
        applicable.append(code)
        total += w
        if code in failures:
            penalty += w*p["severity"][failures[code]]
    return (100*(1-penalty/total) if total else None), dict(
        passed=[k for k in applicable if k not in failures],unavailable=skipped,
        not_applicable=optional,failed=failures)


def clamp(x):
    return min(100.,max(0.,x))


def strength(name,f,stats):
    if f["status"] not in ("normal","anomalous"):
        return None
    if name=="relationship":
        if f.get("novelty")!="rare":
            return 0.
        return 2-float(f["frequency"])/float(stats["relationship"]["rare_below"])
    delta = float(f["observed"])-float(f["median"])
    if not float(f["mad"]) or not float(f["iqr"]):
        tol = float(f["tolerance"])
        return abs(delta)/tol if tol else float(delta!=0)*2
    fence = float(f["upper"] if delta>=0 else f["lower"])
    width = abs(fence-float(f["median"]))
    return min(abs(float(f["z"]))/float(stats["features"][name]["z"]),
               abs(delta)/width if width else 2.)


def components(o,ml,p,stats):
    context = ml["context"]
    fs = context["features"]
    q,checks = quality(o,p)
    limits = []
    strengths, credits = [], []
    for name,f in fs.items():
        x = strength(name,f,stats)
        if x is None:
            limits.append(name+" "+f["status"])
            continue
        strengths.append(x)
        credit = 1 if f["level"]=="exact" else p["fallback_credit"]
        if credit<1:
            limits.append(name+" fallback")
        n = f["count"]
        credits.append(credit*min(1,n/stats["minimum"]))
    s = clamp(max(strengths)*p["stat_scale"]) if strengths and context["status"] in ("normal","anomalous") else None
    raw,t = ml["anomaly_score"],ml["threshold"]
    m = None
    if ml["status"] in ("normal","anomalous") and raw is not None and math.isfinite(raw) and t is not None:
        m = clamp(50+50*(raw-t)/p["ml_width"])
    else:
        limits.append("model "+ml["status"])
    confidence = 100*(sum(credits)+int(m is not None))/(len(fs)+1) if o.eligible else None
    rel = fs.get("relationship",{})
    missing = [k for k in p["required"] if k not in ("statistics","model") and
               fs.get(k,{}).get("status") not in ("normal","anomalous")]
    if s is None:
        missing.append("statistics")
    if m is None:
        missing.append("model")
    return dict(quality=q,statistics=s,ml=m,confidence=confidence,checks=checks,
                limits=limits,missing=missing,unseen=bool(rel.get("unseen_supplier") or rel.get("unseen_product")),
                stat_hit=context["status"]=="anomalous",ml_hit=ml["status"]=="anomalous")


def fusion(x,p,method):
    s,m = x["statistics"],x["ml"]
    a,b = x["stat_hit"],x["ml_hit"]
    if method=="rules":
        return 0
    if method=="statistics":
        return s
    if method=="ml":
        return m
    if method in ("either","both"):
        return 100*int((a or b) if method=="either" else (a and b))
    if None in (s,m):
        return None
    if method=="maximum":
        return max(s,m)
    if method=="rank":
        return sum(12.5 for v in (s,m) for cut in (25,50,65,80) if v>=cut)
    average = (1-p["ml_weight"])*s+p["ml_weight"]*m
    return clamp(average+(p["agreement_bonus"] if method=="agreement" and a and b else 0))


def indices(x,p,mode):
    a = fusion(x,p,p["modes"][mode]["fusion"]) if not x["missing"] else None
    q,c = x["quality"],x["confidence"]
    risk = trust = None
    if a is not None and q is not None:
        risk = (max(100-q,a) if p["risk_method"]=="maximum" else
                .4*(100-q)+.3*x["statistics"]+.3*x["ml"])
        if c is not None:
            trust = (100-risk)*c/100 if p["trust_method"]=="product" else min(100-risk,c)
    return dict(quality=q,statistics=x["statistics"],ml=x["ml"],anomaly=a,
                risk=risk,confidence=c,trust=trust)
