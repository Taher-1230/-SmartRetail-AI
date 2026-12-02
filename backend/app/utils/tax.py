"""Deterministic Decimal tax and proportional discount calculation engine."""
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal

TWO_PLACES = Decimal("0.01")
HUNDRED = Decimal("100")


def q2(value: Decimal) -> Decimal:
    """Round monetary values deterministically to 2 decimal places (paise)."""
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class TaxLineInput:
    unit_selling_price: Decimal
    unit_purchase_cost: Decimal
    quantity: int
    discount_percent: Decimal
    tax_rate: Decimal
    tax_mode: Literal["EXCLUSIVE", "INCLUSIVE"]


@dataclass(frozen=True)
class ComputedTaxLine:
    gross_line: Decimal
    item_discount: Decimal
    extra_discount_allocated: Decimal
    taxable_value: Decimal
    tax_amount: Decimal
    cgst_amount: Decimal
    sgst_amount: Decimal
    igst_amount: Decimal
    line_total: Decimal
    total_cost: Decimal
    effective_tax_rate: Decimal
    effective_tax_mode: Literal["EXCLUSIVE", "INCLUSIVE"]


@dataclass(frozen=True)
class ComputedSaleTotals:
    lines: list[ComputedTaxLine]
    subtotal: Decimal
    item_discount_total: Decimal
    extra_discount_amount: Decimal
    discount_total: Decimal
    taxable_amount: Decimal
    tax_amount: Decimal
    cgst_amount: Decimal
    sgst_amount: Decimal
    igst_amount: Decimal
    total_amount: Decimal
    gross_profit: Decimal
    bill_type: Literal["TAX_INVOICE", "RETAIL_BILL"]


def allocate_proportional_discount(
    line_bases: list[Decimal],
    total_extra_discount: Decimal,
) -> list[Decimal]:
    """Allocate a bill-level discount across line bases with exact paisa reconciliation."""
    if not line_bases or total_extra_discount <= Decimal("0.00"):
        return [Decimal("0.00")] * len(line_bases)

    total_base = sum(line_bases, Decimal("0.00"))
    if total_base <= Decimal("0.00"):
        return [Decimal("0.00")] * len(line_bases)

    allocations: list[Decimal] = []
    for base in line_bases:
        share = q2((total_extra_discount * base) / total_base)
        allocations.append(min(base, share))

    remainder = total_extra_discount - sum(allocations, Decimal("0.00"))
    if remainder != Decimal("0.00"):
        # Deterministic adjustment onto lines ordered by largest base descending
        indices = sorted(range(len(line_bases)), key=lambda i: line_bases[i], reverse=True)
        step = Decimal("0.01") if remainder > Decimal("0.00") else Decimal("-0.01")
        while remainder != Decimal("0.00"):
            progressed = False
            for idx in indices:
                if remainder == Decimal("0.00"):
                    break
                candidate = allocations[idx] + step
                if Decimal("0.00") <= candidate <= line_bases[idx]:
                    allocations[idx] = candidate
                    remainder -= step
                    progressed = True
            if not progressed:
                break

    return allocations


def compute_sale_totals(
    line_inputs: list[TaxLineInput],
    *,
    is_gst_registered: bool,
    discount_mode: Literal["AMOUNT", "PERCENT"],
    extra_discount_value: Decimal,
    tax_supply_type: Literal["INTRA_STATE", "INTER_STATE"],
) -> ComputedSaleTotals:
    """Compute server-authoritative discounts, tax splits (CGST/SGST/IGST), and exact totals."""
    gross_lines: list[Decimal] = []
    item_discounts: list[Decimal] = []
    line_bases: list[Decimal] = []

    for item in line_inputs:
        gross = q2(item.unit_selling_price * item.quantity)
        item_disc = q2((gross * item.discount_percent) / HUNDRED)
        base = max(Decimal("0.00"), gross - item_disc)
        gross_lines.append(gross)
        item_discounts.append(item_disc)
        line_bases.append(base)

    subtotal = sum(gross_lines, Decimal("0.00"))
    item_discount_total = sum(item_discounts, Decimal("0.00"))
    net_after_item_disc = sum(line_bases, Decimal("0.00"))

    if discount_mode == "PERCENT":
        if extra_discount_value < Decimal("0.00") or extra_discount_value > HUNDRED:
            raise ValueError("Percentage bill discount must be between 0 and 100.")
        extra_discount_amount = q2((net_after_item_disc * extra_discount_value) / HUNDRED)
    else:
        if extra_discount_value < Decimal("0.00") or extra_discount_value > net_after_item_disc:
            raise ValueError(
                f"Bill discount ({extra_discount_value}) exceeds remaining payable subtotal ({net_after_item_disc})."
            )
        extra_discount_amount = q2(extra_discount_value)

    allocated_extras = allocate_proportional_discount(line_bases, extra_discount_amount)

    computed_lines: list[ComputedTaxLine] = []
    for idx, item in enumerate(line_inputs):
        net_line = max(Decimal("0.00"), line_bases[idx] - allocated_extras[idx])
        cost = q2(item.unit_purchase_cost * item.quantity)

        if not is_gst_registered:
            effective_rate = Decimal("0.00")
            taxable_val = net_line
            tax_amt = Decimal("0.00")
            cgst_amt = Decimal("0.00")
            sgst_amt = Decimal("0.00")
            igst_amt = Decimal("0.00")
            line_total = net_line
        else:
            effective_rate = item.tax_rate
            if item.tax_mode == "INCLUSIVE":
                line_total = net_line
                taxable_val = q2((line_total * HUNDRED) / (HUNDRED + effective_rate))
                tax_amt = line_total - taxable_val
            else:
                taxable_val = net_line
                tax_amt = q2((taxable_val * effective_rate) / HUNDRED)
                line_total = taxable_val + tax_amt

            if tax_supply_type == "INTER_STATE":
                igst_amt = tax_amt
                cgst_amt = Decimal("0.00")
                sgst_amt = Decimal("0.00")
            else:
                cgst_amt = q2(tax_amt / Decimal("2"))
                sgst_amt = tax_amt - cgst_amt
                igst_amt = Decimal("0.00")

        computed_lines.append(
            ComputedTaxLine(
                gross_line=gross_lines[idx],
                item_discount=item_discounts[idx],
                extra_discount_allocated=allocated_extras[idx],
                taxable_value=taxable_val,
                tax_amount=tax_amt,
                cgst_amount=cgst_amt,
                sgst_amount=sgst_amt,
                igst_amount=igst_amt,
                line_total=line_total,
                total_cost=cost,
                effective_tax_rate=effective_rate,
                effective_tax_mode=item.tax_mode,
            )
        )

    discount_total = item_discount_total + extra_discount_amount
    taxable_amount = sum((l.taxable_value for l in computed_lines), Decimal("0.00"))
    tax_amount = sum((l.tax_amount for l in computed_lines), Decimal("0.00"))
    cgst_total = sum((l.cgst_amount for l in computed_lines), Decimal("0.00"))
    sgst_total = sum((l.sgst_amount for l in computed_lines), Decimal("0.00"))
    igst_total = sum((l.igst_amount for l in computed_lines), Decimal("0.00"))
    total_amount = sum((l.line_total for l in computed_lines), Decimal("0.00"))
    total_cost = sum((l.total_cost for l in computed_lines), Decimal("0.00"))
    # Tax collected is strictly excluded from net sales revenue & gross profit
    gross_profit = taxable_amount - total_cost

    return ComputedSaleTotals(
        lines=computed_lines,
        subtotal=subtotal,
        item_discount_total=item_discount_total,
        extra_discount_amount=extra_discount_amount,
        discount_total=discount_total,
        taxable_amount=taxable_amount,
        tax_amount=tax_amount,
        cgst_amount=cgst_total,
        sgst_amount=sgst_total,
        igst_amount=igst_total,
        total_amount=total_amount,
        gross_profit=gross_profit,
        bill_type="TAX_INVOICE" if is_gst_registered else "RETAIL_BILL",
    )
