from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json

from .normalization import normalize


@dataclass
class Record:
    record_id: str
    position: int
    raw: dict
    normalized: dict
    issues: dict


@dataclass
class Batch:
    metadata: dict
    records: list
    mapping: object


def build(data, filename, organization, dataset, sheet, rows, mapping, schema):
    digest = sha256(data).hexdigest()
    scope = json.dumps([organization, dataset, digest, sheet]).encode()
    batch_id = sha256(scope).hexdigest()
    metadata = dict(filename=filename, organization=organization, dataset=dataset,
                    sha256=digest, sheet=sheet, batch_id=batch_id,
                    ingested_at=datetime.now(timezone.utc).isoformat(),
                    schema_version=schema["version"], business_key=schema["business_key"],
                    defaults=schema["defaults"].copy())
    records = [Record(f"{batch_id}:{pos}", pos, raw, *normalize(raw, mapping, schema))
               for pos, raw in enumerate(rows, 1)]
    return Batch(metadata, records, mapping)
