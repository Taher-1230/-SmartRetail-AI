# SmartRetail AI — Relational Database Schema (Day 2)

**Database Engine:** PostgreSQL (Supabase Session Pooler, SSL required)  
**ORM & Migrations:** SQLAlchemy 2.x + Alembic (`backend/alembic/versions/0001_initial_schema.py`)  
**Monetary Precision:** Fixed-precision `NUMERIC(12, 2)` (`Decimal`) on every monetary column — no floating-point columns are used for prices, discounts, taxes, costs, or profits.

---

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
    USERS ||--o{ SALES : "processes (cashier_id)"
    USERS ||--o{ STOCK_MOVEMENTS : "records (actor_id)"
    CATEGORIES ||--o{ PRODUCTS : "classifies (category_id)"
    PRODUCTS ||--o{ SALE_ITEMS : "referenced_in (product_id)"
    PRODUCTS ||--o{ STOCK_MOVEMENTS : "tracked_in (product_id)"
    SALES ||--|{ SALE_ITEMS : "contains (sale_id)"
    SALES ||--o{ STOCK_MOVEMENTS : "triggers (sale_id)"

    USERS {
        uuid id PK
        string name
        string email UK
        string password_hash
        string role "admin | employee"
        boolean is_active
        boolean is_demo
        timestamptz created_at
        timestamptz updated_at
    }

    CATEGORIES {
        uuid id PK
        string name UK
        string description
        timestamptz created_at
    }

    PRODUCTS {
        uuid id PK
        string name
        string sku UK
        string barcode UK
        uuid category_id FK
        string brand
        string colour
        string size
        numeric purchase_price
        numeric selling_price
        int stock_quantity
        int reorder_threshold
        boolean is_active
        boolean is_demo
        timestamptz created_at
        timestamptz updated_at
    }

    SALES {
        uuid id PK
        string invoice_number UK
        string idempotency_key UK
        uuid cashier_id FK
        string customer_name
        string customer_phone
        string payment_method "Cash | UPI | Card"
        numeric subtotal
        numeric discount_total
        numeric tax_amount
        numeric total_amount
        numeric gross_profit
        boolean is_demo
        timestamptz created_at
    }

    SALE_ITEMS {
        uuid id PK
        uuid sale_id FK
        uuid product_id FK
        string product_name_snapshot
        string sku_snapshot
        string category_name_snapshot
        int quantity
        numeric unit_purchase_cost
        numeric unit_selling_price
        numeric discount_amount
        numeric line_total
    }

    STOCK_MOVEMENTS {
        uuid id PK
        uuid product_id FK
        uuid actor_id FK
        uuid sale_id FK
        string movement_type "RESTOCK | ADJUSTMENT | SALE | INITIAL_SEED"
        int previous_quantity
        int quantity_change
        int new_quantity
        string reason
        boolean is_demo
        timestamptz created_at
    }
```

---

## 2. Table Specifications & Constraints

### `users`
| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | `UUID` | `PRIMARY KEY` | Generated via `uuid4` |
| `name` | `VARCHAR(120)` | `NOT NULL` | Display name |
| `email` | `VARCHAR(255)` | `UNIQUE, NOT NULL, INDEX` | Normalized lowercase |
| `password_hash` | `VARCHAR(255)` | `NOT NULL` | Argon2 hash (`argon2-cffi`) |
| `role` | `VARCHAR(32)` | `NOT NULL, CHECK (role IN ('admin', 'employee'))` | RBAC role |
| `is_active` | `BOOLEAN` | `NOT NULL, DEFAULT TRUE` | Account status |
| `is_demo` | `BOOLEAN` | `NOT NULL, DEFAULT FALSE` | Demo flag |
| `created_at` / `updated_at` | `TIMESTAMPTZ` | `NOT NULL` | UTC timestamps |

### `categories`
| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | `UUID` | `PRIMARY KEY` | |
| `name` | `VARCHAR(100)` | `UNIQUE, NOT NULL, INDEX` | e.g., `Travelling Bags` |
| `description` | `VARCHAR(255)` | `NULL` | Optional notes |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL` | UTC timestamp |

### `products`
| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | `UUID` | `PRIMARY KEY` | |
| `name` | `VARCHAR(200)` | `NOT NULL, INDEX` | Product display title |
| `sku` | `VARCHAR(64)` | `UNIQUE, NOT NULL, INDEX` | Normalized uppercase |
| `barcode` | `VARCHAR(64)` | `UNIQUE, NOT NULL, INDEX` | Numeric EAN/barcode |
| `category_id` | `UUID` | `FK -> categories.id (ON DELETE RESTRICT), INDEX` | Normalized category link |
| `brand`, `colour`, `size` | `VARCHAR` | `NOT NULL` | Variant attributes |
| `purchase_price` | `NUMERIC(12, 2)` | `NOT NULL, CHECK (purchase_price > 0)` | Current unit cost |
| `selling_price` | `NUMERIC(12, 2)` | `NOT NULL, CHECK (selling_price >= purchase_price)` | Current unit retail price |
| `stock_quantity` | `INTEGER` | `NOT NULL, CHECK (stock_quantity >= 0)` | Database-level negative-stock guard |
| `reorder_threshold` | `INTEGER` | `NOT NULL, CHECK (reorder_threshold >= 0)` | Low-stock alert trigger |
| `is_active` | `BOOLEAN` | `NOT NULL, INDEX` | Soft deletion flag (`FALSE` hides from POS while preserving `sale_items` FKs) |
| `is_demo` | `BOOLEAN` | `NOT NULL` | Identifies seeded demo SKUs |

### `sales`
| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | `UUID` | `PRIMARY KEY` | |
| `invoice_number` | `VARCHAR(40)` | `UNIQUE, NOT NULL, INDEX` | `INV-YYYYMMDD-NNNN` |
| `idempotency_key` | `VARCHAR(128)` | `UNIQUE, NULL, INDEX` | Prevents duplicate checkout commits |
| `cashier_id` | `UUID` | `FK -> users.id (ON DELETE RESTRICT), INDEX` | Authenticated cashier |
| `customer_name` / `customer_phone` | `VARCHAR` | `customer_name NOT NULL` | Optional customer info |
| `payment_method` | `VARCHAR(20)` | `NOT NULL, CHECK (payment_method IN ('Cash', 'UPI', 'Card'))` | Recorded tender mode |
| `subtotal`, `discount_total`, `tax_amount`, `total_amount` | `NUMERIC(12, 2)` | `NOT NULL, CHECK (>= 0)` | Server-computed invoice figures |
| `gross_profit` | `NUMERIC(12, 2)` | `NOT NULL` | Net pre-tax revenue minus historical item purchase costs |
| `is_demo` | `BOOLEAN` | `NOT NULL` | Demo transaction marker |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, INDEX` | Sale timestamp |

### `sale_items`
| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | `UUID` | `PRIMARY KEY` | |
| `sale_id` | `UUID` | `FK -> sales.id (ON DELETE CASCADE), INDEX` | Parent invoice |
| `product_id` | `UUID` | `FK -> products.id (ON DELETE RESTRICT), INDEX` | Sold product |
| `product_name_snapshot`, `sku_snapshot`, `category_name_snapshot` | `VARCHAR` | `NOT NULL` | Preserved even if product is renamed/recategorized |
| `quantity` | `INTEGER` | `NOT NULL, CHECK (quantity > 0)` | Units sold |
| `unit_purchase_cost` | `NUMERIC(12, 2)` | `NOT NULL, CHECK (unit_purchase_cost > 0)` | Cost snapshot at sale time |
| `unit_selling_price` | `NUMERIC(12, 2)` | `NOT NULL, CHECK (unit_selling_price > 0)` | Selling price snapshot at sale time |
| `discount_amount`, `line_total` | `NUMERIC(12, 2)` | `NOT NULL, CHECK (>= 0)` | Computed line totals |

### `stock_movements`
| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | `UUID` | `PRIMARY KEY` | |
| `product_id` | `UUID` | `FK -> products.id (ON DELETE RESTRICT), INDEX` | Adjusted SKU |
| `actor_id` | `UUID` | `FK -> users.id (ON DELETE RESTRICT), INDEX` | User responsible |
| `sale_id` | `UUID` | `FK -> sales.id (ON DELETE SET NULL), NULL` | Linked invoice for `SALE` movements |
| `movement_type` | `VARCHAR(32)` | `NOT NULL, CHECK (IN ('RESTOCK', 'ADJUSTMENT', 'SALE', 'INITIAL_SEED'))` | Audit category |
| `previous_quantity`, `new_quantity` | `INTEGER` | `NOT NULL, CHECK (>= 0)` | Before/after stock |
| `quantity_change` | `INTEGER` | `NOT NULL, CHECK (quantity_change != 0)` | Signed delta |
| `reason` | `VARCHAR(255)` | `NOT NULL` | Human-readable audit note |

---

## 3. Why Soft Deletion & Historical Snapshots Matter
- **`ON DELETE RESTRICT` + `is_active = False`**: A product referenced by past `sale_items` or `stock_movements` cannot be physically deleted without breaking financial auditability. Setting `is_active = False` removes it from POS checkout while keeping all historical invoices valid.
- **Cost/Price Snapshots**: Updating a supplier cost or retail price in `products` later never retroactively distorts historical revenue or gross profit on past `sales`.
