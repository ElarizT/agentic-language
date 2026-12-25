"""Billing: turn invoice lines into the amounts we charge."""

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal

CENT = Decimal("0.01")

COUPONS = {
    "SAVE10": ("percent", Decimal("10")),
    "TAKE20": ("fixed", Decimal("20.00")),
}


class BillingError(ValueError):
    """Raised when an invoice cannot be priced."""


@dataclass(frozen=True)
class Line:
    description: str
    unit_price: Decimal
    quantity: Decimal = Decimal("1")
    kind: str = "service"  # "service" or "fee"


@dataclass(frozen=True)
class Invoice:
    issued_on: date
    lines: tuple[Line, ...]
    tax_rate: Decimal = Decimal("0")
    coupon: str | None = None


def round_cents(amount: Decimal) -> Decimal:
    return amount.quantize(CENT, rounding=ROUND_HALF_EVEN)


def line_total(line: Line) -> Decimal:
    return round_cents(line.unit_price * line.quantity)


def subtotal(invoice: Invoice) -> Decimal:
    return sum((line_total(line) for line in invoice.lines), Decimal("0.00"))


def discount(invoice: Invoice) -> Decimal:
    if invoice.coupon is None:
        return Decimal("0.00")
    if invoice.coupon not in COUPONS:
        raise BillingError(f"unknown coupon: {invoice.coupon}")
    kind, value = COUPONS[invoice.coupon]
    if kind == "percent":
        return round_cents(subtotal(invoice) * value / 100)
    return value


def tax(invoice: Invoice) -> Decimal:
    return round_cents(subtotal(invoice) * invoice.tax_rate)


def total(invoice: Invoice) -> Decimal:
    return subtotal(invoice) - discount(invoice) + tax(invoice)


def late_fee(balance: Decimal, monthly_rate: Decimal) -> Decimal:
    """Fee added to an overdue balance for one month."""
    return round_cents(balance * monthly_rate)


def prorate(monthly_price: Decimal, start: date, end: date) -> Decimal:
    """Price for the days from start up to, but not including, end."""
    days = (end - start).days
    return round_cents(monthly_price * days / 30)
