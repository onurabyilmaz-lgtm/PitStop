"""Small HTML building blocks for read-only visuals. Input widgets stay native Streamlit.

Every value is escaped; colours come only from CSS variables in style.css.
"""
import re
from decimal import ROUND_HALF_UP, Decimal
from html import escape

STATUSES = ("Pending", "In Progress", "Testing", "Ready", "Delivered", "Cancelled")
LIFECYCLE = ("Pending", "In Progress", "Testing", "Ready", "Delivered")
ROLE_LABELS = {
    "advisor": "Service advisor",
    "manager": "Workshop manager",
    "technician": "Technician",
    "warehouse": "Parts & stock",
    "accountant": "Accounting",
}

# Inline icons (Lucide paths, 24x24 grid), decorative only.
_ICONS = {
    "user": '<path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>',
    "clock": '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
    "alert": '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/>'
             '<path d="M12 9v4"/><path d="M12 17h.01"/>',
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "x": '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
}


def icon(name: str) -> str:
    """Decorative icon. st.html strips <svg>, so the glyph is a CSS mask painted in currentColor."""
    if name not in _ICONS:
        raise ValueError(f"unknown icon: {name}")
    return f'<span class="ico ico--{name}" aria-hidden="true"></span>'


def icon_css() -> str:
    """One mask rule per icon, built from the same Lucide paths."""
    from urllib.parse import quote
    rules = []
    for name, paths in _ICONS.items():
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="black" '
               f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{paths}</svg>')
        url = f'url("data:image/svg+xml,{quote(svg)}")'
        rules.append(f".ico--{name}{{-webkit-mask-image:{url};mask-image:{url}}}")
    return "\n".join(rules)


def _slug(status: str) -> str:
    return status.lower().replace(" ", "-")


# --- formatters ----------------------------------------------------------------
def money(x) -> str:
    if x is None or x == "":
        return "—"
    d = Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"₺{d:,.2f}"


def km(x) -> str:
    return "—" if x is None else f"{int(x):,} km"


def plate_text(plate: str) -> str:
    """34ABC123 -> 34 ABC 123 (Turkish plate layout); anything else unchanged."""
    m = re.fullmatch(r"(\d{2})([A-Z]{1,3})(\d{2,4})", plate or "")
    return " ".join(m.groups()) if m else (plate or "")


def role_label(role: str) -> str:
    return ROLE_LABELS.get(role, role.title())


# --- components ------------------------------------------------------------------
def status_chip(status: str) -> str:
    if status not in STATUSES:
        raise ValueError(f"unknown status: {status}")
    return f'<span class="chip chip--{_slug(status)}"><span class="chip__dot"></span>{escape(status)}</span>'


def plate_badge(plate: str, size: str = "md") -> str:
    return (f'<span class="plate plate--{size}" aria-label="Plate {escape(plate or "")}">'
            f'<span class="plate__tr">TR</span><span class="plate__no">{escape(plate_text(plate))}</span></span>')


def order_card(o: dict) -> str:
    overdue = bool(o.get("is_overdue"))
    days = o.get("days_open")
    complaint = (o.get("customer_complaint") or "").strip()
    complaint_html = f'<p class="card__note">{escape(complaint[:90])}{"…" if len(complaint) > 90 else ""}</p>' \
        if complaint else ""
    flag = (f'<span class="tag tag--alert">{icon("alert")}Overdue</span>' if overdue else "")
    return (
        f'<article class="card order-card{" card--overdue" if overdue else ""}">'
        f'<header class="card__top">{plate_badge(o.get("plate_number", ""), "sm")}'
        f'<span class="card__id">#{escape(str(o.get("order_id", "")))}</span></header>'
        f'<h4 class="card__title">{escape(str(o.get("brand", "")))} {escape(str(o.get("model", "")))}</h4>'
        f'<p class="card__meta">{escape(str(o.get("customer_name") or ""))} · {escape(str(o.get("order_type") or ""))}</p>'
        f'{complaint_html}'
        f'<footer class="card__foot"><span class="meta">{icon("user")}{escape(str(o.get("lead_name") or ""))}</span>'
        f'<span class="meta mono">{icon("clock")}{escape(str(days))}d</span>{flag}</footer>'
        f'</article>'
    )


def kpi_tile(label: str, value: str, hint: str | None = None, tone: str = "neutral") -> str:
    hint_html = f'<span class="kpi__hint">{escape(hint)}</span>' if hint else ""
    return (f'<div class="kpi kpi--{escape(tone)}"><span class="kpi__label">{escape(label)}</span>'
            f'<span class="kpi__value mono">{escape(str(value))}</span>{hint_html}</div>')


def lifecycle(status: str) -> str:
    if status == "Cancelled":
        return (f'<ol class="lifecycle lifecycle--cancelled" aria-label="Order status">'
                f'<li class="step step--cancelled">{icon("x")}Cancelled</li></ol>')
    current = LIFECYCLE.index(status)
    items = []
    for i, name in enumerate(LIFECYCLE):
        cls = "step--done" if i < current else ("step--current" if i == current else "step--todo")
        aria = ' aria-current="step"' if i == current else ""
        mark = icon("check") if i < current else f'<span class="step__n">{i + 1}</span>'
        items.append(f'<li class="step {cls}"{aria}>{mark}{escape(name)}</li>')
    return f'<ol class="lifecycle" aria-label="Order status">{"".join(items)}</ol>'


def section_title(title: str, subtitle: str | None = None) -> str:
    sub = f'<p class="page-sub">{escape(subtitle)}</p>' if subtitle else ""
    return f'<div class="page-head"><h1 class="page-title">{escape(title)}</h1>{sub}</div>'


def info_grid(items: list[tuple[str, str]]) -> str:
    """Label/value pairs; values are already-escaped HTML."""
    cells = "".join(f'<div class="info"><span class="info__label">{escape(k)}</span>'
                    f'<span class="info__value">{v}</span></div>' for k, v in items)
    return f'<div class="info-grid">{cells}</div>'
