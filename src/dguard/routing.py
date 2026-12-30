"""Single-host, single-writer staged publication under a fixed local root."""
from contextlib import contextmanager, ExitStack
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from uuid import uuid4

from .schema_mapping import CONFIG

ROOT = CONFIG.parent/"reports"/"decisions"


def now():
    return datetime.now(timezone.utc).isoformat()


def encode(value):
    return json.dumps(value,default=str,allow_nan=False,sort_keys=True,separators=(",",":"))


def digest(value):
    return sha256(encode(value).encode()).hexdigest()


def folder(*parts):
    root = ROOT.resolve()
    if root != ROOT.absolute() or any(part in (".","..") or "/" in part or chr(92) in part or ":" in part for part in parts):
        raise ValueError("Use a local decision directory without links")
    path = root.joinpath(*parts)
    if path.resolve()!=path or not path.is_relative_to(root):
        raise ValueError("Unsafe audit path")
    return path


def write(path,data):
    with path.open("x",encoding="utf8") as f:
        f.write(encode(data)+"\n")


def failure(errors):
    root=folder("failures")
    root.mkdir(parents=True,exist_ok=True)
    write(root/(uuid4().hex+".json"),dict(timestamp=now(),errors=errors))


@contextmanager
def publication(meta,run):
    scope=digest([meta["organization"],meta["dataset"]])[:32]
    base=folder(scope)
    base.mkdir(parents=True,exist_ok=True)
    lock=folder(scope,"writer.lock")
    with lock.open("x") as f:
        f.write(now())
    try:
        final=folder(scope,meta["batch_id"])
        if final.exists():
            old=json.loads((final/"manifest.json").read_text(encoding="utf8"))
            if old["run"]!=run:
                raise ValueError("Batch already published under different inputs. Review prior manifest")
            yield final,old,None
            return
        prior={}
        for ledger in base.glob("[0-9a-f]"*64+"/ledger.jsonl"):
            with ledger.open(encoding="utf8") as f:
                for line in f:
                    entry=json.loads(line)
                    prior.setdefault(entry["key"],entry)
        stage=folder(scope,".pending-"+uuid4().hex)
        stage.mkdir()
        yield stage,None,prior
        if not (stage/"manifest.json").is_file():
            raise OSError("Incomplete staging directory")
        stage.rename(final)
    finally:
        lock.unlink()


class Routes:
    def __init__(self,root):
        self.root=root
        self.stack=ExitStack()
        self.ids=set()
        self.queue=[]

    def __enter__(self):
        try:
            self.files={k:self.stack.enter_context((self.root/(k+".jsonl")).open("x",encoding="utf8"))
                        for k in ("bronze","silver","flagged","quarantine","replay","audit","ledger","queue")}
        except Exception:
            self.stack.close()
            raise
        return self

    def __exit__(self,*exc):
        self.stack.close()

    def emit(self,name,value):
        self.files[name].write(encode(value)+"\n")

    def route(self,original,o,audit,entry):
        key=o.record_id
        if key in self.ids:
            raise ValueError("Repeated record identifier")
        self.ids.add(key)
        self.emit("bronze",dict(record_id=key,raw=original.raw,position=original.position,
                                issues=original.issues))
        self.emit("audit",audit)
        route=audit["route"]
        self.emit(route,dict(record_id=key,normalized=o.record.normalized,decision=audit["decision"],
                             reasons=audit["reasons"],links=o.violations))
        if entry and route!="replay":
            self.emit("ledger",entry)
        if route=="flagged":
            self.queue.append(dict(record_id=key,priority=audit["priority"],review=audit["review"],
                                   risk=audit["scores"]["risk"],reasons=audit["reasons"]))

    def finish(self,expected):
        if self.ids!=expected:
            raise ValueError("Missing or unexpected decision outcome")
        for row in sorted(self.queue,key=lambda r:(["high","medium","low"].index(r["priority"]),
                                                  -(r["risk"] or 0))):
            self.emit("queue",row)


def review(scope,batch_id,record_id,reviewer,disposition,reason,correction=None):
    import re
    if not re.fullmatch("[0-9a-f]{32}", scope) or not re.fullmatch("[0-9a-f]{64}",batch_id):
        raise ValueError("Use manifest scope and batch hashes")
    if disposition not in ("confirmed_legitimate","confirmed_error","correction_required","further_evidence"):
        raise ValueError("Unknown disposition")
    if not reviewer.strip() or not reason.strip() or correction is not None and not isinstance(correction,dict):
        raise ValueError("Supply reviewer, reason and optional corrected object")
    base=folder(scope,batch_id)
    with (base/"audit.jsonl").open(encoding="utf8") as stream:
        original=next((r for r in map(json.loads,stream) if r["record_id"]==record_id),None)
    if not original:
        raise ValueError("Unknown record")
    events=folder(scope,batch_id,"reviews")
    events.mkdir(exist_ok=True)
    event=dict(record_id=record_id,original_decision=original["decision"],reviewer=reviewer,
               reason=reason,disposition=disposition,timestamp=now(),previous_version=record_id,
               corrected_version=correction)
    write(events/(uuid4().hex+".json"),event)
    return event
