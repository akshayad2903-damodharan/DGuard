"""Small synthetic fixture with real point-in-time features and two local fits."""
import csv
from datetime import date, timedelta
import json
import os
import random
from tempfile import TemporaryDirectory
from time import perf_counter

from . import ml_model, features
from .application import private, workspace, assess
from .evaluation import digest, dump, peak
from .ingestion import ingest
from .schema_mapping import CONFIG, load

SEED = 8103
SCOPE = dict(organization="training", dataset="sample")
CUTOFF = date(2025,1,1)
REFERENCE = date(2025,3,1)
MODES = {"order":"model_order.yaml", "retrospective":"model.yaml"}


def generate(folder, count=96):
    rng = random.Random(SEED)
    fields = "po_id line_item_id vendor_code item_code order_date units item_cost total_amount currency uom delivery_days"

    def row(i, day):
        product = i % 4
        supplier = (i//4)%3
        quantity = rng.randint(8,16)
        price = 100+20*product+rng.randint(-4,4)
        return [f"PO{i}", "1", f"S{supplier}", f"P{product}", day.isoformat(),
                quantity, price, quantity*price, "USD", "EA", rng.randint(2,7)]

    def write(name, rows):
        with (folder/name).open("x", newline="", encoding="utf8") as f:
            writer = csv.writer(f)
            writer.writerow(fields.split())
            writer.writerows(rows)

    write("history.csv", (row(i,CUTOFF-timedelta(days=170-i//6)) for i in range(960)))
    rows = [row(i+1000,date(2025,2,1)) for i in range(count)]
    rows[1][7] = -1
    rows[2][6:8] = [900,900*rows[2][5]]
    rows[3][5:8] = [250,rows[3][6],250*rows[3][6]]
    rows[4][2] = "NEW"
    rows[5][3] = "UNSEEN"
    rows.append(rows[0].copy())
    rows.append(rows[6].copy())
    rows[-1][2] = "CONFLICT"
    write("orders.csv", rows)


def check(folder):
    manifest = json.loads(private(folder/"demo.json").read_text())
    files = ["orders.csv","history.csv"]
    for name in MODES.values():
        cfg = ml_model.configuration(CONFIG/name)
        files.extend("models/"+cfg["artifact"]+"/"+file for file in ("manifest.json","forest.joblib"))
    if manifest["seed"] != SEED or any(digest(private(folder/file)) != manifest["hashes"][file] for file in files):
        raise ValueError("Demo changed. Use a fresh private output directory")
    return manifest


def initialize(home, count=96):
    start = perf_counter()
    home = private(home)
    home.mkdir(parents=True,exist_ok=True)
    target = private(home/"demo")
    if target.exists():
        info = check(target)
        if info["count"] != count:
            raise ValueError("Use a new home for a different size")
        return dict(reused=True,output=str(target))
    with TemporaryDirectory(dir=home) as tmp:
        folder = private(tmp)/"sample"
        folder.mkdir()
        generate(folder,count)
        history = ingest(folder/"history.csv",**SCOPE).batch
        training = {}
        with workspace(folder/"unused",folder/"models"):
            for mode,name in MODES.items():
                cfg = ml_model.configuration(CONFIG/name)
                with open(os.devnull,"w") as sink:
                    rows = features.extract(history,cfg,CUTOFF,REFERENCE,sink)
                model,info = ml_model.fit(rows,cfg,CUTOFF)
                info.update(scope=list(SCOPE.values()),source_batch=history.metadata["batch_id"],
                            reference=str(REFERENCE),threshold=load("phase6_lock")["models"][cfg["artifact"]]["threshold"])
                ml_model.save(model,info)
                training[mode] = {k:info[k] for k in ("trained","training_fingerprint","fit_seconds","threshold")}
        hashes = {p.relative_to(folder).as_posix():digest(p) for p in folder.rglob("*") if p.is_file()}
        dump(folder/"demo.json",dict(seed=SEED,count=count,hashes=hashes,training=training,**SCOPE))
        folder.rename(target)
    return dict(reused=False,output=str(target),training=training,seconds=perf_counter()-start,peak_mib=peak())


def run(home, mode="order", count=96):
    setup = initialize(home,count)
    folder = private(home)/"demo"
    return dict(initialization=setup,assessment=assess(folder/"orders.csv",**SCOPE,
                output=folder/"audit"/mode, history=folder/"history.csv",models=folder/"models",
                mode=mode,reference=REFERENCE))
