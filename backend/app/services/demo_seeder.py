"""Isolated fictional dataset seeder strictly scoped to smartretail_demo.db."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (
    Category,
    Product,
    Purchase,
    PurchaseItem,
    Sale,
    SaleItem,
    StockMovement,
    StoreSetting,
    Supplier,
    User,
)
from app.utils.app_paths import AppDataPaths, write_db_state
from app.utils.money import q2, q4
from app.utils.security import generate_recovery_code, hash_password, hash_recovery_code

DEMO_ADMIN_EMAIL = "demo-admin@smartretail.example"
DEMO_ADMIN_PASS = "DemoAdmin!2026"
DEMO_CASHIER_EMAIL = "demo-cashier@smartretail.example"
DEMO_CASHIER_PASS = "DemoCashier!2026"

DEMO_CATEGORIES = [
    ("Travelling Bags", "Trolleys, suitcases, rucksacks, and travel organizers"),
    ("Handbags", "Totes, slings, satchels, and evening clutches"),
    ("Men's Accessories", "Leather belts, wallets, ties, and card holders"),
    ("Wedding Merchandise", "Bridal potlis, kundan clutches, and shagun envelopes"),
    ("Decorative Products", "Brass urlis, torans, wall hangings, and diyas"),
    ("Festive & Gift Combos", "Curated festive gift hampers and combo packs"),
]

DEMO_PRODUCTS = [
    ("Skyline Hardside Cabin Trolley", "DM-TB-001", "8901425001012", "Travelling Bags", "Skybags", "Midnight Blue", "55 cm", "2450.00", "3699.00", 14, 6, "4202", "12.00"),
    ("Safari Polycarbonate Check-In Suitcase", "DM-TB-002", "8901425001029", "Travelling Bags", "Safari", "Charcoal Black", "75 cm", "3800.00", "5499.00", 4, 6, "4202", "12.00"),
    ("Wildcraft Trailblazer Rucksack", "DM-TB-003", "8901425001036", "Travelling Bags", "Wildcraft", "Olive Green", "55 Litres", "1850.00", "2799.00", 19, 8, "4202", "12.00"),
    ("Lavie Structured Work Tote", "DM-HB-001", "8901425002019", "Handbags", "Lavie", "Tan Brown", "Medium", "1180.00", "1899.00", 22, 8, "4202", "12.00"),
    ("Caprese Quilted Chain Sling Bag", "DM-HB-002", "8901425002026", "Handbags", "Caprese", "Blush Pink", "Compact", "920.00", "1499.00", 5, 8, "4202", "12.00"),
    ("Woodland Reversible Leather Belt", "DM-MA-001", "8901425003016", "Men's Accessories", "Woodland", "Black / Brown", "34-40", "540.00", "899.00", 34, 12, "4203", "18.00"),
    ("Titan Classic Bi-Fold Leather Wallet", "DM-MA-002", "8901425003023", "Men's Accessories", "Titan", "Espresso", "Standard", "620.00", "1099.00", 26, 10, "4202", "18.00"),
    ("Bridal Zardozi Embroidered Potli", "DM-WM-001", "8901425004013", "Wedding Merchandise", "Vastra Kala", "Crimson Red", "Medium", "480.00", "899.00", 25, 10, "4202", "12.00"),
    ("Designer Dulhan Kundan Clutch", "DM-WM-002", "8901425004020", "Wedding Merchandise", "Vastra Kala", "Antique Gold", "Standard", "760.00", "1349.00", 4, 8, "4202", "12.00"),
    ("Hammered Brass Urli Bowl", "DM-DP-001", "8901425005010", "Decorative Products", "Moradabad Craft", "Brass", "12 Inch", "740.00", "1299.00", 16, 6, "7418", "12.00"),
    ("Handcrafted Marigold & Pearl Toran", "DM-DP-002", "8901425005027", "Decorative Products", "Utsav Decor", "Saffron", "36 Inch", "220.00", "449.00", 36, 12, "6702", "12.00"),
    ("Executive Men Gift Box", "DM-FG-001", "8901425006017", "Festive & Gift Combos", "Titan", "Dark Brown", "Gift Box", "1090.00", "1849.00", 15, 6, "4202", "18.00"),
]


def seed_isolated_demo_database(
    db: Session,
    *,
    paths: AppDataPaths | None = None,
    allow_test_override: bool = False,
) -> None:
    """Populate fictional sample data strictly inside demo DB; refuses if active_env != 'demo'."""
    settings = get_settings()
    if not allow_test_override and settings.active_env != "demo":
        raise RuntimeError(
            "Security violation: refusing to seed fictional demo records outside isolated demo mode."
        )

    existing_admin = db.scalar(select(User.id).where(User.role == "admin").limit(1))
    if existing_admin is not None:
        return

    now = datetime.now(timezone.utc)
    demo_admin = User(
        name="Demo Owner",
        email=DEMO_ADMIN_EMAIL,
        password_hash=hash_password(DEMO_ADMIN_PASS),
        role="admin",
        is_active=True,
        is_demo=True,
        token_version=1,
        recovery_code_hash=hash_recovery_code(generate_recovery_code()),
        recovery_code_generated_at=now,
    )
    demo_cashier = User(
        name="Demo Cashier",
        email=DEMO_CASHIER_EMAIL,
        password_hash=hash_password(DEMO_CASHIER_PASS),
        role="employee",
        is_active=True,
        is_demo=True,
        token_version=1,
    )
    db.add_all([demo_admin, demo_cashier])
    db.flush()

    store = db.scalar(select(StoreSetting).where(StoreSetting.singleton_key == 1))
    if store is None:
        store = StoreSetting(singleton_key=1, db_instance_id=uuid.uuid4())
        db.add(store)

    store.setup_completed = True
    store.setup_mode = "DEMO"
    store.store_name = "Janta Creation (Demo Store)"
    store.owner_name = "Demo Proprietor"
    store.address = "Sample Market Road (Demo Only)"
    store.city_state_pin = "Demo City 400001"
    store.state_name = "Maharashtra"
    store.phone = "9000000000"
    store.email = DEMO_ADMIN_EMAIL
    store.is_gst_registered = False
    store.gstin = None
    store.store_state_code = "27"
    store.invoice_prefix = "DM"
    store.invoice_footer = "Demo Mode Receipt — Fictional Sample Data Only"
    store.return_policy = "Demo sample policy (non-binding)"
    store.updated_by_id = demo_admin.id

    cat_map: dict[str, Category] = {}
    for name, desc in DEMO_CATEGORIES:
        cat = Category(name=name, description=desc)
        db.add(cat)
        cat_map[name] = cat
    db.flush()

    prods: list[Product] = []
    for name, sku, barcode, cname, brand, colour, size, pp, sp, stock, thresh, hsn, rate in DEMO_PRODUCTS:
        pp_dec = Decimal(pp)
        prod = Product(
            name=name,
            sku=sku,
            barcode=barcode,
            barcode_source="INTERNAL",
            category_id=cat_map[cname].id,
            brand=brand,
            colour=colour,
            size=size,
            hsn_code=hsn,
            tax_rate=Decimal(rate),
            purchase_price=pp_dec,
            purchase_price_exact=q4(pp_dec),
            selling_price=Decimal(sp),
            stock_quantity=stock,
            reorder_threshold=thresh,
            is_active=True,
            is_demo=True,
        )
        db.add(prod)
        prods.append(prod)
    db.flush()

    sup = Supplier(
        name="Demo Bags Wholesaler",
        contact_person="Rakesh Sharma (Demo)",
        phone="9000000001",
        email="supplier@demo.local",
        address="Wholesale Market (Demo)",
        is_active=True,
    )
    db.add(sup)
    db.flush()

    first_prod = prods[0]
    po = Purchase(
        purchase_ref=f"PUR-{now.strftime('%Y%m%d')}-0001",
        supplier_id=sup.id,
        supplier_invoice_number="DEMO-PO-001",
        purchase_date=date.today(),
        status="CONFIRMED",
        subtotal=q2(first_prod.purchase_price * 5),
        tax_amount=Decimal("0.00"),
        total_amount=q2(first_prod.purchase_price * 5),
        notes="Sample demo purchase receipt",
        created_by_id=demo_admin.id,
        confirmed_by_id=demo_admin.id,
        confirmed_at=now - timedelta(days=5),
        items=[
            PurchaseItem(
                product_id=first_prod.id,
                quantity_received=5,
                unit_purchase_cost=first_prod.purchase_price,
                tax_rate=Decimal("0.00"),
                tax_amount=Decimal("0.00"),
                line_total=q2(first_prod.purchase_price * 5),
            )
        ],
    )
    db.add(po)

    # Seed 15 realistic demo sales over past 20 days so charts & Business Insights are populated cleanly
    payment_cycle = ["Cash", "UPI", "Card"]
    for idx in range(15):
        p = prods[idx % len(prods)]
        qty = 1 + (idx % 2)
        created = now - timedelta(days=19 - idx, hours=(idx % 6))
        line_total = q2(p.selling_price * qty)
        cost_total = q2(p.purchase_price * qty)
        sale = Sale(
            invoice_number=f"DM-{created.strftime('%Y%m%d')}-{idx + 1:04d}",
            cashier_id=demo_cashier.id if idx % 2 else demo_admin.id,
            customer_name=f"Demo Customer {idx + 1}",
            payment_method=payment_cycle[idx % 3],
            bill_type="RETAIL_BILL",
            discount_mode="AMOUNT",
            extra_discount_input=Decimal("0.00"),
            subtotal=line_total,
            discount_total=Decimal("0.00"),
            taxable_amount=line_total,
            tax_amount=Decimal("0.00"),
            cgst_amount=Decimal("0.00"),
            sgst_amount=Decimal("0.00"),
            igst_amount=Decimal("0.00"),
            tax_supply_type="INTRA_STATE",
            tax_pricing_mode_snapshot="EXCLUSIVE",
            total_amount=line_total,
            gross_profit=line_total - cost_total,
            store_name_snapshot=store.store_name,
            store_gst_registered_snapshot=False,
            currency_symbol_snapshot="₹",
            is_demo=True,
            created_at=created,
            items=[
                SaleItem(
                    product_id=p.id,
                    product_name_snapshot=p.name,
                    sku_snapshot=p.sku,
                    barcode_snapshot=p.barcode,
                    category_name_snapshot=cat_map[DEMO_PRODUCTS[idx % len(prods)][3]].name,
                    hsn_code_snapshot=p.hsn_code,
                    quantity=qty,
                    unit_purchase_cost=p.purchase_price,
                    unit_selling_price=p.selling_price,
                    discount_amount=Decimal("0.00"),
                    extra_discount_allocated=Decimal("0.00"),
                    tax_rate_snapshot=Decimal("0.00"),
                    tax_mode_snapshot="EXCLUSIVE",
                    taxable_value=line_total,
                    tax_amount=Decimal("0.00"),
                    cgst_amount=Decimal("0.00"),
                    sgst_amount=Decimal("0.00"),
                    igst_amount=Decimal("0.00"),
                    line_total=line_total,
                )
            ],
        )
        db.add(sale)
        db.flush()
        db.add(
            StockMovement(
                product_id=p.id,
                actor_id=demo_admin.id,
                sale_id=sale.id,
                movement_type="SALE",
                previous_quantity=p.stock_quantity + qty,
                quantity_change=-qty,
                new_quantity=p.stock_quantity,
                reason=f"Demo sale {sale.invoice_number}",
                is_demo=True,
                created_at=created,
            )
        )

    db.commit()
    if paths is not None:
        from app.services.sqlite_ledger import EXPECTED_HEAD_REVISION

        write_db_state(
            paths,
            initialized=True,
            schema_version=EXPECTED_HEAD_REVISION,
            db_instance_id=str(store.db_instance_id),
            mode="demo",
        )
