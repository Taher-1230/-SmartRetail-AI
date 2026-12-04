from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.finance import Customer, FinancialSettings
from app.models.user import User
from app.schemas.finance import CustomerCreate, CustomerRead, CustomerUpdate
from app.services.counter_service import next_dated_document_ref
from app.services.journal_service import get_financial_settings, run_financial_write
from app.utils.business_time import BUSINESS_ZONE, utc_now
from app.utils.errors import ApiError
from app.utils.security import TokenClaims


def get_customer(db: Session, customer_id: UUID, *, active_only: bool = False) -> Customer:
    customer = db.get(Customer, customer_id, populate_existing=True)
    if customer is None or (active_only and not customer.is_active):
        raise ApiError(404, "Customer not found.", "CUSTOMER_NOT_FOUND")
    return customer


def customer_read(customer: Customer, actor: User, settings: FinancialSettings) -> CustomerRead:
    result = CustomerRead.model_validate(customer)
    if actor.role != "admin" and not settings.employee_credit_sales and not settings.employee_collections:
        result.credit_policy = None
        result.credit_limit = None
    return result


def search_customers(
    db: Session, actor: User, *, query: str, include_inactive: bool, limit: int, offset: int,
) -> list[CustomerRead]:
    stmt = select(Customer).order_by(Customer.name, Customer.reference)
    if not include_inactive or actor.role != "admin":
        stmt = stmt.where(Customer.is_active.is_(True))
    query = query.strip()
    if query:
        matches = [
            Customer.name.icontains(query, autoescape=True),
            Customer.reference.icontains(query, autoescape=True),
            Customer.phone.icontains(query, autoescape=True),
            Customer.alternate_phone.icontains(query, autoescape=True),
        ]
        digits = "".join(char for char in query if char.isascii() and char.isdigit())
        if len(digits) == 12 and digits.startswith("91"):
            digits = digits[2:]
        if digits and digits != query and not any(char.isalpha() for char in query):
            matches.extend([Customer.phone.contains(digits), Customer.alternate_phone.contains(digits)])
        stmt = stmt.where(or_(*matches))
    settings = get_financial_settings(db)
    return [customer_read(row, actor, settings) for row in db.scalars(stmt.limit(limit).offset(offset))]


def create_customer(db: Session, payload: CustomerCreate, *, claims: TokenClaims) -> CustomerRead:
    def create(tx: Session, actor: User, settings: FinancialSettings) -> UUID:
        if actor.role != "admin" and (payload.credit_policy is not None or payload.customer_type != "RETAIL"):
            raise ApiError(403, "Administrator permission is required to assign credit or wholesale status.", "FORBIDDEN")

        customer = Customer(
            **payload.model_dump(exclude={"credit_policy", "credit_limit"}),
            reference=next_dated_document_ref(
                tx, prefix="CUS", model_cls=Customer, column_attr=Customer.reference,
                now=utc_now().astimezone(BUSINESS_ZONE),
            ),
            credit_policy=payload.credit_policy or settings.default_credit_policy,
            credit_limit=payload.credit_limit if payload.credit_policy else settings.default_credit_limit,
        )
        tx.add(customer)
        tx.flush()
        return customer.id

    customer_id = run_financial_write(db, "CUSTOMER_CREATE", None, payload, create, claims=claims)
    return _saved_customer(db, customer_id, claims)


def update_customer(db: Session, customer_id: UUID, payload: CustomerUpdate, *, claims: TokenClaims) -> CustomerRead:
    def update(tx: Session, _actor: User, _settings: FinancialSettings) -> UUID:
        customer = get_customer(tx, customer_id)
        for field, value in payload.model_dump().items():
            setattr(customer, field, value)
        return customer.id

    run_financial_write(db, "CUSTOMER_UPDATE", None, payload, update, claims=claims, require_admin=True)
    return _saved_customer(db, customer_id, claims)


def _saved_customer(db: Session, customer_id: UUID, claims: TokenClaims) -> CustomerRead:
    customer = get_customer(db, customer_id)
    actor = db.get(User, claims.user_id)
    assert actor is not None
    settings = get_financial_settings(db)
    result = customer_read(customer, actor, settings)
    if settings.warn_duplicate_phone:
        phones = [phone for phone in (customer.phone, customer.alternate_phone) if phone]
        result.duplicate_phone = db.scalar(select(Customer.id).where(
            Customer.id != customer.id, Customer.is_active.is_(True),
            or_(Customer.phone.in_(phones), Customer.alternate_phone.in_(phones)),
        ).limit(1)) is not None
    return result
