"""Forward-only, source-scoped reference index."""
from collections import defaultdict
from dataclasses import dataclass

from .statistics import number


@dataclass(frozen=True)
class Entry:
    day: int
    key: tuple
    supplier: str
    product: str
    price: object
    quantity: object
    delivery: object
    available: int


class History:
    def __init__(self, config):
        self.config = config
        self.index = defaultdict(list)
        self.revoked = {}
        self.last = 0

    @staticmethod
    def groups(outcome):
        r = outcome.record.normalized
        scope = outcome.scope[:2]
        s, p = r["supplier_id"], r["product_id"]
        base = (*scope, r["currency"], r["unit_of_measure"])
        return {"exact": (*base, s, p), "product": (*base, None, p),
                "supplier": (*base, s, None),
                "supplier_identity": (*scope, "supplier", s),
                "product_identity": (*scope, "product", p)}

    def admit(self, outcome, status, reviewed=False):
        c = self.config
        r = outcome.record.normalized
        day = r.get("order_date")
        if not day or not outcome.eligible or (outcome.status == "warning" and not c["allow_warnings"]):
            return False
        if c["freeze_after"] and day.toordinal() + max(0, r.get("delivery_days") or 0) > c["freeze_after"].toordinal():
            return False
        if c["reference"] == "reviewed" and not reviewed:
            return False
        if status not in ("normal", "insufficient_history") and not reviewed:
            return False
        if day.toordinal() < self.last:
            raise ValueError("Reference admissions must be chronological")
        self.last = day.toordinal()
        item = Entry(self.last, outcome.scope, r["supplier_id"], r["product_id"],
                     number(r["unit_price"]), number(r["quantity"]), number(r.get("delivery_days")),
                     self.last + max(0, r.get("delivery_days") or 0))
        for key in self.groups(outcome).values():
            self.index[key].append(item)
        return True

    def known(self, key, day, days):
        for item in reversed(self.index.get(key, ())):
            if item.day < day-days:
                break
            if item.available < day <= self.revoked.get(item.key, day):
                return True
        return False

    def get(self, key, day, days):
        found = []
        for item in reversed(self.index.get(key, ())):
            if item.day < day-days:
                break
            if item.available < day <= self.revoked.get(item.key, day):
                found.append(item)
        return found

    def select(self, o, feature):
        c = self.config
        row = o.record.normalized
        day = row["order_date"].toordinal()
        groups = self.groups(o)
        delivery = feature == "delivery_days"
        levels = ["exact"]
        if delivery:
            levels.append("supplier")
        elif c["product_fallback"]:
            levels.append("product")
        attempts = {}
        for level in levels:
            entries = self.get(groups[level], day, c["features"][feature]["days"])
            if delivery:
                # Assume delivery becomes observable at the end of its delivery day.
                values = [x.delivery for x in entries if x.delivery is not None
                          and x.day + x.delivery < day]
            elif feature == "unit_price":
                values = [x.price for x in entries if x.price is not None]
                band = c["quantity_band"]
                if band is not None:
                    subset = [x.price for x in entries if x.price is not None and x.quantity is not None
                              and (x.quantity >= band) == (row["quantity"] >= band)]
                    attempts[level+"_band"] = len(subset)
                    if len(subset) >= c["minimum"]:
                        return level, subset, attempts, True
            else:
                values = [x.quantity for x in entries if x.quantity is not None]
            attempts[level] = len(values)
            if len(values) >= c["minimum"]:
                break
        return level, values, attempts, False
