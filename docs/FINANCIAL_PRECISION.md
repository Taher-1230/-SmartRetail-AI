# SmartRetail — Monetary Precision & Tax/Costing Accounting Specification

SmartRetail calculates amounts in Python `Decimal` and stores them using scaled integers in SQLite and `NUMERIC` in PostgreSQL. The shared types are in `backend/app/utils/money.py`.

---

## 1. Dual-Dialect Minor-Unit Storage Types

Binary floating-point numbers (`float`) are **strictly rejected** at all financial persistence boundaries (`to_exact_decimal` raises `TypeError` on `float` inputs and enforces bounded range `±999,999,999.99`).

| SQLAlchemy `TypeDecorator` | PostgreSQL Column Type | SQLite Column Type & Storage Scale | Allowed SQLite `typeof()` |
| --- | --- | --- | --- |
| `ExactMoney` | `NUMERIC(12, 2)` | `INTEGER` in **paise** (`rupees × 100`, `ROUND_HALF_UP`) | `'integer'` |
| `ExactWacCost` | `NUMERIC(14, 4)` | `INTEGER` in **1/100th paise** (`rupees × 10,000`, `ROUND_HALF_UP`) | `'integer'` |
| `ExactRate` | `NUMERIC(5, 2)` | `INTEGER` in **basis points** (`percent × 100`, `ROUND_HALF_UP`) | `'integer'` |

### SQL Aggregate Parity Helpers
SQL aggregates need the stored units before conversion.

- `raw_money_expr(expr, dialect_name)` strips SQLAlchemy result scaling for SQLite so SQL works with the raw integer units.
- `raw_sum_money(expr, dialect_name)` sums the raw units. `sum_money_to_decimal(dialect_name, raw_value, scale=…)` converts the result once using `Decimal` and the applicable scale.

---

## 2. Weighted Average Cost (WAC) Policy

Defined and verified in `backend/app/services/purchase_service.py` and `backend/app/models/product.py`:

- **4-Decimal Sub-Paise Storage (`purchase_price_exact`):**
  - Stored with `ExactWacCost` (`4` decimal places in ₹ / `INTEGER × 10,000` on SQLite) so fractional per-unit costs across batch purchases do not drift from 2-decimal rounding.
  - Display field `purchase_price` (`ExactMoney`) reflects `ROUND_HALF_UP` to 2 decimal places (`0.01`).
- **Acquisition Basis:**
  - WAC is calculated from the **pre-tax unit acquisition cost** (`unit_purchase_cost`, GST excluded).
  - Formula on Purchase Receipt confirmation:
    $$\text{new\_wac} = \frac{\text{existing\_stock} \times \text{existing\_purchase\_price\_exact} + \text{received\_qty} \times \text{unit\_purchase\_cost}}{\text{existing\_stock} + \text{received\_qty}}$$
- **Margin Guardrail (`409 BELOW_COST_SELLING`):**
  - Confirming a purchase receipt whose resulting WAC exceeds the product's `selling_price` raises HTTP `409 BELOW_COST_SELLING` cleanly inside the write transaction unless selling price is updated appropriately.

---

## 3. Proportional Discount Allocation, Tax & Returns

- **Proportional Discount Allocation (`sale_service.py`):** Extra invoice-level discounts (`AMOUNT` or `PERCENT`) are distributed proportionally across line items using `Decimal` arithmetic with exact remainder penny assignment on the final item so sum of line totals equals invoice `total_amount` to the exact paise (`0.01`).
- **Tax Modes:**
  - Unregistered shop (`is_gst_registered = false`): issues `RETAIL_BILL` with `tax_amount = 0.00`.
  - Registered shop (`is_gst_registered = true`): issues `TAX_INVOICE` supporting per-product `tax_rate` (`0%`–`28%`), `EXCLUSIVE` vs `INCLUSIVE` pricing, and `INTRA_STATE` (`CGST + SGST`) vs `INTER_STATE` (`IGST`).
- **Returns & Profit Reversal (`return_service.py`):**
  - Validates remaining returnable quantity per `sale_item_id` under `BEGIN IMMEDIATE` (SQLite) or `FOR UPDATE` (PG).
  - Enforces **cumulative refund invariant**: cumulative refunded amount across all returns on an invoice can never exceed `sale.total_amount`.
  - Separates `RESELLABLE` returns (increments `stock_quantity`) from `DAMAGED` returns (zero sellable stock change, recorded as `RETURN_DAMAGED` movement).
  - Computes exact `profit_reversal` and nets returned revenue/profit cleanly in `dashboard_service.py` and `insights_service.py`.

---

## Day 6 journal and costing

Each posted debit and credit share the exact same positive paise amount. The journal separates tender, receivable, payable, advance, GST, revenue, COGS and expense accounts. Reversals use the original amount and exchange the debit and credit accounts. Financial reports scale integer sums once and compare equivalent PostgreSQL `NUMERIC` values.

New sales snapshot four-decimal unit cost and the rounded line COGS. Partial returns use cumulative proportional calculation to allocate the original paise remainder. Resellable returns blend their original unit cost into current inventory WAC. Purchase valuation differences after WAC rounding use the cost rounding account. Inventory valuation sums current four-decimal unit costs times physical quantities and rounds the result to paise.

Quotation prices, tax and discounts are preserved when converting an order. The conversion uses the actual inventory cost at fulfillment. Customer advances remain liabilities until applied or refunded, and the invoice stores the applied amount.

## 4. Travel Bag regression and historical parity result

The checked-in SQLite test purchases 20 bags at ₹1,000, sells 3 at ₹1,500, and accepts one resellable return. The earlier Day 5 report recorded the same results on temporary PostgreSQL. The current review reran the SQLite case.
- **Net Revenue:** `₹3000.00`
- **Gross Profit:** `₹1000.00`
- **Remaining Stock:** `18 units`
- **Inventory Cost Valuation:** `₹18000.00`
