"""Strict, data-only validation policy."""
from copy import deepcopy
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re
import yaml

from .schema_mapping import CONFIG

FIELDS = {
    'REQUIRED': ['schema'],
    'TYPE': ['schema'],
    'KEY': ['business_key'],
    'QUANTITY': ['quantity'],
    'PRICE': ['unit_price'],
    'CODE_FORMAT': ['currency', 'unit_of_measure'],
    'SUPPORTED': ['currency', 'unit_of_measure'],
    'GROSS': ['quantity', 'unit_price', 'total_amount'],
    'ADJUSTMENT': ['total_amount', 'discount_amount', 'tax_amount'],
    'DATE': ['order_date'],
    'DELIVERY': ['delivery_days'],
    'CONFLICT': ['business_key'],
    'REPLAY': ['business_key'],
}
PARAMS = {
    'QUANTITY': ['fractional', 'returns', 'min', 'max'],
    'PRICE': ['allow_zero', 'min', 'max'],
    'SUPPORTED': ['precision', 'units'],
    'GROSS': ['rounding', 'tolerance'],
    'DATE': ['min', 'max', 'future_days'],
}
LOCKED = {"REQUIRED", "TYPE", "KEY", "CONFLICT", "REPLAY"}


class StrictLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        result = super().construct_mapping(node, deep)
        if len(result) != len(node.value):
            raise ValueError("Duplicate YAML key")
        return result


def read_policy(path=CONFIG / "rules.yaml"):
    return yaml.load(Path(path).read_text(encoding="utf8"), Loader=StrictLoader)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def compile_policy(config):
    try:
        return _compile(deepcopy(config))
    except (TypeError, KeyError, AttributeError, InvalidOperation) as exc:
        raise ValueError("Malformed rules or parameters") from exc


def _compile(config):
    require(set(config) == {"version", "rules"} and isinstance(config["version"], str)
            and config["version"].strip(), "Expected rules and a version string")
    rules = config["rules"]
    require(set(rules) == set(FIELDS), "Unknown or missing rule identifier")
    for code, rule in rules.items():
        require(set(rule) == {"name", "description", "fields", "enabled", "severity",
                              "parameters", "explanation"}, f"Invalid attributes for {code}")
        require(all(isinstance(rule[k], str) and rule[k].strip()
                    for k in ("name", "description", "explanation")), f"Invalid text for {code}")
        require(rule["fields"] == FIELDS[code] and type(rule["enabled"]) is bool
                and rule["severity"] in ("critical", "warning", "informational")
                and isinstance(rule["parameters"], dict)
                and set(rule["parameters"]) == set(PARAMS.get(code, [])), f"Invalid policy for {code}")
        if code in LOCKED:
            expected = "informational" if code == "REPLAY" else "critical"
            require(rule["enabled"] and rule["severity"] == expected, f"Mandatory rule {code}")
    params = {k: r["parameters"] for k, r in rules.items()}
    for code in ("PRICE", "QUANTITY", "DATE"):
        p = params[code]
        for key in ("min", "max"):
            if p[key] is not None:
                if code == "DATE":
                    p[key] = date.fromisoformat(p[key])
                else:
                    p[key] = Decimal(str(p[key]))
                    require(p[key].is_finite() and p[key] >= 0, f"Invalid {code} bound")
        require(None in (p["min"], p["max"]) or p["min"] <= p["max"], f"Inverted {code} bounds")
    for flag in ("returns", "fractional"):
        require(type(params["QUANTITY"][flag]) is bool, "Invalid quantity option")
    q = params["QUANTITY"]
    if not q["fractional"] and q["max"] is not None:
        require(q["max"].to_integral_value(rounding="ROUND_FLOOR") >=
                max(1, (q["min"] or Decimal(0)).to_integral_value(rounding="ROUND_CEILING")),
                "No whole quantity fits the configured range")
    price = params["PRICE"]
    require(type(price["allow_zero"]) is bool and (not price["allow_zero"] or not price["min"]),
            "Invalid zero price policy")
    require(params["QUANTITY"]["max"] != 0 and (price["allow_zero"] or price["max"] != 0),
            "Maximum excludes all valid amounts")
    future = params["DATE"]["future_days"]
    require(future is None or type(future) is int and future >= 0, "Invalid future tolerance")
    gross = params["GROSS"]
    gross["tolerance"] = Decimal(str(gross["tolerance"]))
    require(gross["rounding"] in ("ROUND_HALF_UP", "ROUND_HALF_EVEN", "ROUND_DOWN")
            and gross["tolerance"].is_finite() and gross["tolerance"] >= 0, "Invalid rounding policy")
    codes = params["SUPPORTED"]
    units, precision = codes["units"], codes["precision"]
    require(isinstance(units, list) and units and len(set(units)) == len(units)
            and all(re.fullmatch("[A-Z][A-Z0-9]*", u) for u in units), "Invalid unit list")
    require(precision and all(re.fullmatch("[A-Z]{3}", c) and type(v) is int and 0 <= v <= 18
                              for c, v in precision.items()), "Invalid currency precision")
    require(not rules["GROSS"]["enabled"] or rules["SUPPORTED"]["enabled"],
            "Gross comparison requires supported currencies")
    require(not rules["SUPPORTED"]["enabled"] or rules["CODE_FORMAT"]["enabled"],
            "Supported codes require syntax validation")
    return rules
