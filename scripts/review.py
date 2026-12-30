import argparse
import json
from pathlib import Path

from dguard.routing import review

parser=argparse.ArgumentParser()
for name in ("scope","batch_id","record_id","reviewer","disposition","reason"):
    parser.add_argument("--"+name.replace("_","-"),required=True)
parser.add_argument("--correction",type=Path)
args=parser.parse_args()
if args.correction:
    args.correction=json.loads(args.correction.read_text(encoding="utf8"))
review(**vars(args))
print("Review event recorded. Automated decision unchanged.")
