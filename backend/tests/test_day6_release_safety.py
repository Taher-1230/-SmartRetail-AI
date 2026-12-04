from datetime import date, datetime, timezone

from app.utils.business_time import business_date
from tests.test_day6_receivables import _post
from tests.test_restore_stabilization import HEADERS, _login, ledger_workspace


def test_employee_financial_permissions_are_checked_by_the_backend(ledger_workspace):
    client, _paths = ledger_workspace
    _post(client, "/api/users", {
        "name": "Release Cashier", "email": "release-cashier@smartretail.example",
        "password": "SyntheticRelease!2026", "role": "employee",
    })
    client.cookies.clear()
    _login(client, "release-cashier@smartretail.example", "SyntheticRelease!2026")
    assert client.get("/api/finance/report", headers=HEADERS).status_code == 403
    assert client.get("/api/expense-categories", headers=HEADERS).status_code == 403
    _post(client, "/api/cash-register/open", {"openingBalance": "1000"}, "deny-register", expected=403)
    assert client.put("/api/finance/settings", headers=HEADERS, json={"employeeCashRegister": True}).status_code == 403

    client.cookies.clear()
    _login(client)
    assert client.put("/api/finance/settings", headers=HEADERS, json={
        "cashTrackingEnabled": True, "employeeCashRegister": True, "employeeExpenses": True,
    }).status_code == 200
    client.cookies.clear()
    _login(client, "release-cashier@smartretail.example", "SyntheticRelease!2026")
    opened = _post(client, "/api/cash-register/open", {"openingBalance": "1000"}, "employee-open")
    cats = client.get("/api/expense-categories", headers=HEADERS).json()
    expense = _post(client, "/api/expenses", {
        "categoryId": cats[0]["id"], "effectiveDate": str(business_date()), "method": "Cash",
        "amount": "100", "description": "Authorized employee expense",
    }, "employee-expense")
    _post(client, f"/api/expenses/{expense['id']}/reversals", {"reason": "Unauthorized correction"}, "deny-reversal", expected=403)
    _post(client, "/api/cash-register/movements", {
        "kind": "OWNER_WITHDRAWAL", "amount": "50", "note": "Unauthorized owner action",
    }, "deny-owner-movement", expected=403)
    closed = _post(client, "/api/cash-register/close", {
        "actualCash": "900", "sessionId": opened["id"],
    }, "employee-close", expected=200)
    assert closed["variance"] == "0.00"
    assert client.get("/api/finance/report", headers=HEADERS).status_code == 403


def test_business_dates_use_kolkata_midnight_for_utc_and_sqlite_timestamps():
    assert business_date(datetime(2026, 12, 4, 18, 29, tzinfo=timezone.utc)) == date(2026, 12, 4)
    assert business_date(datetime(2026, 12, 4, 18, 30, tzinfo=timezone.utc)) == date(2026, 12, 5)
    assert business_date(datetime(2026, 12, 4, 18, 30)) == date(2026, 12, 5)
