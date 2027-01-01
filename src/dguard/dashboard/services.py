"""Server-owned workspace and structured adapters. No shared user-data caches."""
from contextlib import closing, ExitStack
import csv
from datetime import date
from hashlib import sha256
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from zipfile import ZipFile

from openpyxl import load_workbook
import pandas as pd
import yaml

from .. import application, demo, ingestion, ml_model, routing
from . import public_limits as guard
from .resolution import prepare
from ..schema_mapping import CONFIG, load

ROUTES = {"silver":"Accept","flagged":"Flag","quarantine":"Quarantine","replay":"Replay"}
SCORES = ["quality","anomaly","risk","confidence","trust"]
RESEARCH = Path(__file__).with_name("research.yaml")
LIMIT = 5000
_init = Lock()


class Workspace:
    def __init__(self):
        self.temp = TemporaryDirectory(prefix="dg-")
        self.root = Path(self.temp.name).resolve()
        self.lock = Lock()
        self.active_reference = self.session_reference = None
        self.company_input = False
        self.company_ready = False
        self.demo_size = 96
        self.batch = self.profile = self.result = self.table = self.folder = None
        self.local = False
        self.mode = None
        self.history = {}
        self.selected = None

    def reset(self):
        with self.lock:
            self.temp.cleanup()
            self.active_reference = self.session_reference = None
            self.batch = self.result = self.table = self.profile = self.folder = None
            self.history = {}

    def demo_home(self):
        return self.root/str(self.demo_size)

    def synthetic(self, count, mode):
        if count not in (96,998) or mode not in demo.MODES:
            raise ValueError
        with self.lock, _init:
            self.demo_size = count
            info = demo.run(self.demo_home(),mode,count)
            home = self.demo_home()/"demo"
            batch = ingestion.ingest(home/"orders.csv",**demo.SCOPE).batch
            self.publish(batch,info["assessment"],False)
            self.company_input = False
            return info["initialization"]

    def intake(self, parsed, scope, explicit, defaults, single=False, products=None):
        require_upload()
        batch = prepare(parsed,scope,explicit,defaults,single,products)
        self.company_input = False
        self.batch, self.local = batch, True
        self.mode, self.history = None, {}
        self.profile = self.result = self.table = self.folder = self.selected = None

    def external(self, mode, reference, use_history):
        require_upload()
        with self.lock, ExitStack() as stack:
            if interactive():
                stack.enter_context(guard.operation(_init))
            if mode not in demo.MODES or not self.local:
                raise ValueError
            version = self.active_reference if use_history else None
            if version:
                from .reference import for_assessment
                history,models = for_assessment(self,mode,reference)
                if interactive():
                    # Only this session's server-fitted estimator enters the trusted adapter.
                    target = Path(stack.enter_context(TemporaryDirectory(dir=self.root)))
                    with application.workspace(target,target):
                        ml_model.save(models,dict(self.session_reference[2]))
                    models = target
            else:
                history, models = compatibility(self.batch,mode,reference) if use_history and not interactive() else (None,None)
            if use_history and history is None:
                raise ValueError
            meta = self.batch.metadata
            result = application.assess(self.batch,output=self.root/"external"/mode,
                organization=meta["organization"],dataset=meta["dataset"],mode=mode,
                history=history,models=models,reference=reference)
            result["reference_version"] = version
            self.publish(self.batch,result,True)

    def publish(self,batch,result,local):
        folder = Path(result["output"]).resolve()
        if not folder.is_relative_to(self.root):
            raise ValueError
        normalized = {r.record_id:r.normalized for r in batch.records}
        rows = []
        history = {}
        with (folder/"audit.jsonl").open(encoding="utf8") as stream:
            for a in map(json.loads,stream):
                key = a["record_id"]
                value = normalized.pop(key)
                if a["validation"]["status"]=="passed":
                    for name, feature in a["evidence"]["context"]["features"].items():
                        counts = history.setdefault(name,dict(direct=0,fallback=0,limited=0))
                        category = feature.get("quality")
                        counts[category if category in counts else "limited"] += 1
                rows.append(dict(record_id=key,**value,decision=a["decision"],route=a["route"],
                    reasons=", ".join(a["reasons"]),review=a["review"],**a["scores"],
                    eligible=a["validation"]["status"]=="passed",covered=not a["missing"],
                    violations=[v["rule_id"] for v in a["validation"]["violations"]]))
        if normalized or len(rows)!=result["inputs"]:
            raise ValueError
        self.table = pd.DataFrame(rows)
        self.history = history
        self.mode = a["mode"]
        self.folder,self.result,self.batch,self.local = folder,result,batch,local
        self.selected = rows[0]["record_id"]
        self.profile = None

    def evidence(self,key):
        with (self.folder/"audit.jsonl").open(encoding="utf8") as stream:
            return next(a for a in map(json.loads,stream) if a["record_id"]==key)

    def reviews(self):
        return [json.loads(f.read_text(encoding="utf8")) for f in sorted((self.folder/"reviews").glob("*.json"))]

    def review(self,key,reviewer,action,reason,confirmed):
        if not confirmed or key not in set(self.table.loc[self.table.route=="flagged","record_id"]):
            raise ValueError
        with self.lock, application.workspace(self.folder.parents[1]):
            routing.review(self.folder.parent.name,self.folder.name,key,reviewer,action,reason)


def interactive():
    return os.getenv("DGUARD_MODE") == "public_interactive"


def require_upload():
    if not interactive():
        require_local()


def require_local():
    if os.getenv("DGUARD_MODE")!="local":
        raise PermissionError


def limits():
    cfg = load("settings")
    cfg["max_records"] = min(cfg["max_records"],LIMIT)
    return cfg


def upload(data,ext,sheet=None,*,historical=False):
    require_upload()
    if interactive():
        return guard.parse(data,ext,sheet,historical,_upload)
    return _upload(data,ext,sheet,limits())


def _upload(data,ext,sheet,cfg):
    if not data or len(data)>cfg["max_bytes"] or ext not in (".csv",".json",".xlsx"):
        raise ingestion.Reject("Supply a nonempty supported file within the byte limit")
    if ext==".xlsx" and not sheet:
        with ZipFile(BytesIO(data)) as archive:
            if sum(i.file_size for i in archive.infolist())>cfg["max_uncompressed_bytes"]:
                raise ingestion.Reject("Expanded workbook exceeds limit")
        with closing(load_workbook(BytesIO(data),read_only=True,keep_links=False)) as book:
            return [ws.title for ws in book.worksheets]
    headers,rows,title = ingestion.parse(data,ext,sheet,cfg)
    if not rows or not headers or len(headers)>100 or not all(isinstance(h,str) for h in headers):
        raise ingestion.Reject("Use 1-100 text headers and at least one record")
    return data,ext,headers,rows,title


def compatibility(batch,mode,reference):
    """Preflight admin-only external resources without deserializing code."""
    require_local()
    if not os.getenv("DGUARD_MODELS") or not os.getenv("DGUARD_HISTORY"):
        return None,None
    try:
        root = application.private(os.environ["DGUARD_MODELS"])
        history = application.private(os.environ["DGUARD_HISTORY"])
        cfg = ml_model.configuration(CONFIG/demo.MODES[mode])
        folder = application.private(root/cfg["artifact"])
        info = json.loads(application.private(folder/"manifest.json").read_text(encoding="utf8"))
        scope = {k:batch.metadata[k] for k in ("organization","dataset")}
        if list(scope.values())==list(demo.SCOPE.values()) or info["scope"]!=list(scope.values()):
            return None,None
        from .reference import calibrated
        if not calibrated(info):
            return None,None
        boundary = date.fromisoformat(info["cutoff"])
        if (boundary>reference or info["config"]!=cfg or info["packages"]!=ml_model.versions()
                or info["contracts"]!=ml_model.contract() or not 0<info["threshold"]<=1
                or info["columns"]!=[k for k in ml_model.names(cfg) if k in info["columns"]]
                or not info["columns"] or info["format"]!=1 or info["reference_version"]!="phase4-screened-1.0"
                or sha256(application.private(folder/"forest.joblib").read_bytes()).hexdigest()!=info["sha256"]
                or any(r.normalized.get("order_date") and r.normalized["order_date"]<=boundary for r in batch.records)):
            return None,None
        source = ingestion.ingest(history,**scope)
        if not source.errors and source.batch.metadata["batch_id"]==info["source_batch"]:
            return history,root
    except (ValueError,KeyError,TypeError,OSError):
        pass
    return None,None


def csv_export(frame):
    output = StringIO()
    writer = csv.writer(output,quoting=csv.QUOTE_ALL)
    writer.writerow(application.spreadsheet_cell(str(v)) for v in frame.columns)
    for row in frame.itertuples(index=False,name=None):
        writer.writerow(application.spreadsheet_cell(str(v)) if pd.notna(v) else "" for v in row)
    return output.getvalue().encode("utf-8-sig")


def safe_grid(frame):
    """Protect native table CSV downloads without changing audit values."""
    safe = frame.map(application.spreadsheet_cell)
    safe.columns = [application.spreadsheet_cell(k) for k in frame.columns]
    safe.index = frame.index.map(application.spreadsheet_cell)
    return safe


def research():
    return yaml.safe_load(RESEARCH.read_text(encoding="utf8")) if RESEARCH.is_file() else None
