"""Private, immutable reference bundles. Never accept uploaded models."""
from collections import Counter
from datetime import date, timedelta
from dataclasses import replace
import math
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from time import perf_counter

from .. import application, demo, features, ml_model
from ..schema_mapping import CONFIG, load
from . import services as svc
from .resolution import prepare


def config(mode):
    return ml_model.configuration(CONFIG/demo.MODES[mode])


def policy():
    try:
        rate = float(os.environ.get("DGUARD_ALERT_RATE","0.05"))
    except ValueError:
        rate = 0
    if not 0.0002 <= rate < 1:
        raise ValueError("DGUARD_ALERT_RATE must be at least 0.0002 and below one.")
    return dict(version="historical-tail-v1",target=rate,minimum=max(100,math.ceil(1/rate)),
                method="inclusive top scores, exclude ties exceeding budget",date_fraction=0.2)


def calibrate(scores, settings):
    values = sorted(float(x) for x in scores)
    n = len(values)
    if n < settings["minimum"] or not all(0 < x <= 1 for x in values) or values[0]==values[-1]:
        raise ValueError("Limited calibration evidence. Supply more varied comparable history.")
    # The scorer uses >=. Place the boundary above the largest excluded score.
    budget = math.floor(n*settings["target"])
    if budget < 1:
        raise ValueError("Limited calibration evidence for this alert budget.")
    boundary = math.nextafter(values[-budget-1], math.inf)
    alerts = sum(x>=boundary for x in values)
    if not alerts:
        raise ValueError("Limited calibration evidence. Highest scores are tied beyond the alert budget.")
    return dict(policy=settings,threshold=boundary,count=n,alerts=alerts,rate=alerts/n,
                distribution={str(q):values[round((n-1)*q/100)] for q in (0,25,50,75,90,95,99,100)})


def screen(parsed, options, mode):
    svc.require_upload()
    if svc.interactive():
        with svc.guard.operation(svc._init):
            return _screen(parsed,options,mode)
    return _screen(parsed,options,mode)


def _screen(parsed,options,mode):
    batch = prepare(parsed, **options)
    if list(options["scope"]) == list(demo.SCOPE.values()):
        raise ValueError("The demo scope is reserved. Use your own organization and dataset.")
    cfg = config(mode)
    records = [r.normalized for r in batch.records]
    dates = [r["order_date"] for r in records if r.get("order_date")]
    if not dates or max(dates)>date.today():
        raise ValueError("Supply dated history with no future orders.")
    cutoff = max(dates)
    if mode == "retrospective":
        if any(not r.get("order_date") or r.get("delivery_days") is None for r in records):
            raise ValueError("Completed history needs dates and delivery days. Correct the file or use order mode.")
        days = max(r["order_date"].toordinal()+max(0,r["delivery_days"]) for r in records)
        if days>date.today().toordinal():
            raise ValueError("Future delivery in history. Use completed records.")
        cutoff = date.fromordinal(days)
    settings = policy()
    days = sorted(set(dates))
    split = days[len(days)*4//5]
    end = split-timedelta(days=1)
    # A later conflict must never revoke a training example retroactively.
    early = replace(batch,records=[r for r in batch.records if r.normalized.get("order_date")
                                   and r.normalized["order_date"]<split])
    with open(os.devnull,"w") as sink:
        past = features.extract(early,cfg,end,cutoff,sink) if early.records else []
        full = features.extract(batch,cfg,cutoff,cutoff,sink)
    rows = past+[r for r in full if not r.day or r.day>=split]
    reasons = Counter()
    training, calibration = [], []
    for r in rows:
        if r.deterministic!="passed":
            reasons[r.deterministic]+=1
        elif r.conflicted:
            reasons["conflicting key"]+=1
        elif not r.day or not ml_model.eligible(r,cfg):
            reasons["insufficient prior evidence"]+=1
        elif r.day>=split:
            calibration.append(r)
        elif r.available>end.toordinal():
            reasons["delivery after training cutoff"]+=1
        elif cfg["training"]!="eligible" and r.statistical!="normal":
            reasons["screened out"]+=1
        else:
            training.append(r)
    eligible = len(training)+len(calibration)
    stats = dict(total=len(rows),eligible=eligible,excluded=dict(reasons),minimum=cfg["forest"]["max_samples"],
                 first=str(min(dates)),last=str(max(dates)),cutoff=str(cutoff),mode=mode,
                 suppliers=len({r.get("supplier_id") for r in records}-{None}),
                 products=len({r.get("product_id") for r in records}-{None}),
                 pairs=len({(r["supplier_id"],r["product_id"]) for r in records if r.get("supplier_id") and r.get("product_id")}))
    stats.update(training=len(training),calibration=len(calibration),policy=settings,
                 training_end=str(end),calibration_start=str(split))
    return dict(batch=batch,stats=stats,options=options,source=parsed[0],ext=parsed[1],sheet=parsed[-1],
                batch_id=batch.metadata["batch_id"],rows=training,calibration=calibration)


def train(draft):
    svc.require_upload()
    if svc.interactive():
        with svc.guard.operation(svc._init, training=True):
            return _train(draft)
    return _train(draft)


def _train(draft):
    s = draft["stats"]
    if s["training"]<s["minimum"]:
        raise ValueError("Too few eligible records. Add earlier comparable orders.")
    if s["calibration"]<s["policy"]["minimum"]:
        raise ValueError("Limited calibration evidence. Add more recent eligible historical orders.")
    cfg = config(s["mode"])
    start = perf_counter()
    model, info = ml_model.fit(draft["rows"],cfg,date.fromisoformat(s["training_end"]))
    cal = calibrate(ml_model.scores(draft["calibration"],model,info),s["policy"])
    cal.update(start=s["calibration_start"],end=s["last"],training_end=s["training_end"])
    info.update(scope=list(draft["options"]["scope"]),source_batch=draft["batch_id"],
                threshold=cal["threshold"],calibration=cal,cutoff=s["cutoff"],reference=s["cutoff"],training_seconds=perf_counter()-start)
    return model,info


def store():
    svc.require_local()
    base = Path(os.environ.get("LOCALAPPDATA",Path.home()))
    return application.private(base/"DGuard"/"references")


def digest(path):
    return sha256(application.private(path).read_bytes()).hexdigest()


def save(draft, trained):
    root = store()
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    model,info = trained
    if info["source_batch"]!=draft["batch_id"] or info["config"]["mode"]!=draft["stats"]["mode"]:
        raise ValueError("Training source changed. Validate again.")
    with TemporaryDirectory(dir=root) as tmp:
        folder = Path(tmp)/"bundle"
        with application.workspace(folder,folder):
            ml_model.save(model,info)
        (folder/"source").write_bytes(draft["source"])
        meta = {k:draft[k] for k in ("options","stats","ext","sheet","batch_id")}
        meta["calibration"] = info["calibration"]
        meta["files"] = {p.relative_to(folder).as_posix():digest(p) for p in folder.rglob("*") if p.is_file()}
        index = folder/"reference.json"
        index.write_text(json.dumps(meta),encoding="utf8")
        version = digest(index)
        folder.rename(root/version)
    return version


def calibrated(info):
    """Check persisted policy without substituting the current environment setting."""
    cal = info.get("calibration")
    if not cal:
        return False
    policy_info = cal["policy"]
    count = cal["count"]
    return (policy_info["version"]=="historical-tail-v1"
            and 0.0002<=policy_info["target"]<1
            and count>=max(100,policy_info["minimum"])
            and 0<cal["alerts"]<=math.floor(count*policy_info["target"])
            and cal["rate"]==cal["alerts"]/count
            and cal["training_end"]<cal["start"]<=cal["end"]<=info["cutoff"]
            and 0<cal["threshold"]<=1 and info["threshold"]==cal["threshold"])


def open_version(version, *, metadata_only=False):
    root = store()
    if not re.fullmatch("[a-f0-9]{64}",version):
        raise ValueError("Enter the saved 64-character reference key.")
    folder = application.private(root/version)
    try:
        index = folder/"reference.json"
        if digest(index)!=version:
            raise ValueError
        meta = json.loads(index.read_bytes())
        cfg = config(meta["stats"]["mode"])
        artifact = cfg["artifact"]
        for name in ("source",artifact+"/manifest.json",artifact+"/forest.joblib"):
            if digest(folder/name)!=meta["files"][name]:
                raise ValueError
        info = json.loads((folder/artifact/"manifest.json").read_bytes())
        cal = info.get("calibration")
        if not cal:
            raise ValueError("Legacy reference lacks historical calibration. Explicitly train a new version.")
        if (not calibrated(info) or cal!=meta["calibration"] or cal["policy"]!=meta["stats"]["policy"]
                or cal["count"]!=meta["stats"]["calibration"] or info["trained"]!=meta["stats"]["training"]
                or info["config"]!=cfg or info["contracts"]!=ml_model.contract() or info["packages"]!=ml_model.versions()
                or info["scope"]!=meta["options"]["scope"] or info["source_batch"]!=meta["batch_id"]
                or info["cutoff"]!=meta["stats"]["cutoff"]
                or not info["columns"] or info["columns"]!=[k for k in features.names(cfg) if k in info["columns"]]):
            raise ValueError
        if metadata_only:
            return None,folder,info,meta["stats"]
        parsed = svc.upload((folder/"source").read_bytes(),meta["ext"],meta["sheet"])
        batch = prepare(parsed,**meta["options"])
        if batch.metadata["batch_id"]!=info["source_batch"]:
            raise ValueError
        return batch,folder,info,meta["stats"]
    except (OSError,KeyError,TypeError,ValueError) as exc:
        if str(exc).startswith("Legacy reference"):
            raise
        raise ValueError("Reference missing, damaged or incompatible. Check the key or restore the original bundle.") from exc


def compatible(version, target, mode, asof):
    return _check(open_version(version),target,mode,asof)


def activate(work,draft,trained):
    if not svc.interactive():
        version = save(draft,trained)
        open_version(version)
        work.active_reference = version
        return
    model,info = trained
    if (info["source_batch"] != draft["batch_id"] or not calibrated(info)
            or info["config"]["mode"] != draft["stats"]["mode"]):
        raise ValueError("Validate and train the same historical source.")
    work.session_reference = draft["batch"],model,info,draft["stats"]
    work.active_reference = "session-"+info["training_fingerprint"][:10]


def selected(work):
    if not svc.interactive():
        return open_version(work.active_reference,metadata_only=True)
    if not work.session_reference or not work.active_reference:
        raise ValueError("Activate a reference in this session first.")
    return work.session_reference


def for_assessment(work,mode,asof):
    if svc.interactive():
        return _check(selected(work),work.batch,mode,asof)
    return compatible(work.active_reference,work.batch,mode,asof)


def _check(bundle,target,mode,asof):
    history,folder,info,stats = bundle
    for field in ("organization","dataset","schema_version","business_key"):
        if history.metadata[field]!=target.metadata[field]:
            raise ValueError("Reference mismatch for "+field+". Choose the correct source.")
    if mode!=stats["mode"]:
        raise ValueError("Select "+stats["mode"]+" mode for this reference.")
    cutoff = date.fromisoformat(stats["cutoff"])
    if mode=="retrospective" and any(r.normalized.get("order_date") and r.normalized["order_date"].toordinal() + max(0,r.normalized.get("delivery_days") or 0)>asof.toordinal() for r in target.records):
        raise ValueError("Choose a reference date after all deliveries or use order mode.")
    if cutoff>asof or any(r.normalized.get("order_date") and r.normalized["order_date"]<=cutoff for r in target.records):
        raise ValueError("Overlapping dates. All assessment orders must follow "+str(cutoff)+".")
    def identities(batch):
        fields = batch.metadata["business_key"]
        for record in batch.records:
            key = tuple(record.normalized.get(k) for k in fields)
            if all(key):
                yield key
    if not set(identities(history)).isdisjoint(identities(target)):
        raise ValueError("Overlapping order and line identifiers. Separate historical and assessment records.")
    def units(batch):
        return {(r.normalized.get("currency"),r.normalized.get("unit_of_measure")) for r in batch.records}
    known = units(history)
    if any(c and u and (c,u) not in known for c,u in units(target)):
        raise ValueError("Currency or unit mismatch. Choose history with matching currency and unit pairs.")
    return history,folder

