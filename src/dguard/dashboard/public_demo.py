"""Fixed public example. Only immutable synthetic bytes cross sessions."""
from datetime import date
from functools import lru_cache
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .. import application, ingestion, ml_model
from . import company, reference, services as svc
from .resolution import prepare

SCOPE = ("Northwind", "purchasing")
AS_OF = date(2026, 1, 1)


@lru_cache(maxsize=1)
def files():
    with TemporaryDirectory() as tmp:
        folder = Path(tmp).resolve()
        company.generate(folder)
        return tuple((folder / f"dguard_company_{name}.csv").read_bytes()
                     for name in ("historical", "assessment"))


def _parse(data):
    return data, ".csv", *ingestion.parse(data, ".csv", None, svc.limits())


@lru_cache(maxsize=1)
def _bundle():
    # Called under the same process lock as the small demo. No upload,
    # visitor path, key, configuration or existing model can enter this fit.
    draft = reference._screen(_parse(files()[0]), dict(scope=SCOPE, explicit={}, defaults={}), "order")
    model, info = reference._train(draft)
    with TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        with application.workspace(root, root):
            ml_model.save(model, info)
        folder = root / info["config"]["artifact"]
        return (json.dumps(draft["stats"]), (folder / "manifest.json").read_bytes(),
                (folder / "forest.joblib").read_bytes())


def load_orders(work):
    with work.lock, svc._init:
        batch = prepare(_parse(files()[1]), SCOPE, {}, {})
        work.batch, work.local, work.company_input = batch, False, True
        work.mode, work.history = None, {}
        work.profile = work.result = work.table = work.folder = work.selected = None


def initialize(work):
    with work.lock, svc._init:
        _bundle()
        work.company_ready = True


def details(work):
    if not work.company_ready:
        raise ValueError("Prepare the synthetic reference first.")
    with svc._init:
        stats, manifest, _ = _bundle()
    return json.loads(stats), json.loads(manifest)


def assess(work):
    with work.lock, svc._init:
        if not work.company_input or not work.company_ready or work.local:
            raise ValueError("Load the synthetic orders and prepare their reference first.")
        # Reconstruct only from the fixed generator, never from session-supplied data.
        history, orders = files()
        batch = prepare(_parse(orders), SCOPE, {}, {})
        _, manifest, forest = _bundle()
        info = json.loads(manifest)
        with TemporaryDirectory(dir=work.root) as tmp:
            root = Path(tmp).resolve()
            folder = root / info["config"]["artifact"]
            folder.mkdir()
            (folder / "manifest.json").write_bytes(manifest)
            (folder / "forest.joblib").write_bytes(forest)
            source = root / "history.csv"
            source.write_bytes(history)
            result = application.assess(batch, output=work.root/"company", mode="order",
                                        organization=SCOPE[0], dataset=SCOPE[1], reference=AS_OF,
                                        history=source, models=root)
        result["reference_version"] = info["training_fingerprint"][:12]
        work.publish(batch, result, False)

