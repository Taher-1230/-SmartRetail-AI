"""Dual-dialect exact monetary representation and SQL aggregation helpers.

Storage model:
- PostgreSQL: native ``NUMERIC(12, 2)`` (money), ``NUMERIC(14, 4)`` (4-decimal WAC),
  ``NUMERIC(5, 2)`` (tax percentage rates).
- SQLite: exact 64-bit signed ``INTEGER`` minor units to eliminate IEEE-754 float drift:
  * ``ExactMoney``   -> integer paise (INR * 100, scale = 2)
  * ``ExactWacCost`` -> integer sub-paise (INR * 10_000, scale = 4)
  * ``ExactRate``    -> integer basis points (percent * 100, scale = 2)

Safety guarantees:
- Refuses constructing financial ``Decimal`` values directly from binary ``float``.
- Enforces bounded financial limits preventing 64-bit integer or NUMERIC(12, 2) overflow.
- Aggregate SQL expressions use ``raw_money_expr`` (explicit ``type_coerce`` to
  ``BigInteger`` on SQLite) paired with ``sum_money_to_decimal`` so SQLite executes
  pure integer math and scales to ``Decimal`` rupees exactly once (never double-scaled).
"""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from sqlalchemy import BigInteger, Numeric, func, type_coerce
from sqlalchemy.types import TypeDecorator

TWO_PLACES = Decimal("0.01")
FOUR_PLACES = Decimal("0.0001")
PAISE_FACTOR = Decimal("100")
SUB_PAISE_FACTOR = Decimal("10000")

# Strict bounds keeping every stored minor unit far below signed 64-bit max and fitting Numeric(12, 2)
MAX_MONEY_ABS = Decimal("999999999.99")
MAX_WAC_ABS = Decimal("999999999.9999")
MIN_TAX_RATE = Decimal("0.00")
MAX_TAX_RATE = Decimal("28.00")


def to_exact_decimal(
    value: Any,
    *,
    scale: int = 2,
    min_value: Decimal | None = None,
    max_value: Decimal | None = None,
) -> Decimal:
    """Convert numeric input to quantized Decimal without accepting binary floats directly."""
    if isinstance(value, bool):
        raise TypeError("Boolean cannot be used as a monetary value.")
    if isinstance(value, float):
        raise TypeError(
            "Binary float cannot be constructed directly into an exact financial Decimal; pass Decimal, int, or str."
        )

    if isinstance(value, Decimal):
        dec = value
    elif isinstance(value, int):
        dec = Decimal(value)
    elif isinstance(value, str):
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Monetary string value cannot be empty.")
        try:
            dec = Decimal(cleaned)
        except InvalidOperation as exc:
            raise ValueError(f"Invalid monetary value: {value!r}") from exc
    else:
        raise TypeError(f"Unsupported monetary value type: {type(value).__name__}")

    if not dec.is_finite():
        raise ValueError("Monetary value must be finite.")

    quant = TWO_PLACES if scale == 2 else Decimal("1").scaleb(-scale)
    quantized = dec.quantize(quant, rounding=ROUND_HALF_UP)

    if min_value is not None and quantized < min_value:
        raise ValueError(f"Monetary value {quantized} is below allowed minimum {min_value}.")
    if max_value is not None and quantized > max_value:
        raise ValueError(f"Monetary value {quantized} exceeds allowed maximum {max_value}.")
    return quantized


def q2(value: Decimal) -> Decimal:
    """Quantize a Decimal to 2 decimal places (paise) using ROUND_HALF_UP."""
    return to_exact_decimal(value, scale=2)


def q4(value: Decimal) -> Decimal:
    """Quantize a Decimal to 4 decimal places (0.0001 INR sub-paise) using ROUND_HALF_UP."""
    return to_exact_decimal(value, scale=4)


class _ScaledIntegerOrNumeric(TypeDecorator[Decimal]):
    """Store exact Decimal on PostgreSQL Numeric and scaled 64-bit integer on SQLite."""

    impl = Numeric
    cache_ok = True

    def __init__(
        self,
        *,
        precision: int,
        scale: int,
        min_value: Decimal,
        max_value: Decimal,
    ) -> None:
        super().__init__(precision=precision, scale=scale)
        self.precision = precision
        self.scale = scale
        self.min_value = min_value
        self.max_value = max_value
        self._factor = Decimal(10) ** scale
        self._quant = Decimal(1).scaleb(-scale)

    def load_dialect_impl(self, dialect: Any) -> Any:
        if dialect.name == "sqlite":
            return dialect.type_descriptor(BigInteger())
        return dialect.type_descriptor(Numeric(precision=self.precision, scale=self.scale))

    def process_bind_param(self, value: Any, dialect: Any) -> Any:
        if value is None:
            return None
        dec = to_exact_decimal(
            value,
            scale=self.scale,
            min_value=self.min_value,
            max_value=self.max_value,
        )
        if dialect.name == "sqlite":
            return int((dec * self._factor).to_integral_value(rounding=ROUND_HALF_UP))
        return dec

    def process_result_value(self, value: Any, dialect: Any) -> Decimal | None:
        if value is None:
            return None
        if dialect.name == "sqlite":
            return (Decimal(int(value)) / self._factor).quantize(
                self._quant, rounding=ROUND_HALF_UP
            )
        if isinstance(value, Decimal):
            return value.quantize(self._quant, rounding=ROUND_HALF_UP)
        if isinstance(value, int):
            return Decimal(value).quantize(self._quant, rounding=ROUND_HALF_UP)
        return Decimal(str(value)).quantize(self._quant, rounding=ROUND_HALF_UP)


def ExactMoney() -> _ScaledIntegerOrNumeric:
    """Rupee amount mapped to SQLite integer paise (x100) / PostgreSQL Numeric(12, 2)."""
    return _ScaledIntegerOrNumeric(
        precision=12,
        scale=2,
        min_value=-MAX_MONEY_ABS,
        max_value=MAX_MONEY_ABS,
    )


def ExactWacCost() -> _ScaledIntegerOrNumeric:
    """Unit cost mapped to SQLite integer sub-paise (x10_000) / PostgreSQL Numeric(14, 4)."""
    return _ScaledIntegerOrNumeric(
        precision=14,
        scale=4,
        min_value=Decimal("0.0000"),
        max_value=MAX_WAC_ABS,
    )


def ExactRate() -> _ScaledIntegerOrNumeric:
    """GST percentage rate mapped to SQLite integer basis points (x100) / PostgreSQL Numeric(5, 2)."""
    return _ScaledIntegerOrNumeric(
        precision=5,
        scale=2,
        min_value=MIN_TAX_RATE,
        max_value=MAX_TAX_RATE,
    )


def raw_money_expr(expr: Any, dialect_name: str) -> Any:
    """Strip TypeDecorator scaling on SQLite aggregate/arithmetic SQL expressions."""
    if dialect_name == "sqlite":
        return type_coerce(expr, BigInteger())
    return expr


def sum_money_to_decimal(dialect_name: str, raw_value: Any, *, scale: int = 2) -> Decimal:
    """Convert a raw SQL SUM/arithmetic expression result into quantized Decimal rupees once."""
    quant = TWO_PLACES if scale == 2 else Decimal(1).scaleb(-scale)
    if raw_value is None:
        return Decimal("0").quantize(quant)

    if dialect_name == "sqlite":
        # Raw expression coerced to BigInteger always produces integer minor units.
        factor = Decimal(10) ** scale
        return (Decimal(int(raw_value)) / factor).quantize(quant, rounding=ROUND_HALF_UP)

    if isinstance(raw_value, Decimal):
        return raw_value.quantize(quant, rounding=ROUND_HALF_UP)
    return Decimal(str(raw_value)).quantize(quant, rounding=ROUND_HALF_UP)


def raw_sum_money(col_or_expr: Any, dialect_name: str) -> Any:
    """Build COALESCE(SUM(raw_expr), 0) returning unscaled minor units on SQLite / Numeric on PG."""
    raw = raw_money_expr(col_or_expr, dialect_name)
    if dialect_name == "sqlite":
        return type_coerce(func.coalesce(func.sum(raw), 0), BigInteger())
    return func.coalesce(func.sum(raw), 0)
