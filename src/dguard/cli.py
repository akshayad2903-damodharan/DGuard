"""Console interface. Calls also return structured application results."""
import argparse
from datetime import date
from importlib.metadata import version
import json
import os
from pathlib import Path
import sys


def parser():
    p = argparse.ArgumentParser(prog="dguard", description="Local procurement reliability gate")
    p.add_argument("--version", action="version", version="DGuard "+version("dguard"))
    p.add_argument("--home", type=Path, default=os.getenv("DGUARD_HOME",str(Path.home()/".dguard")),
                   help="private workspace for demo and reports")
    commands = p.add_subparsers(dest="action",required=True)
    commands.add_parser("doctor", help="check required environment and optional demo")
    commands.add_parser("evaluate", help="verify retained Phase 7 results from trusted repository root")
    for name in ("init-demo","demo"):
        cmd = commands.add_parser(name,help="prepare synthetic files and models" if name=="init-demo"
                                  else "initialize and assess the synthetic sample")
        cmd.add_argument("--size",choices=("small","medium"),default="small")
        if name=="demo":
            cmd.add_argument("--mode",choices=("order","retrospective"),default="order")
    for name in ("profile","validate","assess"):
        cmd = commands.add_parser(name,help={"profile":"summarize columns without printing records",
            "validate":"check deterministic rules","assess":"publish decisions and private evidence"}[name])
        cmd.add_argument("source",type=Path,help="CSV, XLSX or flat JSON array")
        cmd.add_argument("--organization",required=True)
        cmd.add_argument("--dataset",required=True)
        cmd.add_argument("--mapping",type=Path,help="JSON object mapping headers to canonical fields")
        cmd.add_argument("--sheet",help="Excel worksheet name")
        if name!="profile":
            cmd.add_argument("--reference",type=date.fromisoformat,required=True,help="as-of YYYY-MM-DD")
        if name=="assess":
            cmd.add_argument("--mode",choices=("order","retrospective"),required=True)
            evidence = cmd.add_mutually_exclusive_group(required=True)
            evidence.add_argument("--history",type=Path,help="trusted training source matching local model")
            evidence.add_argument("--no-history",action="store_true",help="hold insufficient evidence")
    cmd = commands.add_parser("review",help="append an event to an external assessment")
    for name in ("scope","batch-id","record-id","reviewer","disposition"):
        cmd.add_argument("--"+name,required=True)
    cmd.add_argument("--reason-file",type=Path,required=True,help="private UTF-8 text")
    return p


def execute(a):
    if a.action=="evaluate":
        from .evaluation import BASE, REGISTERED, digest, verify
        root = BASE/REGISTERED
        verify(root)
        outputs = json.loads((root/"manifest.json").read_text(encoding="utf8"))["outputs"]
        for name, expected in outputs.items():
            path = (root/name).resolve()
            if not path.is_relative_to(root.resolve()) or digest(path)!=expected:
                raise ValueError("Research integrity failure")
        return dict(verified=len(outputs),report=str(root/"FINAL_RESEARCH_REPORT.md"))
    if a.action=="doctor":
        from .doctor import diagnose
        return diagnose(a.home)
    from . import application as app
    if a.action in ("demo","init-demo"):
        from .demo import initialize, run
        count = 96 if a.size=="small" else 998
        return initialize(a.home,count) if a.action=="init-demo" else run(a.home,a.mode,count)
    if a.action=="review":
        with app.workspace(a.home/"reports"):
            app.routing.review(a.scope,a.batch_id,a.record_id,a.reviewer,a.disposition,
                               a.reason_file.read_text(encoding="utf8").strip())
        return {"event":"Recorded. Original decision unchanged."}
    mapping = json.loads(a.mapping.read_text(encoding="utf-8-sig")) if a.mapping else {}
    if not isinstance(mapping,dict) or not all(isinstance(v,str) for v in mapping.values()):
        raise ValueError("Invalid mapping")
    options = dict(organization=a.organization,dataset=a.dataset,explicit=mapping,sheet=a.sheet,
                   reference=getattr(a,"reference",None))
    if a.action=="assess":
        return app.assess(a.source,output=a.home/"reports",models=os.getenv("DGUARD_MODELS"),
                          history=a.history,mode=a.mode,**options)
    result = app.inspect(a.source,**options)
    if a.action=="profile":
        return {k:result[k] for k in ("records","column_count","history")} | {
            "missing":{k:v["missing"] for k,v in result["columns"].items()}}
    return result


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        result = execute(args)
        print(json.dumps(result,indent=2,allow_nan=False))
        return int(bool(result.get("blocking")))
    except MemoryError:
        print("Insufficient memory. Close other workloads and retry in a fresh process.",file=sys.stderr)
        return 1
    except FileExistsError:
        print("Existing output or active writer. Check the workspace lock and manifest.",file=sys.stderr)
    except ImportError:
        print("Missing dependency. Run dguard doctor and python -m pip check.",file=sys.stderr)
    except OSError:
        print("Check input paths, free space and private directory permissions.",file=sys.stderr)
    except (ValueError,TypeError,KeyError,RuntimeError):
        print("Operation rejected. Check format, limits, mapping, dates, scope and existing manifests. "
              "For changed demo files choose a fresh --home.",file=sys.stderr)
    except Exception as error:
        print(f"Operation failed ({type(error).__name__}). Check local configuration.",file=sys.stderr)
    return 1


if __name__=="__main__":
    sys.exit(main())
