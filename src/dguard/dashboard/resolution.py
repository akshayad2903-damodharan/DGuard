"""Explicit, batch-local completion of missing columns. Never edit Bronze rows."""

from ..bronze import build
from ..normalization import normalize
from ..schema_mapping import load, map_columns

LINE = "line_item_id"
UNIT = "unit_of_measure"
PO = "purchase_order_id"


class InvalidMapping(ValueError):
    def __init__(self, errors):
        self.errors = list(dict.fromkeys(errors))
        super().__init__(" ".join(self.errors))


def unique_orders(rows, mapping, schema):
    source = next((h for h,k in mapping.columns.items() if k==PO),None)
    if source is None:
        return False
    ids = []
    for row in rows:
        values, issues = normalize({source:row.get(source)},mapping,schema)
        if PO in issues:
            return False
        ids.append(values[PO])
    return bool(ids) and len(set(ids))==len(rows)


def prepare(parsed, scope, explicit, defaults, single=False, products=None):
    data,ext,headers,rows,title = parsed
    schema = load("schema")
    defaults = {k:v.strip().upper() for k,v in defaults.items()}
    schema["defaults"].update(defaults)
    supported = load("rules")["rules"]["SUPPORTED"]["parameters"]
    mapping = map_columns(headers,schema,explicit)
    present = set(mapping.columns.values())
    errors = []
    if len(scope)!=2 or not all(v.strip() for v in scope):
        errors.append("Enter both Organization and Dataset to identify the owner and source.")
    if set(defaults) & present:
        errors.append("Defaults apply only to absent columns. Clear the default or correct the mapping.")
    if UNIT in defaults and defaults[UNIT] not in supported["units"]:
        errors.append("Enter a supported unit code or supply a unit for each product.")
    if "currency" in defaults and defaults["currency"] not in supported["precision"]:
        errors.append("Enter a supported currency code.")
    if single and (LINE in present or not unique_orders(rows,mapping,schema)):
        errors.append("Line 1 requires an absent line column and unique, nonblank order IDs.")
    if products is not None and (UNIT in present or UNIT in defaults):
        errors.append("Use only one unit source. Clear the default or the product mapping.")
    generated = ({LINE} if single else set()) | ({UNIT} if products is not None else set())
    if generated:
        # Validate the complete schema with the proposed fields, then retain
        # only source headers in the mapping used to build Bronze.
        mapping = map_columns([*headers,*sorted(generated)],schema,explicit)
        for name in generated:
            mapping.columns.pop(name,None)
    errors.extend(mapping.errors)
    if errors:
        raise InvalidMapping(errors)

    batch = build(data,"orders"+ext,*scope,title,rows,mapping,schema)
    provenance = {"mapped_headers": mapping.columns, "confirmed_defaults": defaults,
                  "generated": {}, "product_units": {}}
    if products is not None:
        ids = {r.normalized.get("product_id") for r in batch.records}
        if not ids or None in ids or ids != set(products):
            raise InvalidMapping(["Provide exactly one unit for every nonblank product ID in this file."])
        if not all(isinstance(v,str) and v.strip().upper() in supported["units"] for v in products.values()):
            raise InvalidMapping(["Every product needs a supported unit code."])
        provenance["product_units"] = {k:v.strip().upper() for k,v in products.items()}
        for record in batch.records:
            record.normalized[UNIT] = provenance["product_units"][record.normalized["product_id"]]
    if single:
        provenance["generated"][LINE] = {"value":"1","confirmed_single_line":True,"unique_orders":len(rows)}
        for record in batch.records:
            record.normalized[LINE] = "1"
    batch.metadata["intake"] = provenance
    return batch
