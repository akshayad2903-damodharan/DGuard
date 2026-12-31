"""Independent illustrative inputs. No access to benchmark data."""
import csv
from datetime import date, timedelta
from pathlib import Path
from random import Random

FIELDS = "purchase_order_id line_item_id supplier_id product_id order_date quantity unit_price total_amount currency unit_of_measure delivery_days".split()


def write(path, fields, rows):
    with path.open("w", newline="", encoding="utf8") as f:
        out = csv.writer(f)
        out.writerow(fields)
        out.writerows(rows)


def generate(folder, sample=None, *, history_seed=92021, assessment_seed=92022):
    folder.mkdir(parents=True, exist_ok=True)
    pairs = [(f"SUP-{i%4}", f"SKU-{i//4}") for i in range(32)]
    start = date(2025, 10, 1)
    if sample:
        with sample.open(encoding="utf-8-sig") as f:
            domain = {(r["supplier_id"], r["product_id"], r["currency"], r["order_date"]) for r in csv.DictReader(f)}
        pairs = sorted({(s,p) for s,p,c,d in domain})
        start = min(date.fromisoformat(d) for s,p,c,d in domain)
        assert {c for s,p,c,d in domain} == {"INR"}
    def row(i, day, rng, prefix):
        supplier, product = pairs[i % len(pairs)]
        q = rng.randint(10, 35)
        price = 100 + 25 * (i % len(pairs)) + rng.randint(-6, 6)
        return [prefix+str(i),1,supplier,product,day,q,price,q*price,"INR","EA",rng.randint(1,7)]
    rng = Random(history_seed)
    history = [row(i,start-timedelta(days=208-i//25),rng,"HIST-") for i in range(5000)]
    if sample:
        write(folder/"illustrative_sample_history.csv", FIELDS, history)
        return
    write(folder/"dguard_company_historical.csv", FIELDS, history)
    rng = Random(assessment_seed)
    orders = [row(i,start+timedelta(days=i//5),rng,"ORDER-") for i in range(100)]
    labels = ["ordinary"]*100
    for i,r in enumerate(orders):
        if i < 4:
            r[7] += 400
            labels[i] = "total"
        elif i < 7:
            r[5] = r[7] = -1
            labels[i] = "quantity_error"
        elif i < 9:
            r[2] = ""
            labels[i] = "missing"
        elif i < 25:
            labels[i] = "price" if i<15 else "volume" if i<21 else "combination"
            if i<15 or i>=21:
                r[6] *= 5 if i<15 else 1.25
            if i>=15:
                r[5] = 450 if i<21 else 80
            r[7] = r[5]*r[6]
        elif i<29:
            r[5],r[7] = 180,180*r[6]
            labels[i] = "bulk"
        elif i<33:
            r[2 if i<31 else 3] = "NEW-"+str(i)
            labels[i] = "novel"
    orders[98] = orders[96].copy()
    orders[99] = orders[97].copy()
    orders[99][2] = "CONFLICT"
    labels[97] = "conflict"
    labels[98:] = ["replay","conflict"]
    write(folder/"dguard_company_assessment.csv", FIELDS, orders)
    write(folder/"assessment_labels.csv", ["row","scenario"], enumerate(labels,1))
