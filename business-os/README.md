# Business OS

Small-business back office as one consolidated app: GST invoicing, inventory
reorder forecasting, a plain-English BI query layer, and a storefront
generator, all sharing one SQLite database (`core/db.py`).

| Module | Entry point | What it does |
|---|---|---|
| Invoicing | `run_invoice.py` | GST-split invoices (CGST+SGST intra-state, IGST inter-state), sequential numbering, auto stock decrement |
| Inventory forecasting | `run_reorder.py` | Reorder point, safety stock and suggested order qty from demand history |
| BI query layer | `run_bi.py` | Answers plain-English questions ("total revenue", "top 5 customers", "low stock products") against the DB |
| Storefront builder | `run_storefront.py` | Generates a static HTML shop page with a payment link per product |

Only pure-Python/stdlib dependencies (sqlite3) — no external services required
to run any of it.

## Usage

```bash
pip install -r requirements.txt
python seed.py                                    # creates business.db with sample data

python run_invoice.py --customer-id 1 --items 1:5,2:2
python run_reorder.py --product-id 3 --lead-time-days 7
python run_bi.py "total revenue"
python run_bi.py "which products are low on stock?"
python run_storefront.py --shop-name "Aarav Electronics" --out storefront.html
```

## Notes on scope

- **GST filing / e-invoice IRN**: real e-invoicing requires a paid GSP
  (ClearTax, NIC IRP, etc.) integration over HTTP — `invoicing/service.py`
  computes and stores the tax-compliant invoice; wiring an IRN call in is a
  clearly marked extension point, not implemented here (no credentials to
  test against).
- **Payment links**: `storefront/generator.py` builds a URL per product from
  a template; point `--payment-link-template` (in code) at real Razorpay/
  Stripe payment links to make "Buy now" functional.

## Tests

```bash
pytest tests/ -v
```
