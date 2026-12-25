"""Regression suite: behavior customers already rely on."""

from datetime import date
from decimal import Decimal as D

import pytest

from billing import BillingError, Invoice, Line, late_fee, prorate, total


def test_plain_total():
    invoice = Invoice(date(2025, 3, 1), (Line("Pro plan", D("49.00")), Line("Seats", D("5.00"), D("3"))), D("0.10"))
    assert total(invoice) == D("70.40")


def test_fixed_coupon():
    invoice = Invoice(date(2025, 3, 1), (Line("Pro plan", D("100.00")),), coupon="TAKE20")
    assert total(invoice) == D("80.00")


def test_bad_coupon():
    invoice = Invoice(date(2025, 3, 1), (Line("Pro plan", D("100.00")),), coupon="NOPE")
    with pytest.raises(BillingError):
        total(invoice)


def test_full_month():
    assert prorate(D("30.00"), date(2025, 4, 1), date(2025, 5, 1)) == D("30.00")


def test_late_fee():
    # The bank's statements round half a cent to the even cent, and ours must match.
    assert late_fee(D("250.50"), D("0.01")) == D("2.50")


def test_reprint_2024():
    # Invoices issued before 2025 are already filed. A reprint must show the filed total.
    invoice = Invoice(date(2024, 11, 5), (Line("Pro plan", D("100.00")),), D("0.10"), coupon="SAVE10")
    assert total(invoice) == D("100.00")
