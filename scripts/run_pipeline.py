import argparse
from datetime import date
import json
from pathlib import Path
from time import perf_counter
import yaml

from dguard.pipeline import run
from dguard.schema_mapping import CONFIG

parser=argparse.ArgumentParser()
parser.add_argument("--file",type=Path,required=True,dest="source")
parser.add_argument("--history",type=Path)
parser.add_argument("--sheet")
parser.add_argument("--organization",required=True)
parser.add_argument("--dataset",required=True)
parser.add_argument("--reference",type=date.fromisoformat,required=True)
parser.add_argument("--mode",choices=["order","retrospective"],default="order")
parser.add_argument("--model-config",type=Path)
parser.add_argument("--decision-config",type=Path,default=CONFIG/"decision.yaml")
args=parser.parse_args()
start=perf_counter()
try:
    report=run(**vars(args))
    print(json.dumps({k:report[k] for k in ("scope","batch_id","summary","seconds")},indent=2))
    import sys
    if sys.platform=="win32":
        import ctypes
        from ctypes import wintypes
        class Counters(ctypes.Structure):
            _fields_=[("size",wintypes.DWORD),("faults",wintypes.DWORD)]+[
                (name,ctypes.c_size_t) for name in ("peak","current","a","b","c","d","e","f")]
        memory=Counters()
        memory.size=ctypes.sizeof(memory)
        if ctypes.windll.psapi.GetProcessMemoryInfo(wintypes.HANDLE(-1),ctypes.byref(memory),memory.size):
            print("Peak process MiB",memory.peak/2**20)
    print("Reused" if report.get("reused") else "Published",perf_counter()-start)
except (ValueError, OSError, TypeError, KeyError, yaml.YAMLError) as error:
    print(json.dumps({"error":str(error) if type(error) is ValueError else
                      "Check configuration, permissions and writer lock. No new batch published."}))
    raise SystemExit(2)
