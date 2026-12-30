"""Descriptive profiles only. History counts measure availability, not trust."""
from collections import Counter, defaultdict
from decimal import Decimal, DecimalException

import pandas as pd

from .schema_mapping import load


def history(rows, keys, minimum, allowed=None):
    dated = defaultdict(list)
    for index, row in enumerate(rows):
        group = tuple(row.get(k) for k in ("supplier_id", "product_id", "currency", "unit_of_measure"))
        key = tuple(row.get(k) for k in keys)
        if row.get("order_date") and None not in group + key:
            dated[row["order_date"]].append((group, key, allowed is None or allowed[index]))
    seen = defaultdict(set)
    counts = Counter()
    for day in sorted(dated):
        for group, key, eligible in dated[day]:
            counts[len(seen[group]) - int(key in seen[group])] += 1
        for group, key, eligible in dated[day]:
            if eligible:
                seen[group].add(key)
    sufficient = sum(n for size, n in counts.items() if size >= minimum)
    return dict(minimum=minimum, prior_counts=dict(sorted(counts.items())),
                unavailable=len(rows) - sum(counts.values()), sufficient=sufficient,
                sufficient_pct=round(100 * sufficient / len(rows), 3))


def profile(batch, minimum=None):
    if minimum is None:
        minimum = load("settings")["min_history"]
    rows = [r.normalized for r in batch.records]
    frame = pd.DataFrame(rows, dtype=object)
    columns = {}
    for name, col in frame.items():
        clean = col.dropna()
        counts = Counter(type(x).__name__ for x in clean)
        info = dict(types=dict(counts), missing=int(col.isna().sum()),
                    unique=int(clean.nunique()))
        if counts and set(counts) <= {"Decimal", "int"}:
            try:
                info.update(min=str(min(clean)), max=str(max(clean)),
                            mean=str(sum(clean, Decimal(0)) / len(clean)))
            except DecimalException:
                info["summary_error"] = "decimal range exceeded"
        columns[name] = info
    dates = frame.order_date.dropna()
    pairs = frame.groupby(["supplier_id", "product_id"]).size()
    distributions = {k: frame[k].value_counts().to_dict()
                     for k in ("supplier_id", "product_id", "currency", "unit_of_measure")}
    return dict(records=len(rows), column_count=len(columns), columns=columns,
                dates=[str(min(dates)), str(max(dates))] if len(dates) else [],
                distributions=distributions,
                pairs=[[s, p, int(n)] for (s, p), n in pairs.items()],
                pair_sizes=dict(Counter(map(int, pairs))),
                history=history(rows, batch.metadata["business_key"], minimum))
