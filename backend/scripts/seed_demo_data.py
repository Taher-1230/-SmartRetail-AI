"""Idempotent demonstration dataset seeder for SmartRetail AI.

- Inserts the 6 Indian retail categories if missing.
- Inserts 32 demonstration SKUs (is_demo=True) if their SKUs do not already exist.
- Seeds 90 days of internally consistent historical demo sales and stock movements
  ONLY when the sales table is empty, so existing business data is never overwritten.
- Requires at least one existing user (create one first via scripts/create_admin.py).
"""
import random
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from sqlalchemy import func, select

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.database import DatabaseConfigurationError, get_session_factory  # noqa: E402
from app.models.category import Category  # noqa: E402
from app.models.product import Product  # noqa: E402
from app.models.sale import Sale, SaleItem  # noqa: E402
from app.models.stock_movement import StockMovement  # noqa: E402
from app.models.user import User  # noqa: E402

CATEGORIES = [
    ("Travelling Bags", "Trolleys, suitcases, rucksacks, backpacks, and travel organizers"),
    ("Handbags", "Totes, slings, satchels, hobo bags, and evening clutches"),
    ("Men's Accessories", "Leather belts, wallets, ties, sunglasses, and passport holders"),
    ("Wedding Merchandise", "Bridal potlis, kundan clutches, sherwani brooches, shagun envelopes"),
    ("Decorative Products", "Brass urlis, marigold torans, wall hangings, terracotta diyas"),
    ("Festive & Gift Combos", "Curated gift hampers and seasonal combo packs"),
]

SEED_PRODUCTS = [
    # Travelling Bags
    ("Skyline Hardside Cabin Trolley", "SR-TB-001", "8901425001012", "Travelling Bags", "Skybags", "Midnight Blue", "55 cm (Cabin)", "2450.00", "3699.00", 14, 6),
    ("Safari Polycarbonate Check-In Suitcase", "SR-TB-002", "8901425001029", "Travelling Bags", "Safari", "Charcoal Black", "75 cm (Large)", "3800.00", "5499.00", 4, 6),
    ("Wildcraft Trailblazer Rucksack", "SR-TB-003", "8901425001036", "Travelling Bags", "Wildcraft", "Olive Green", "55 Litres", "1850.00", "2799.00", 19, 8),
    ("American Tourister Fizz Laptop Backpack", "SR-TB-004", "8901425001043", "Travelling Bags", "American Tourister", "Slate Grey", "32 Litres", "1120.00", "1799.00", 28, 10),
    ("Aristocrat Weekender Duffel Bag", "SR-TB-005", "8901425001050", "Travelling Bags", "Aristocrat", "Maroon", "45 cm", "890.00", "1399.00", 0, 8),
    ("Voyager 6-Piece Travel Packing Cube Set", "SR-TB-006", "8901425001067", "Travelling Bags", "Aristocrat", "Teal", "Set of 6", "340.00", "599.00", 32, 10),
    # Handbags
    ("Lavie Structured Work Tote", "SR-HB-001", "8901425002019", "Handbags", "Lavie", "Tan Brown", "Medium", "1180.00", "1899.00", 22, 8),
    ("Caprese Quilted Chain Sling Bag", "SR-HB-002", "8901425002026", "Handbags", "Caprese", "Blush Pink", "Compact", "920.00", "1499.00", 5, 8),
    ("Baggit Everyday Hobo Shoulder Bag", "SR-HB-003", "8901425002033", "Handbags", "Baggit", "Ivory Cream", "Large", "1050.00", "1699.00", 17, 7),
    ("Zouk Printed Vegan Office Handbag", "SR-HB-004", "8901425002040", "Handbags", "Zouk", "Ikat Indigo", "Medium", "1290.00", "2099.00", 15, 6),
    ("Hidesign Classic Leather Satchel", "SR-HB-005", "8901425002057", "Handbags", "Hidesign", "Cognac", "Medium", "2650.00", "4199.00", 3, 5),
    ("Caprese Evening Fold-Over Clutch", "SR-HB-006", "8901425002064", "Handbags", "Caprese", "Champagne Gold", "Small", "680.00", "1149.00", 0, 6),
    # Men's Accessories
    ("Woodland Reversible Leather Belt", "SR-MA-001", "8901425003016", "Men's Accessories", "Woodland", "Black / Brown", "34-40 Waist", "540.00", "899.00", 34, 12),
    ("Titan Classic Bi-Fold Leather Wallet", "SR-MA-002", "8901425003023", "Men's Accessories", "Titan", "Espresso Brown", "Standard", "620.00", "1099.00", 26, 10),
    ("Park Avenue Jacquard Silk Tie & Pocket Square", "SR-MA-003", "8901425003030", "Men's Accessories", "Park Avenue", "Royal Navy", "Free Size", "450.00", "799.00", 6, 8),
    ("WildHorn RFID Passport & Card Holder", "SR-MA-004", "8901425003047", "Men's Accessories", "WildHorn", "Tan", "Compact", "360.00", "649.00", 29, 10),
    ("Fastrack Polarised Aviator Sunglasses", "SR-MA-005", "8901425003054", "Men's Accessories", "Fastrack", "Gunmetal Black", "58 mm", "780.00", "1299.00", 11, 8),
    # Wedding Merchandise
    ("Bridal Zardozi Embroidered Potli Bag", "SR-WM-001", "8901425004013", "Wedding Merchandise", "Vastra Kala", "Crimson Red", "Medium", "480.00", "899.00", 25, 10),
    ("Designer Dulhan Kundan Bridal Clutch", "SR-WM-002", "8901425004020", "Wedding Merchandise", "Vastra Kala", "Antique Gold", "Standard", "760.00", "1349.00", 4, 8),
    ("Velvet Sherwani Brooch & Kalgi Set", "SR-WM-003", "8901425004037", "Wedding Merchandise", "Rajwada", "Maroon & Gold", "Free Size", "390.00", "699.00", 18, 8),
    ("Premium Foil Shagun Envelope Pack", "SR-WM-004", "8901425004044", "Wedding Merchandise", "Shubh Milan", "Assorted Pastel", "Pack of 10", "120.00", "249.00", 48, 15),
    ("Royal Groom Pearl Sehra & Mala Set", "SR-WM-005", "8901425004051", "Wedding Merchandise", "Rajwada", "Off-White & Gold", "Free Size", "850.00", "1499.00", 0, 5),
    ("Satin Saree & Trousseau Cover Set", "SR-WM-006", "8901425004068", "Wedding Merchandise", "Shubh Milan", "Rose Pink", "Set of 5", "410.00", "749.00", 21, 8),
    # Decorative Products
    ("Hammered Brass Urli Bowl with Diyas", "SR-DP-001", "8901425005010", "Decorative Products", "Moradabad Craft", "Antique Brass", "12 Inch", "740.00", "1299.00", 16, 6),
    ("Handcrafted Marigold & Pearl Toran", "SR-DP-002", "8901425005027", "Decorative Products", "Utsav Decor", "Saffron & Yellow", "36 Inch Door", "220.00", "449.00", 36, 12),
    ("Rajasthani Mirror-Work Wall Hanging Pair", "SR-DP-003", "8901425005034", "Decorative Products", "Jaipur Artisans", "Multicolour", "24 Inch", "310.00", "599.00", 5, 8),
    ("Handpainted Terracotta Diya Gift Box", "SR-DP-004", "8901425005041", "Decorative Products", "Utsav Decor", "Terracotta & Gold", "Box of 12", "165.00", "349.00", 42, 15),
    ("Moroccan Cutwork Metal Table Lantern", "SR-DP-005", "8901425005058", "Decorative Products", "Moradabad Craft", "Copper Gold", "10 Inch", "430.00", "799.00", 13, 6),
    # Festive & Gift Combos
    ("Executive Men Gift Box (Wallet + Belt)", "SR-FG-001", "8901425006017", "Festive & Gift Combos", "Titan", "Dark Brown", "Gift Box", "1090.00", "1849.00", 15, 6),
    ("Wedding Return Gift Silk Potli Trio", "SR-FG-002", "8901425006024", "Festive & Gift Combos", "Vastra Kala", "Assorted Jewel", "Pack of 3", "520.00", "949.00", 7, 10),
    ("Shubh Griha Festive Decor Combo", "SR-FG-003", "8901425006031", "Festive & Gift Combos", "Utsav Decor", "Gold & Saffron", "Toran + 12 Diyas", "350.00", "649.00", 23, 8),
    ("Frequent Flyer Travel Organiser Combo", "SR-FG-004", "8901425006048", "Festive & Gift Combos", "WildHorn", "Navy Blue", "Passport + Cubes", "640.00", "1099.00", 18, 8),
]

CUSTOMER_NAMES = [
    "Aarav Mehta",
    "Priya Nair",
    "Rohan Kulkarni",
    "Sneha Deshmukh",
    "Vikram Patel",
    "Ananya Iyer",
    "Siddharth Joshi",
    "Kavita Malhotra",
    "Nikhil Verma",
    "Pooja Agarwal",
    "Walk-in Customer",
]

PAYMENT_METHODS = ["UPI", "Card", "Cash", "UPI", "UPI", "Card", "Cash"]

BASKET_TEMPLATES = [
    [0, 5],
    [1, 15],
    [6, 7],
    [17, 20],
    [18, 17],
    [23, 24],
    [24, 26],
    [12, 13],
    [28, 14],
    [22, 20],
    [29, 20],
    [30, 23],
    [31, 0],
]


def main() -> int:
    try:
        session_factory = get_session_factory()
    except DatabaseConfigurationError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 1

    rng = random.Random(20261202)
    now = datetime.now(timezone.utc)

    with session_factory() as db:
        actor = db.scalar(select(User).order_by(User.created_at.asc()))
        if actor is None:
            print(
                "Error: No users found in database. Create an admin first with scripts/create_admin.py.",
                file=sys.stderr,
            )
            return 1

        # 1. Seed Categories (skip existing)
        cat_map: dict[str, Category] = {}
        for name, desc in CATEGORIES:
            existing_cat = db.scalar(select(Category).where(func.lower(Category.name) == name.lower()))
            if existing_cat is None:
                existing_cat = Category(name=name, description=desc)
                db.add(existing_cat)
                db.flush()
            cat_map[name] = existing_cat

        # 2. Seed Products (skip existing SKUs)
        seeded_products: list[Product] = []
        created_products_count = 0
        for spec in SEED_PRODUCTS:
            name, sku, barcode, cat_name, brand, colour, size, p_price, s_price, qty, threshold = spec
            existing_prod = db.scalar(select(Product).where(Product.sku == sku))
            if existing_prod is None:
                existing_prod = Product(
                    name=name,
                    sku=sku,
                    barcode=barcode,
                    category_id=cat_map[cat_name].id,
                    brand=brand,
                    colour=colour,
                    size=size,
                    purchase_price=Decimal(p_price),
                    selling_price=Decimal(s_price),
                    stock_quantity=qty,
                    reorder_threshold=threshold,
                    is_active=True,
                    is_demo=True,
                )
                db.add(existing_prod)
                db.flush()
                if qty > 0:
                    db.add(
                        StockMovement(
                            product_id=existing_prod.id,
                            actor_id=actor.id,
                            sale_id=None,
                            movement_type="INITIAL_SEED",
                            previous_quantity=0,
                            quantity_change=qty,
                            new_quantity=qty,
                            reason="Demo catalog initial opening balance",
                            is_demo=True,
                            created_at=now - timedelta(days=90),
                        )
                    )
                created_products_count += 1
            seeded_products.append(existing_prod)

        # 3. Seed 90 days of demo historical sales ONLY if sales table is empty
        existing_sales_count = db.scalar(select(func.count(Sale.id))) or 0
        created_sales_count = 0
        if existing_sales_count == 0 and seeded_products:
            txn_counter = 1
            for days_ago in range(89, -1, -1):
                day_dt = now - timedelta(days=days_ago)
                is_weekend = day_dt.weekday() >= 5
                txns_today = 2 if is_weekend else 1
                if days_ago < 21 and rng.random() > 0.45:
                    txns_today += 1

                for j in range(txns_today):
                    sale_dt = day_dt.replace(
                        hour=10 + rng.randint(0, 9),
                        minute=rng.randint(0, 59),
                        second=rng.randint(0, 59),
                        microsecond=0,
                    )
                    if sale_dt > now:
                        sale_dt = now - timedelta(minutes=30 * (j + 1))

                    indices = list(rng.choice(BASKET_TEMPLATES))
                    if rng.random() > 0.65:
                        indices.append(rng.randrange(len(seeded_products)))
                    unique_indices = list(dict.fromkeys(indices))

                    subtotal = Decimal("0.00")
                    discount_total = Decimal("0.00")
                    total_cost = Decimal("0.00")
                    sale_items: list[SaleItem] = []

                    for idx in unique_indices:
                        prod = seeded_products[idx]
                        qty = 2 if prod.selling_price < Decimal("700") and rng.random() > 0.5 else 1
                        gross = (prod.selling_price * qty).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                        disc = (
                            (gross * Decimal("0.05")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                            if rng.random() > 0.72
                            else Decimal("0.00")
                        )
                        line_total = gross - disc
                        subtotal += gross
                        discount_total += disc
                        total_cost += (prod.purchase_price * qty).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

                        sale_items.append(
                            SaleItem(
                                product_id=prod.id,
                                product_name_snapshot=prod.name,
                                sku_snapshot=prod.sku,
                                category_name_snapshot=cat_map[SEED_PRODUCTS[idx][3]].name,
                                quantity=qty,
                                unit_purchase_cost=prod.purchase_price,
                                unit_selling_price=prod.selling_price,
                                discount_amount=disc,
                                line_total=line_total,
                            )
                        )

                    net_before_tax = subtotal - discount_total
                    tax_amount = (net_before_tax * Decimal("0.12")).quantize(
                        Decimal("0.01"), rounding=ROUND_HALF_UP
                    )
                    total_amount = net_before_tax + tax_amount
                    gross_profit = net_before_tax - total_cost

                    invoice_no = f"INV-{sale_dt.strftime('%Y%m%d')}-{txn_counter:04d}"
                    txn_counter += 1

                    sale = Sale(
                        invoice_number=invoice_no,
                        idempotency_key=f"seed-demo-{invoice_no}",
                        cashier_id=actor.id,
                        customer_name=rng.choice(CUSTOMER_NAMES),
                        payment_method=rng.choice(PAYMENT_METHODS),
                        subtotal=subtotal,
                        discount_total=discount_total,
                        tax_amount=tax_amount,
                        total_amount=total_amount,
                        gross_profit=gross_profit,
                        is_demo=True,
                        created_at=sale_dt,
                        items=sale_items,
                    )
                    db.add(sale)
                    created_sales_count += 1

        db.commit()
        print(
            f"Demo seed complete: {created_products_count} new demo products added, "
            f"{created_sales_count} historical demo sales added "
            f"(existing sales count prior to run: {existing_sales_count})."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
