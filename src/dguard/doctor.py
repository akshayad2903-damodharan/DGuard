"""Local diagnostics. Never unpickle a model during diagnostics."""
from importlib.metadata import version, requires, PackageNotFoundError
import json
import os
import sys
from tempfile import TemporaryFile


def diagnose(home):
    blocking, warnings = [], []
    notes = dict(blocking=blocking,warnings=warnings,python=sys.version.split()[0],
                 threads={k:os.getenv(k,"library default") for k in
                          ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS")})
    if sys.version_info < (3,12):
        blocking.append("Python 3.12 or later required")
    elif sys.version_info[:2] != (3,12):
        warnings.append("Only Python 3.12 tested")
    for spec in requires("dguard") or []:
        if ";" in spec:
            continue
        name,expected = spec.split("==")
        try:
            if version(name)!=expected:
                blocking.append("Version mismatch for "+name)
        except PackageNotFoundError:
            blocking.append("Install "+name)
    if blocking:
        return notes
    try:
        from .schema_mapping import load
        from .application import private
        from . import demo, ml_model
        for name in ("schema","settings","rules","decision","statistics","model","model_order","phase6_lock"):
            if not isinstance(load(name),dict):
                blocking.append("Invalid configuration "+name)
        notes["config"]="available"
        output = private(home/"reports")
        output.mkdir(parents=True,exist_ok=True)
        with TemporaryFile(dir=output):
            notes["output"]="writable"
    except MemoryError:
        raise
    except Exception:
        blocking.append("Check runtime imports, configuration, paths and write access")
        return notes
    try:
        folder = private(home/"demo")
        demo.check(folder)
        batch = demo.ingest(folder/"history.csv",**demo.SCOPE).batch
        for mode,name in demo.MODES.items():
            cfg = ml_model.configuration(demo.CONFIG/name)
            info = json.loads((folder/"models"/cfg["artifact"]/"manifest.json").read_text())
            if (info["config"] != cfg or info["packages"] != ml_model.versions()
                    or info["contracts"] != ml_model.contract() or info["scope"] != list(demo.SCOPE.values())
                    or info["cutoff"] != str(demo.CUTOFF) or info["source_batch"] != batch.metadata["batch_id"]
                    or info["columns"] != ml_model.names(cfg)
                    or info["threshold"] != load("phase6_lock")["models"][cfg["artifact"]]["threshold"]
                    or info["sha256"] != demo.digest(folder/"models"/cfg["artifact"]/"forest.joblib")):
                raise ValueError
        notes["demo"]="inputs, history and both model manifests compatible"
    except MemoryError:
        raise
    except Exception:
        warnings.append("Optional demo absent or incompatible. Run init-demo in a fresh home.")
    if not os.getenv("DGUARD_MODELS"):
        warnings.append("No trusted external model directory configured. External assessments will hold.")
    return notes
