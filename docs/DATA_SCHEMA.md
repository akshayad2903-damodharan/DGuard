# Procurement data contract

Use UTF-8 CSV with unique headers, XLSX with a header row (first sheet by default),
or a JSON array of flat objects. Preserve leading zeros by supplying identifier
strings, including in Excel. Use ISO dates and plain decimal quantities and prices.

| Required field | Recognized alternatives |
|---|---|
| purchase_order_id | po_id |
| line_item_id | canonical name |
| supplier_id | vendor_id, vendor_code, supplier_code |
| product_id | item_code, item_id, product_code |
| order_date | canonical name |
| quantity | order_qty, units |
| unit_price | price_per_unit, item_cost |
| total_amount | canonical name |

currency and unit_of_measure (uom) are required unless the trusted schema supplies
contractual defaults. Never infer them from unfamiliar rows. Gross total_amount =
quantity times unit_price. Optional discount_amount and tax_amount are separate.
Optional fields also include product_category, department, warehouse, region and
delivery_days. A purchase order and line identify a business key within scope.

Explicit --mapping uses a JSON object such as {"partner":"supplier_id"}. Use
original header spelling on the left. Missing or ambiguous mappings reject the batch.
Extra raw values remain in protected Bronze. Quotes, encodings and spreadsheet display
formatting are not preserved as original file bytes. Retain the original file privately.
History comparisons require compatible currencies and units. No implicit conversion.

~~~json
[{"po_id":"PO12","line_item_id":"01","vendor_code":"S1","item_code":"P7","order_date":"2025-02-01","units":3,"item_cost":5,"total_amount":15,"currency":"USD","uom":"EA"}]
~~~
