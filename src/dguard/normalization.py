from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import re


def normalize(raw, mapping, schema):
    values = {name: raw.get(h) for h, name in mapping.columns.items()}
    issues = {}
    for name, default in schema["defaults"].items():
        values.setdefault(name, default)
    for name, value in values.items():
        text = "" if value is None else str(value).strip()
        values[name] = None
        if not text:
            issues[name] = "missing"
            continue
        try:
            if isinstance(value, bool):
                raise ValueError
            if name in schema["decimal_fields"] or name == "delivery_days":
                if not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)", text):
                    raise ValueError
                number = Decimal(text)
                if name == "delivery_days":
                    if number != int(number):
                        raise ValueError
                    number = int(number)
                values[name] = number
            elif name == "order_date":
                if isinstance(value, datetime) and not value.time():
                    values[name] = value.date()
                elif re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
                    values[name] = date.fromisoformat(text)
                else:
                    raise ValueError
            elif name in ("currency", "unit_of_measure"):
                values[name] = text.upper()
            else:
                values[name] = text
        except (InvalidOperation, ValueError, OverflowError):
            issues[name] = "conversion_failed"
    return values, issues
