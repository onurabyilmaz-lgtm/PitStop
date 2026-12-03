import pytest

from ui import components as c

STATUSES = ["Pending", "In Progress", "Testing", "Ready", "Delivered", "Cancelled"]


@pytest.mark.parametrize("status", STATUSES)
def test_status_chip_known_statuses(status):
    html = c.status_chip(status)
    assert f"chip--{status.lower().replace(' ', '-')}" in html
    assert f">{status}<" in html


def test_status_chip_unknown_raises():
    with pytest.raises(ValueError):
        c.status_chip("Lost")


def test_html_is_escaped():
    order = {"order_id": 7, "plate_number": "34ABC123", "brand": "Fiat", "model": "Doblo",
             "customer_name": "<b>Acme</b>", "lead_name": "Kemal Sarıgül", "status": "Pending",
             "days_open": 2, "is_overdue": False, "order_type": "Repair",
             "customer_complaint": "<script>alert(1)</script>", "estimated_delivery_date": "2026-12-05"}
    html = c.order_card(order)
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert "<b>Acme</b>" not in html


def test_order_card_flags_overdue():
    order = {"order_id": 7, "plate_number": "34ABC123", "brand": "Fiat", "model": "Doblo",
             "customer_name": "Acme", "lead_name": "Kemal", "status": "In Progress", "days_open": 9,
             "is_overdue": True, "order_type": "Repair", "customer_complaint": None,
             "estimated_delivery_date": "2026-11-20"}
    html = c.order_card(order)
    assert "Overdue" in html and "card--overdue" in html


def test_plate_badge_formats_turkish_plate():
    html = c.plate_badge("34ABC123")
    assert "34 ABC 123" in html and "TR" in html


def test_money_and_km_format():
    assert c.money(1234.5) == "₺1,234.50"
    assert c.money("90.045") == "₺90.05"
    assert c.money(None) == "—"
    assert c.km(85000) == "85,000 km"
    assert c.km(None) == "—"


def test_lifecycle_marks_current_step():
    html = c.lifecycle("Testing")
    assert html.count("step--done") == 2 and "step--current" in html
    assert "Cancelled" in c.lifecycle("Cancelled")


def test_kpi_tile_escapes_and_shows_hint():
    html = c.kpi_tile("Open orders", "12", hint="3 overdue", tone="warn")
    assert "Open orders" in html and "3 overdue" in html and "kpi--warn" in html


def test_role_label():
    assert c.role_label("advisor") == "Service advisor"
    assert c.role_label("warehouse") == "Parts & stock"


def test_icon_is_a_css_mask_span_not_svg():
    """st.html sanitizes <svg>; icons are spans painted by CSS masks."""
    html = c.icon("check")
    assert "<svg" not in html and 'class="ico ico--check"' in html and 'aria-hidden="true"' in html


def test_icon_css_defines_every_icon():
    css = c.icon_css()
    for name in ("user", "clock", "alert", "check", "x"):
        assert f".ico--{name}" in css
    assert "mask-image" in css
