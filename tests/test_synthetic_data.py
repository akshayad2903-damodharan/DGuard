from collections import Counter
from decimal import Decimal

from dguard.synthetic_data import generate, ERRORS, CONTEXT


def test_reproducible():
    options = dict(transactions=120, suppliers=10, products=20, months=3)
    assert generate(**options) == generate(**options)
    assert generate(**options, seed=3) != generate(**options)


def test_experiment():
    rows, labels = generate(transactions=3000, months=12, suppliers=16, products=32, rate=.15)
    assert len(rows) == len(labels) == 3000
    assert sum(l["category"] != "legitimate" for l in labels) == 450
    assert set(t for l in labels for t in l["types"]) == set(ERRORS + CONTEXT)
    assert {"seasonal", "bulk", "price_change", "new_supplier", "new_product"} <= {
        t for l in labels if l["legitimate_novelty"] for t in l["events"]}
    seen, dates, partitions = {}, {}, []
    train = [r for r, l in zip(rows, labels) if l["split"] == "train"]
    pairs = Counter((r["supplier_id"], r["product_id"]) for r in train)
    assert min(pairs.values()) < 20 <= max(pairs.values())
    for r, label in zip(rows, labels, strict=True):
        assert r.keys().isdisjoint(label)
        split = label["split"]
        partitions.append(["train", "validation", "test"].index(split))
        assert dates.setdefault(label["generated_date"], split) == split
        key = (r["purchase_order_id"], r["line_item_id"])
        if "conflicting_key" in label["types"]:
            assert seen[key][0] == split and seen[key][1] != r
        seen[key] = split, r
        if "invalid_date" in label["types"]:
            assert r["order_date"] != label["generated_date"]
        if not label["error"]:
            assert Decimal(r["unit_price"]) * r["quantity"] == Decimal(r["total_amount"])
            assert r["supplier_id"] and r["quantity"] > 0
        assert label["error"] == bool(set(label["types"]) & set(ERRORS))
        for field in ("supplier", "product"):
            if f"new_{field}" in label["events"]:
                assert split == "test" and not label["error"]
                assert r[field+"_id"] not in {x[field+"_id"] for x in train}
    assert partitions == sorted(partitions) and set(partitions) == {0, 1, 2}
