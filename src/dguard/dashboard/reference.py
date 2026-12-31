"""Private, immutable reference bundles. Never accept uploaded models."""
from collections import Counter
from datetime import date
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


def threshold(cfg):
    return load("phase6_lock")["models"][cfg["artifact"]]["threshold"]


def screen(parsed, options, mode):
    svc.require_local()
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
    with open(os.devnull,"w") as sink:
        rows = features.extract(batch,cfg,cutoff,cutoff,sink)
    reasons = Counter()
    for r in rows:
        if r.deterministic!="passed":
            reasons[r.deterministic]+=1
        elif r.conflicted:
            reasons["conflicting key"]+=1
        elif not ml_model.eligible(r,cfg):
            reasons["insufficient prior evidence"]+=1
        elif cfg["training"]!="eligible" and r.statistical!="normal":
            reasons["screened out"]+=1
    eligible = len(rows)-sum(reasons.values())
    stats = dict(total=len(rows),eligible=eligible,excluded=dict(reasons),minimum=cfg["forest"]["max_samples"],
                 first=str(min(dates)),last=str(max(dates)),cutoff=str(cutoff),mode=mode,
                 suppliers=len({r.get("supplier_id") for r in records}-{None}),
                 products=len({r.get("product_id") for r in records}-{None}),
                 pairs=len({(r["supplier_id"],r["product_id"]) for r in records if r.get("supplier_id") and r.get("product_id")}))
    return dict(stats=stats,options=options,source=parsed[0],ext=parsed[1],sheet=parsed[-1],
                batch_id=batch.metadata["batch_id"],rows=rows)


def train(draft):
    svc.require_local()
    s = draft["stats"]
    if s["eligible"]<s["minimum"]:
        raise ValueError("Too few eligible records. Add earlier comparable orders.")
    cfg = config(s["mode"])
    start = perf_counter()
    model, info = ml_model.fit(draft["rows"],cfg,date.fromisoformat(s["cutoff"]))
    info.update(scope=list(draft["options"]["scope"]),source_batch=draft["batch_id"],
                threshold=threshold(cfg),reference=s["cutoff"],training_seconds=perf_counter()-start)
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
        meta["files"] = {p.relative_to(folder).as_posix():digest(p) for p in folder.rglob("*") if p.is_file()}
        index = folder/"reference.json"
        index.write_text(json.dumps(meta),encoding="utf8")
        version = digest(index)
        folder.rename(root/version)
    return version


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
        if (info["config"]!=cfg or info["contracts"]!=ml_model.contract() or info["packages"]!=ml_model.versions()
                or info["scope"]!=meta["options"]["scope"] or info["source_batch"]!=meta["batch_id"]
                or info["threshold"]!=threshold(cfg) or info["cutoff"]!=meta["stats"]["cutoff"]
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
        raise ValueError("Reference missing, damaged or incompatible. Check the key or restore the original bundle.") from exc


def compatible(version, target, mode, asof):
    history,folder,info,stats = open_version(version)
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
    def units(batch):
        return {(r.normalized.get("currency"),r.normalized.get("unit_of_measure")) for r in batch.records}
    known = units(history)
    if any(c and u and (c,u) not in known for c,u in units(target)):
        raise ValueError("Currency or unit mismatch. Choose history with matching currency and unit pairs.")
    return history,folder

