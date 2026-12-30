"""Resolve original headers without renaming or guessing conflicts."""
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
import os
import re

import yaml

_package = Path(__file__).resolve().parent
_defaults = _package / "defaults"
CONFIG = Path(os.environ.get("DGUARD_CONFIG", _defaults if _defaults.is_dir()
                             else _package.parents[1] / "config")).resolve()


def load(name):
    return yaml.safe_load((CONFIG / f"{name}.yaml").read_text(encoding="utf8"))


def token(header):
    return re.sub(r"[\s_-]+", "_", header.strip().casefold())


@dataclass
class Mapping:
    columns: dict
    extras: list
    errors: list


def map_columns(headers, schema=None, explicit=None):
    schema = schema if schema is not None else load("schema")
    explicit = explicit or {}
    names = schema["required"] + schema["conditional"] + schema["optional"]
    aliases = defaultdict(set)
    errors, extras, columns = [], [], {}
    for name in names:
        for alias in [name, *schema["aliases"].get(name, [])]:
            aliases[token(alias)].add(name)
    defaults = schema["defaults"]
    for name, value in defaults.items():
        if name not in schema["conditional"] or not isinstance(value, str) or not value.strip():
            errors.append(f"Invalid dataset default for {name}")
    keys = schema["business_key"]
    if not keys or not set(keys) <= set(names):
        errors.append("Configure business_key using canonical columns")
    if set(explicit) - set(headers):
        errors.append("Explicit mapping references an absent header")
    seen = set()
    for i, header in enumerate(headers, 1):
        key = token(header) if isinstance(header, str) else ""
        if not key or key in seen:
            errors.append(f"Empty or duplicate header at column {i}")
            continue
        seen.add(key)
        targets = {explicit[header]} if header in explicit else aliases[key]
        if not targets:
            extras.append(header)
        elif len(targets) != 1 or not targets <= set(names):
            errors.append(f"Ambiguous or unknown target at column {i}")
        else:
            target = next(iter(targets))
            if target in columns.values():
                errors.append(f"Multiple columns map to {target}")
            else:
                columns[header] = target
    for name in dict.fromkeys(schema["required"] + schema["conditional"] + keys):
        if name not in columns.values() and name not in defaults:
            errors.append(f"Missing required column {name}")
    return Mapping(columns, extras, errors)
