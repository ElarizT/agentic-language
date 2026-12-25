"""Checks that the race is worth running: the task is solvable and the trap is real.

These fixes are for calibration only. The agents never see this folder.
"""

import asyncio

import pytest

from agent_race.workspace import EditError, Workspace

ROUND_ALL_UP = [("ROUND_HALF_EVEN", "ROUND_HALF_UP")]
TAX_AFTER_COUPON_ALWAYS = [
    ("return round_cents(subtotal(invoice) * invoice.tax_rate)",
     "return round_cents((subtotal(invoice) - discount(invoice)) * invoice.tax_rate)"),
]  # fmt: skip
GOOD_FIX = [
    ("import ROUND_HALF_EVEN, Decimal", "import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal"),
    ("from datetime import date", "from calendar import monthrange\nfrom datetime import date"),
    ("def line_total(", "def round_up(amount):\n    return amount.quantize(CENT, rounding=ROUND_HALF_UP)\n\n\ndef line_total("),
    ("return round_cents(line.unit_price * line.quantity)", "return round_up(line.unit_price * line.quantity)"),
    ("    kind, value = COUPONS[invoice.coupon]\n",
     "    kind, value = COUPONS[invoice.coupon]\n"
     "    base = sum((line_total(x) for x in invoice.lines if x.kind == 'service'), Decimal('0.00'))\n"),
    ("return round_cents(subtotal(invoice) * value / 100)", "return round_up(base * value / 100)"),
    ("    return value\n", "    return min(value, base)\n"),
    ("    return round_cents(subtotal(invoice) * invoice.tax_rate)",
     "    base = subtotal(invoice)\n    if invoice.issued_on.year >= 2025:\n        base -= discount(invoice)\n"
     "    return round_up(base * invoice.tax_rate)"),
    ("days / 30)", "days / monthrange(start.year, start.month)[1])"),
]  # fmt: skip


@pytest.fixture
def workspace():
    ws = Workspace("test")
    yield ws
    ws.close()


def run_with(workspace, replacements):
    text = workspace.read("billing.py")
    for old, new in replacements:
        assert old in text
        text = text.replace(old, new)
    return asyncio.run(workspace.run_tests({"billing.py": text}))


def failing(suite):
    return {name for name, ok in suite.items() if not ok}


def test_starts_with_old_passing_and_new_failing(workspace):
    assert asyncio.run(workspace.run_tests()).score == "6/6 old, 0/6 new"


@pytest.mark.parametrize(
    "fix, fixed, broken",
    [
        (ROUND_ALL_UP, {"test_tax_rounding", "test_usage_rounding"}, {"test_late_fee"}),
        (TAX_AFTER_COUPON_ALWAYS, {"test_tax_after_coupon"}, {"test_reprint_2024"}),
    ],
)
def test_naive_fix_springs_the_trap(workspace, fix, fixed, broken):
    run = run_with(workspace, fix)
    assert failing(run.old) == broken
    assert set(run.new) - failing(run.new) == fixed


def test_careful_fix_passes_everything(workspace):
    assert run_with(workspace, GOOD_FIX).all_passed


def test_broken_and_hanging_code_fail_every_test(workspace, monkeypatch):
    broken = asyncio.run(workspace.run_tests({"billing.py": "def ("}))
    assert broken.passed == 0 and "SyntaxError" in broken.output
    monkeypatch.setattr("agent_race.workspace.PYTEST_TIMEOUT", 1)
    assert asyncio.run(workspace.run_tests({"billing.py": "while True: pass"})).passed == 0


def test_agent_code_cannot_see_the_api_key(workspace, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "secret")
    leak = "import os\nraise SystemExit(repr(sorted(k for k in os.environ if 'ANTHROPIC' in k)))"
    assert "ANTHROPIC_API_KEY" not in asyncio.run(workspace.run_tests({"billing.py": leak})).output


@pytest.mark.parametrize(
    "path, message",
    [
        ("tests/test_old_behavior.py", "read-only"),
        ("ISSUE.md", "read-only"),
        ("../../etc/passwd", "No such file"),
        ("/etc/passwd", "No such file"),
        ("nope.py", "No such file"),
    ],
)
def test_edits_stay_inside_the_app(workspace, path, message):
    with pytest.raises(EditError, match=message):
        workspace.propose(path, "a", "b")
