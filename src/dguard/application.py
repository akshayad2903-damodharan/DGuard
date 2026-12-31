"""Local application operations. Run one worker per private workspace."""
from contextlib import contextmanager
import json
import os
import shutil
from pathlib import Path
import threading
from time import perf_counter

from . import ml_model, pipeline, routing
from .evaluation import peak
from .ingestion import ingest, Result
from .bronze import Batch
from .validation import validate, summarize

_worker = threading.Lock()


def private(path):
    path = Path(path).expanduser().absolute()
    if path.resolve() != path or path == Path(path.anchor):
        raise ValueError("Choose a private directory without links or traversal")
    return path


@contextmanager
def workspace(output, models=None, scope=None):
    """Bind legacy module paths for one operation. Never accept an uploaded model."""
    root = private(output)
    trusted = private(models) if models else None

    def location(config):
        if trusted is None:
            raise ValueError("No trusted model directory")
        folder = private(trusted/config["artifact"])
        if scope:
            meta = json.loads(private(folder/"manifest.json").read_text(encoding="utf8"))
            if meta.get("scope") != scope:
                raise ValueError("Wrong model scope")
        return folder

    with _worker:
        old = routing.ROOT, pipeline.location, ml_model.location
        try:
            routing.ROOT = root
            pipeline.location = ml_model.location = location
            yield
        finally:
            routing.ROOT, pipeline.location, ml_model.location = old


def inspect(source, *, organization, dataset, reference=None, **options):
    result = _input(source, organization=organization, dataset=dataset, **options)
    if result.errors:
        raise ValueError("Rejected file. Check format, limits and column mapping")
    if reference:
        return summarize(validate(result.batch, reference=reference))
    from .profiling import profile
    return profile(result.batch)


def _input(source, **options):
    """Reuse a server-ingested batch, including its validated schema defaults."""
    if isinstance(source, Batch):
        if any(source.metadata[k] != options[k] for k in ("organization", "dataset")):
            raise ValueError("Incompatible batch scope")
        return Result(source, [])
    return ingest(source, **options)


def assess(source, *, output, organization, dataset, reference, mode, history=None,
           models=None, **options):
    start = perf_counter()
    root = private(output)
    root.mkdir(parents=True, exist_ok=True)
    minimum = int(os.getenv("DGUARD_MIN_FREE_MIB","64"))
    if minimum < 0 or shutil.disk_usage(root).free < minimum * 2**20:
        raise OSError("Insufficient staging space")
    with workspace(root, models, [organization,dataset]):
        previous = pipeline.ingest
        try:
            if isinstance(source, Batch):
                batch_id = source.metadata["batch_id"]
                scope = routing.digest([organization, dataset])[:32]
                prior = routing.folder(scope, batch_id, "manifest.json")
                if prior.exists():
                    original = json.loads(prior.read_text(encoding="utf8"))["source"]
                    if any(original.get(k)!=source.metadata.get(k) for k in ("defaults","intake")):
                        raise ValueError("Different mapping or defaults on published batch")
                pipeline.ingest = _input
            report = pipeline.run(source, organization=organization, dataset=dataset,
                                  reference=reference, mode=mode, history=history, **options)
        finally:
            pipeline.ingest = previous
        folder = routing.folder(report["scope"], report["batch_id"])
    summary = report["summary"]
    routes = {k:summary["routes"].get(k,0) for k in ("silver","flagged","quarantine","replay")}
    if sum(routes.values()) != summary["total"]:
        raise RuntimeError("Route count mismatch")
    return dict(inputs=summary["total"], **routes, workload=routes["flagged"]+routes["quarantine"],
                reviews=summary["reviews"], evidence_warning=summary["model_issue"],
                reused=report.get("reused",False), conserved=True, output=str(folder),
                seconds=round(perf_counter()-start,4), peak_mib=round(peak() or 0,2),
                original_inference_seconds=report["seconds"]["inference"])


def spreadsheet_cell(value):
    """Use only at CSV export, never during ingestion or audit persistence."""
    if isinstance(value, str) and (value.startswith(("\r","\n","\t")) or
                                   value.lstrip().startswith(("=","+","-","@"))):
        return "'"+value
    return value
