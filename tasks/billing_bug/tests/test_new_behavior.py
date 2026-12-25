"""The fixes asked for in ISSUE.md."""

from datetime import date
from decimal import Decimal as D

from billing import Invoice, Line, discount, prorate, subtotal, tax, total

ISSUED = date(2025, 3, 1)


def test_tax_rounding():
    assert tax(Invoice(ISSUED, (Line("Add-on", D("2.50")),), D("0.05"))) == D("0.13")


def test_usage_rounding():
    assert subtotal(Invoice(ISSUED, (Line("API calls", D("0.05"), D("2.5")),))) == D("0.13")


def test_tax_after_coupon():
    invoice = Invoice(ISSUED, (Line("Pro plan", D("100.00")),), D("0.10"), coupon="SAVE10")
    assert total(invoice) == D("99.00")


def test_fees_excluded():
    lines = (Line("Pro plan", D("100.00")), Line("Setup", D("50.00"), kind="fee"))
    assert discount(Invoice(ISSUED, lines, coupon="SAVE10")) == D("10.00")


def test_coupon_cap():
    lines = (Line("Starter", D("12.00")), Line("Setup", D("5.00"), kind="fee"))
    assert total(Invoice(ISSUED, lines, coupon="TAKE20")) == D("5.00")


def test_february():
    assert prorate(D("28.00"), date(2025, 2, 1), date(2025, 2, 15)) == D("14.00")
