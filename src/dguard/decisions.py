"""Explicit decision precedence. All scores are policy indices."""
from .scoring import indices


def decide(o,x,p,mode):
    scores = indices(x,p,mode)
    reasons = []
    anomaly = False
    if o.critical or o.status in ("failed","conflict") or set(o.rule_ids).intersection(p["mandatory"]):
        decision = "Quarantine"
        reasons = list(dict.fromkeys(o.rule_ids)) or ["CRITICAL"]
        scores.update(risk=100,trust=None)
    elif o.status=="replay":
        decision,reasons = "Flag",["REPLAY"]
    else:
        if o.status!="passed":
            reasons.append("WARNING")
        if x["missing"] or scores["risk"] is None:
            reasons.append("MISSING_EVIDENCE")
        if x["unseen"] and p["flag_unseen"]:
            reasons.append("UNSEEN_ENTITY")
        if scores["confidence"] is None or scores["confidence"] < p["minimum_confidence"]:
            reasons.append("LOW_CONFIDENCE")
        if scores["risk"] is not None and scores["risk"]>=p["modes"][mode]["review"]:
            reasons.append("RISK_THRESHOLD")
            anomaly = True
        if scores["trust"] is None or scores["trust"]<p["minimum_trust"]:
            reasons.append("LOW_OR_UNKNOWN_TRUST")
        decision = "Flag" if reasons else "Accept"
        if not reasons:
            reasons.append("POLICY_PASS")
    route = {"Accept":"silver","Quarantine":"quarantine","Flag":"flagged"}[decision]
    if o.status=="replay":
        route = "replay"
    priority = None
    if route in ("flagged","quarantine"):
        risk = scores["risk"]
        priority = ("high" if decision=="Quarantine" or risk is not None and risk>=p["priority"]["high"]
                    else "medium" if risk is None or risk>=p["priority"]["medium"] or
                    "WARNING" in reasons or x["stat_hit"]!=x["ml_hit"] else "low")
    signals = []
    if x["stat_hit"]:
        signals.append("STATISTICAL_ALERT")
    if x["ml_hit"]:
        signals.append("MODEL_ALERT")
    if x["stat_hit"]!=x["ml_hit"] and not x["missing"]:
        signals.append("DETECTOR_DISAGREEMENT")
    return dict(signals=signals,decision=decision,route=route,priority=priority,reasons=reasons,scores=scores,
                review=("anomaly" if anomaly else "uncertainty") if route=="flagged" else None)


def explain(d,o,x,ml):
    if d["route"]=="replay":
        return "Replay suppressed. See the linked original record. No second Silver write."
    failures = [v["explanation"]+" ("+", ".join(v["fields"])+")" for v in o.violations]
    text = [d["decision"]+" - "+", ".join(code.lower().replace("_"," ") for code in d["reasons"])+"."]
    row=o.record.normalized
    text.append("Observed quantity {}, price {}, gross {} {}.".format(
        row.get("quantity"),row.get("unit_price"),row.get("total_amount"),row.get("currency")))
    text.append(". ".join(failures)+"." if failures else "Mandatory checks passed.")
    if d["decision"]=="Quarantine":
        text.append("Resolve conflicting versions or correct the source and revalidate.")
    else:
        for name,f in ml["context"]["features"].items():
            if name in ("unit_price","quantity") or f["status"]!="normal":
                text.append(f["explanation"])
        if x["ml"] is None:
            text.append("Model evidence unavailable. Verify the model, scope and history.")
        else:
            text.append(f"Forest score {ml['anomaly_score']:.4f} against {ml['threshold']:.4f}. "
                        "Comparisons do not identify a model cause.")
        if x["limits"]:
            text.append("Limitations include "+", ".join(x["limits"])+".")
        if d["decision"]=="Accept":
            text.append("Evidence, risk and trust meet Silver requirements. Errors remain possible.")
        else:
            text.append("Verify order terms, quantity, supplier and supporting history before release.")
    text.append("Risk indicates review concern. Confidence measures evidence and trust measures acceptance suitability.")
    return " ".join(text)


def audit(o,ml,x,d,p,timestamp,manifest):
    status = {k:("unavailable" if v is None else "partial" if
                 (k=="quality" and x["checks"]["unavailable"] or
                  k!="quality" and x["limits"]) else "complete") for k,v in d["scores"].items()}
    return dict(**d,**o.details,record_id=o.record_id,assessed_at=timestamp,mode=ml["mode"],
                policy_version=p["version"],score_version=p["score_version"],rule_version=o.version,
                model_version=ml["version"],feature_version=ml["schema_version"],
                training_policy=manifest["config"]["training"],score_status=status,
                checks=x["checks"],missing=x["missing"],limitations=x["limits"],
                validation=o.export(),evidence=ml,explanation=explain(d,o,x,ml))
