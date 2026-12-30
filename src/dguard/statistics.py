"""Decimal-only robust statistics and strict policy parsing."""
from datetime import date
from decimal import Decimal, localcontext
from pathlib import Path
import yaml

from .rules import StrictLoader
from .schema_mapping import CONFIG

NUMERIC = ("unit_price", "quantity", "delivery_days")
FACTOR = Decimal("0.67448975")


def number(x):
    if isinstance(x, Decimal):
        return x if x.is_finite() and abs(x.adjusted()) <= 100 and len(x.as_tuple().digits) <= 100 else None
    if type(x) not in (Decimal, int, float):
        return None
    d = Decimal(str(x))
    if not d.is_finite() or abs(d.adjusted()) > 100 or len(d.as_tuple().digits) > 100:
        return None
    return d


def policy(path=CONFIG / "statistics.yaml"):
    config = yaml.load(Path(path).read_text(encoding="utf8"), Loader=StrictLoader)
    try:
        check(config)
    except (KeyError, TypeError, AttributeError, ValueError) as exc:
        raise ValueError("Invalid statistics policy. Check fields, thresholds and evidence limits") from exc
    return config


def check(c):
    def require(ok):
        if not ok:
            raise ValueError("Invalid statistical setting")

    require(set(c) == set("version minimum min_features allow_warnings reference freeze_after "
                          "product_fallback quantity_band relationship features relationship_days".split()))
    require(isinstance(c["version"], str) and c["version"].strip())
    require(c["reference"] in ("screened", "reviewed"))
    if c["freeze_after"] is not None:
        c["freeze_after"] = date.fromisoformat(c["freeze_after"])
    if c["quantity_band"] is not None:
        require(number(c["quantity_band"]) > 0)
        c["quantity_band"] = number(c["quantity_band"])
    for key in ("allow_warnings", "product_fallback"):
        require(type(c[key]) is bool)
    rel = c["relationship"]
    require(set(rel) == {"enabled", "support", "rare_below", "min_supplier"})
    require(type(rel["enabled"]) is bool and 0 < number(rel["rare_below"]) < 1)
    rel["rare_below"] = number(rel["rare_below"])
    require(set(c["features"]) == set(NUMERIC))
    integers = [c["minimum"], c["min_features"], c["relationship_days"],
                rel["support"], rel["min_supplier"]]
    enabled = int(rel["enabled"])
    for f in c["features"].values():
        require(set(f) == {"enabled", "days", "z", "iqr", "absolute", "relative"})
        require(type(f["enabled"]) is bool)
        enabled += f["enabled"]
        integers.append(f["days"])
        for k in ("z", "iqr", "absolute", "relative"):
            f[k] = number(f[k])
            require(f[k] >= 0)
        require(f["z"] and f["iqr"] and (f["relative"] or f["absolute"]))
    require(all(type(x) is int and x > 0 for x in integers))
    require(c["minimum"] >= 2 and c["min_features"] <= enabled)


def quantile(ordered, fraction):
    """Linear interpolation at (n-1)*fraction on sorted finite Decimals."""
    if not ordered:
        return None
    position = Decimal(str(fraction)) * (len(ordered) - 1)
    i = int(position)
    return ordered[i] + (ordered[min(i+1, len(ordered)-1)] - ordered[i]) * (position-i)


def evidence(values, observed, settings):
    data = sorted(v for x in values if (v := number(x)) is not None)
    x = number(observed)
    if not data or x is None:
        return None
    with localcontext() as ctx:
        ctx.prec = 512
        mid = quantile(data, ".5")
        mad = quantile(sorted(abs(v-mid) for v in data), ".5")
        q1, q3 = quantile(data, ".25"), quantile(data, ".75")
        iqr = q3-q1
        lower, upper = q1-settings["iqr"]*iqr, q3+settings["iqr"]*iqr
        delta = x-mid
        z = FACTOR*delta/mad if mad else None
        relative = delta/abs(mid) if mid else None
        tolerance = max(settings["absolute"], abs(mid)*settings["relative"])
        triggers = []
        if not mad or not iqr:
            if abs(delta) > tolerance:
                triggers.append("zero_spread_tolerance")
        elif abs(z) > settings["z"] and not lower <= x <= upper:
            triggers.extend(["modified_z", "iqr"])
        ctx.prec = 28
        return dict(count=len(data), median=mid, mad=mad, q1=q1, q3=q3, iqr=iqr,
                    lower=lower, upper=upper, z=None if z is None else +z,
                    relative=None if relative is None else +relative, tolerance=tolerance, triggers=triggers)
