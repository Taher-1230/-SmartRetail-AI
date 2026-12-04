"""Day 6 financial foundations on temporary, migrated Windows-compatible ledgers."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
import sqlite3
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.database import Base, request_db_session, reset_engine, run_in_write_transaction
from app.models import User
from app.services import sqlite_bootstrap
from app.services.backup_service import compute_file_sha256
from app.services.journal_service import Posting, post_journal
from app.services.sqlite_ledger import EXPECTED_HEAD_REVISION, LEGACY_022_REVISION, inspect_ledger, open_sqlite_file
from app.services.sqlite_schema_022 import SCHEMA_022
from app.utils.business_time import business_date
from tests.test_restore_stabilization import (
    HEADERS, TEST_ADMIN, _commit_category, _login, _restore_http, _snapshot, ledger_workspace,
)


def _create_v022_copy(snapshot: Path, destination: Path) -> None:
    sqlite_bootstrap._run_alembic_upgrade_sqlite(destination, LEGACY_022_REVISION)
    with open_sqlite_file(destination, mode="rw") as db:
        db.execute("ATTACH DATABASE ? AS fixture", (str(snapshot),))
        db.execute("DELETE FROM store_settings")
        for table in Base.metadata.sorted_tables:
            if table.name not in SCHEMA_022:
                continue
            columns = ", ".join(f'"{column}"' for column in SCHEMA_022[table.name])
            db.execute(f'INSERT OR REPLACE INTO "{table.name}" ({columns}) SELECT {columns} FROM fixture."{table.name}"')
        db.commit()


def _purchase_and_sale(client):
    def post(url, body):
        response = client.post(url, headers=HEADERS, json=body)
        assert response.status_code == 201, response.json()
        return response.json()

    category = post("/api/categories", {"name": "Migration fixture"})
    product = post("/api/products", {
        "name": "Legacy Luggage", "sku": "022-BAG", "barcode": "022BAG",
        "categoryId": category["id"], "purchasePrice": "1000.00",
        "sellingPrice": "1500.00", "stockQuantity": 0, "brand": "Fixture", "colour": "Black",
        "size": "Medium", "reorderThreshold": 1,
    })
    supplier = post("/api/suppliers", {"name": "Migration Supplier"})
    purchase = post("/api/purchases", {
        "supplierId": supplier["id"], "purchaseDate": str(business_date()), "confirmImmediately": True,
        "items": [{"productId": product["id"], "quantityReceived": 2, "unitPurchaseCost": "1000.00"}],
    })
    invoice = post("/api/sales", {
        "customerName": "Historical Invoice", "paymentMethod": "UPI",
        "items": [{"productId": product["id"], "quantity": 1}],
    })
    return purchase, invoice


@pytest.mark.parametrize("method", ["startup", "restore"])
def test_v022_ledger_upgrade_preserves_data_without_inventing_finance(ledger_workspace, method):
    client, paths = ledger_workspace
    _, invoice = _purchase_and_sale(client)
    old = paths.backups / "v022-test-backup.db"
    _create_v022_copy(_snapshot(client), old)
    old_info = inspect_ledger(old, immutable=True)
    old_digest = compute_file_sha256(old)
    assert old_info.schema_version == LEGACY_022_REVISION
    _commit_category("Created after 0.2.2 backup")

    if method == "startup":
        reset_engine()
        with open_sqlite_file(old, immutable=True) as source, open_sqlite_file(paths.db_file, mode="rw") as target:
            source.backup(target)
        status = sqlite_bootstrap.initialize_desktop_sqlite_if_needed(paths)
        assert status.database_status == "ready", status.message
        assert status.schema_version == EXPECTED_HEAD_REVISION
        assert len(list(paths.backups.glob("pre-migration-*.db"))) == 1
    else:
        response = _restore_http(client, old)
        assert response.status_code == 200, response.json()
        assert response.json()["schemaVersion"] == EXPECTED_HEAD_REVISION
        assert client.get("/api/auth/me", headers=HEADERS).status_code == 401
        client.cookies.clear()
        _login(client)

    assert compute_file_sha256(old) == old_digest
    upgraded = inspect_ledger(paths.db_file, immutable=False)
    assert upgraded.instance_id == old_info.instance_id
    assert all(upgraded.counts[table] == count for table, count in old_info.counts.items())
    assert upgraded.counts["journal_entries"] == upgraded.counts["payments"] == 0
    with open_sqlite_file(paths.db_file) as db:
        assert db.execute(
            "SELECT customer_name, typeof(total_amount), total_amount, customer_id FROM sales WHERE invoice_number=?",
            (invoice["invoiceNumber"],),
        ).fetchone() == ("Historical Invoice", "integer", 150000, None)


def test_failed_detached_restore_migration_preserves_live_data(ledger_workspace, monkeypatch):
    client, paths = ledger_workspace
    old = paths.backups / "v022-test-backup.db"
    _create_v022_copy(_snapshot(client), old)
    old_digest = compute_file_sha256(old)
    _commit_category("Keep after staged failure")

    def fail_migration(candidate, _revision):
        assert candidate != old and candidate != paths.db_file
        with open_sqlite_file(candidate, mode="rw") as db:
            db.execute("DELETE FROM categories")
            db.commit()
        raise RuntimeError("Synthetic failure during detached upgrade")

    monkeypatch.setattr(sqlite_bootstrap, "_run_alembic_upgrade_sqlite", fail_migration)
    response = _restore_http(client, old)
    assert (response.status_code, response.json()["code"]) == (400, "BACKUP_MIGRATION_FAILED")
    assert compute_file_sha256(old) == old_digest
    with open_sqlite_file(paths.db_file) as db:
        assert db.execute("SELECT name FROM categories WHERE name='Keep after staged failure'").fetchone()


def _add_customer(client, name, phone, **options):
    result = client.post("/api/customers", headers=HEADERS, json={"name": name, "phone": phone, **options})
    assert result.status_code == 201, result.json()
    return result.json()


def test_customer_credit_defaults_duplicate_policy_and_permissions(ledger_workspace):
    client, paths = ledger_workspace
    first = _add_customer(client, "Alpha", "+91 99999 00001")
    assert first["creditPolicy"] == "DISABLED"
    second = _add_customer(client, "Beta", "9999900001")
    assert second["id"] != first["id"]
    assert second["duplicatePhone"]
    assert len(client.get("/api/customers?q=%2B91+99999+00001", headers=HEADERS).json()) == 2
    assert client.get(f'/api/customers?q={first["reference"]}', headers=HEADERS).json()[0]["id"] == first["id"]
    settings = client.put("/api/finance/settings", headers=HEADERS, json={
        "defaultCreditPolicy": "FIXED_LIMIT", "defaultCreditLimit": "500.25", "warnDuplicatePhone": False,
    })
    assert settings.status_code == 200, settings.json()
    third = _add_customer(client, "Gamma", first["phone"])
    assert third["creditLimit"] == "500.25"
    assert not third["duplicatePhone"]
    assert client.post("/api/users", headers=HEADERS, json={
        "name": "Cashier", "email": "cashier@smartretail.example", "password": "SyntheticCashier!2026", "role": "employee",
    }).status_code == 201
    client.cookies.clear()
    _login(client, "cashier@smartretail.example", "SyntheticCashier!2026")
    assert client.get("/api/finance/settings", headers=HEADERS).status_code == 403
    assert client.post("/api/customers", headers=HEADERS, json={
        "name": "Cashier added", "phone": "9999900002", "creditPolicy": "UNLIMITED",
    }).status_code == 403
    assert _add_customer(client, "Cashier added", "9999900002")["creditPolicy"] is None
    assert client.post("/api/customers", headers={**HEADERS, "Origin": "https://untrusted.example"},
                       json={"name": "Origin protected", "phone": "9999900002"}).status_code == 403
    with open_sqlite_file(paths.db_file) as db:
        assert db.execute("SELECT credit_limit FROM customers WHERE name='Cashier added'").fetchone() == (50025,)


def test_reconciliation_is_idempotent_reversible_and_preserved_by_backups(ledger_workspace):
    client, paths = ledger_workspace
    _, invoice = _purchase_and_sale(client)
    old = paths.backups / "legacy-financial.db"
    _create_v022_copy(_snapshot(client), old)
    assert _restore_http(client, old).status_code == 200
    client.cookies.clear()
    _login(client)
    with open_sqlite_file(paths.db_file) as db:
        purchase_id, = db.execute("SELECT id FROM purchases").fetchone()
    customer = _add_customer(client, "Opening balance", "9999900005")
    body = {
        "customerId": customer["id"], "status": "OPENING", "effectiveDate": str(business_date()),
        "outstanding": "1000.25", "sourceReference": "Physical ledger folio 7", "reason": "Verified against original ledger",
    }
    endpoint = "/api/finance/reconciliation"

    def reconcile(key, payload):
        return client.post(endpoint, headers={**HEADERS, "Idempotency-Key": key}, json=payload)

    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = list(pool.map(lambda _index: reconcile("opening-balance", body), range(2)))
    assert a.status_code == b.status_code == 201
    assert a.json()["id"] == b.json()["id"]
    assert reconcile("opening-balance", {**body, "outstanding": "999.99"}).status_code == 409
    corrected = reconcile("corrected-opening", {**body, "outstanding": "800.00", "reason": "Reviewed receipt evidence"})
    assert corrected.status_code == 201, corrected.json()
    assert corrected.json()["supersedesId"] == a.json()["id"]
    supplier = reconcile("verify-supplier", {
        **{key: value for key, value in body.items() if key != "customerId"},
        "purchaseId": purchase_id, "status": "PARTIAL", "outstanding": "500.00",
    })
    assert supplier.status_code == 201, supplier.json()
    snapshot = _snapshot(client)
    with open_sqlite_file(snapshot, immutable=True) as db:
        assert db.execute("SELECT COUNT(*) FROM payments").fetchone() == (0,)
        assert db.execute("SELECT COUNT(*) FROM purchases").fetchone() == (1,)
        assert db.execute("SELECT COUNT(*) FROM sales").fetchone() == (1,)
        assert db.execute("SELECT COUNT(*) FROM journal_entries WHERE reverses_id IS NOT NULL").fetchone() == (1,)
        assert db.execute(
            "SELECT sum(CASE WHEN debit_account='RECEIVABLE' THEN amount ELSE -amount END) FROM journal_postings "
            "WHERE 'RECEIVABLE' IN (debit_account, credit_account)"
        ).fetchone() == (80000,)
        assert db.execute("SELECT total_amount FROM sales WHERE invoice_number=?", (invoice["invoiceNumber"],)).fetchone() == (150000,)
    assert reconcile("undo", {**body, "status": "REVERSED", "outstanding": "0"}).status_code == 201
    restore = _restore_http(client, snapshot)
    assert restore.status_code == 200, restore.json()
    counts = restore.json()["recordCounts"]
    assert counts["legacy_reconciliations"] == 3
    assert counts["journal_entries"] == counts["journal_postings"] == 4


def test_journal_is_sealed_and_transaction_rollbacks_leave_no_postings(ledger_workspace):
    _, paths = ledger_workspace

    def post(tx):
        actor = tx.scalar(select(User).where(User.email == TEST_ADMIN))
        return post_journal(
            tx, source_type="TEST", source_id=uuid4(), event_type="TEST", actor=actor,
            postings=[Posting("RECEIVABLE", "REVENUE", Decimal("1.01"))],
        )

    def post_and_fail(tx):
        post(tx)
        raise RuntimeError("Synthetic operational write failure")

    with request_db_session() as db:
        with pytest.raises(RuntimeError, match="Synthetic"):
            run_in_write_transaction(db, post_and_fail)
        run_in_write_transaction(db, post)

    with open_sqlite_file(paths.db_file, mode="rw") as db:
        entry_id, amount = db.execute("SELECT entry_id, amount FROM journal_postings").fetchone()
        assert amount == 101
        assert db.execute("SELECT count(*) FROM journal_entries").fetchone() == (1,)
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            db.execute("UPDATE journal_postings SET amount=102 WHERE entry_id=?", (entry_id,))
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            db.execute("DELETE FROM journal_entries")
        with pytest.raises(sqlite3.IntegrityError, match="closed"):
            db.execute("INSERT INTO journal_postings VALUES (?, 2, 'CASH', 'REVENUE', 1)", (entry_id,))
        with pytest.raises(sqlite3.IntegrityError, match="integer paise"):
            db.execute("INSERT INTO journal_postings VALUES (?, 1, 'CASH', 'REVENUE', 1.5)", (uuid4().hex,))
        db.rollback()
        db.execute("INSERT INTO journal_postings VALUES (?, 1, 'CASH', 'REVENUE', 1)", (uuid4().hex,))
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            db.commit()
