"""Synthetic line items. Keep hidden dates and targets outside input rows."""
from collections import defaultdict
from decimal import Decimal
import math

import numpy as np
import pandas as pd

from .schema_mapping import load

ERRORS = ("missing_supplier", "invalid_number", "negative_quantity", "invalid_price",
          "invalid_date", "wrong_total", "conflicting_key")
CONTEXT = ("extreme_price", "unusual_quantity", "slow_delivery", "rare_pair", "combination")


def money(cents):
    return format(Decimal(int(cents)).scaleb(-2), ".2f")


def split_dates(dates, ratios):
    if len(ratios) != 3 or min(ratios) <= 0 or not math.isclose(sum(ratios), 1):
        raise ValueError("Provide three positive ratios summing to one")
    first, second = np.quantile(dates, [ratios[0], sum(ratios[:2])], method="higher")
    return np.where(dates < first, "train", np.where(dates < second, "validation", "test"))


def generate(**overrides):
    cfg = load("settings")["synthetic"] | overrides
    n, ns, npd = (cfg[k] for k in ("transactions", "suppliers", "products"))
    if min(ns, npd) < 4 or n < 1 or not 0 <= cfg["rate"] <= 1:
        raise ValueError("Use at least four suppliers and products, positive size and rate in [0,1]")
    rng = np.random.default_rng(cfg["seed"])
    start = pd.Timestamp("2023-01-01")
    days = (start + pd.DateOffset(months=cfg["months"]) - start).days
    dates = np.sort(rng.integers(0, days, n))
    splits = split_dates(dates, cfg["ratios"])
    # Hold back randomly chosen entities until the test window.
    suppliers, products = rng.permutation(ns), rng.permutation(npd)
    active_s, active_p = ns - max(1, ns // 20), npd - max(1, npd // 20)
    prices = rng.integers(500, 150000, npd)
    factors = rng.uniform(.90, 1.10, ns)
    lead = rng.integers(2, 15, ns)
    volumes = rng.uniform(8, 65, npd)
    order_ids = rng.permutation(n)
    chosen = rng.choice(n, round(n * cfg["rate"]), replace=False)
    injections = dict(zip(chosen, (ERRORS + CONTEXT) * (1 + len(chosen) // 12)))
    rows, truth = [], []
    available = defaultdict(list)
    for i, day in enumerate(dates):
        date = start + pd.Timedelta(days=int(day))
        kind = injections.get(i)
        events = []
        if kind == "conflicting_key" and not available[day]:
            kind = "wrong_total"
        new = splits[i] == "test" and not kind and rng.random() < .08
        p = int(rng.integers(active_p))
        if new and rng.random() < .5:
            p = int(rng.integers(active_p, npd))
            events.append("new_product")
        # Two established vendors and a low-volume third vendor per product.
        rank = rng.random()
        offset = 0 if rank < .72 else 1 if rank < .98 else 2
        s = (p + offset) % active_s
        if new and not events:
            s = int(rng.integers(active_s, ns))
            events.append("new_supplier")
        if kind == "rare_pair":
            s = (p + int(rng.integers(3, active_s))) % active_s if active_s > 3 else (p + 2) % active_s
        category = int(products[p]) % cfg["categories"]
        peak = date.month in (11, 12) and category % 2 == 0
        bulk = rng.random() < .045
        if peak:
            events.append("seasonal")
        if bulk:
            events.append("bulk")
        change = day >= days * .55 and p % 7 == 0
        if change:
            events.append("price_change")
        q = max(1, round(rng.lognormal(math.log(volumes[p]), .45)
                         * (2 if peak else 1) * (5 if bulk else 1)))
        baseline = prices[p] * factors[s] * (1 + .035 * day / 365) * (1.09 if change else 1)
        price = round(baseline * rng.normal(1, .035) * (.90 if q >= volumes[p] * 3 else 1))
        delivery = max(1, round(lead[s] + rng.normal(0, 1.3) + (2 if bulk else 0)))
        severe = bool(rng.integers(2))
        types = [kind] if kind else []
        if kind == "extreme_price":
            price = round(price * (8 if severe else 1.35))
            if rng.random() < .12:
                types.append("slow_delivery")
        if "slow_delivery" in types:
            delivery += 45 if severe else 8
        if kind == "unusual_quantity":
            q *= 40 if severe else 9
            price = round(.9 * baseline)
        if kind == "combination":
            # Common order volume for a bulk purchase, but lacks the normal discount.
            q = round(volumes[p] * 4)
            price = round(baseline * 1.045)
        wh = int(rng.integers(cfg["warehouses"]))
        row = dict(purchase_order_id=f"PO{order_ids[i]:08}", line_item_id="001",
                   supplier_id=f"S{suppliers[s]:04}", product_id=f"P{products[p]:04}",
                   order_date=date.date().isoformat(), quantity=q, unit_price=money(price),
                   total_amount=money(price * q), currency="INR",
                   unit_of_measure=("EA", "KG", "L")[category % 3],
                   product_category=f"C{category}", department=f"D{(category + int(rng.random() < .2)) % cfg['departments']}",
                   warehouse=f"W{wh}", region=f"R{wh % 3}", delivery_days=delivery,
                   discount_amount="0.00", tax_amount="0.00")
        if kind == "conflicting_key":
            row = rows[available[day].pop()].copy()
            row["quantity"] += 1
            row["total_amount"] = format(Decimal(row["unit_price"]) * row["quantity"], ".2f")
            events = []
        elif kind in ERRORS:
            field, value = {
                "missing_supplier": ("supplier_id", ""),
                "invalid_number": ("quantity", "many"),
                "negative_quantity": ("quantity", -q),
                "invalid_price": ("unit_price", "0.00"),
                "invalid_date": ("order_date", "2024-02-31"),
                "wrong_total": ("total_amount", money(price * q + (50000 if severe else 5))),
            }[kind]
            row[field] = value
        elif not kind and not new:
            available[day].append(i)
        rows.append(row)
        category_label = "error" if kind in ERRORS else "suspicious" if kind else "legitimate"
        if kind in ("combination", "rare_pair"):
            severe = False
        elif kind in ERRORS and kind != "wrong_total":
            severe = True
        truth.append(dict(error=kind in ERRORS, category=category_label, types=types,
                          severity=("severe" if severe else "subtle") if kind else "none",
                          legitimate_novelty=bool(events and not kind), events=events if not kind else [],
                          generated_date=date.date().isoformat(), split=str(splits[i])))
    return rows, truth
