"""Order detail panel shared by the Order Board and the Technician Work Screen.

Only the actions the order and the signed-in role allow are shown (BR-03, BR-11, roles in
spec section 6). The API and the database still check every rule; their messages appear
right under the action that caused them.
"""
from datetime import date
from html import escape

import streamlit as st

from . import components as c
from .actions import attempt, flash, load
from .api import ApiClient

OPEN = ("Pending", "In Progress", "Testing", "Ready")
TECH_TARGETS = ("In Progress", "Testing", "Ready")
SPECIALTIES = ("Engine", "Electrical", "Bodywork", "Suspension")
STATUS_BUTTON = {
    "In Progress": ("Start work", ":material/play_arrow:"),
    "Testing": ("Move to testing", ":material/fact_check:"),
    "Ready": ("Mark ready", ":material/task_alt:"),
    "Delivered": ("Deliver to customer", ":material/key:"),
}


# --- permissions ---------------------------------------------------------------------------
def _is_lead(user: dict, order: dict) -> bool:
    return user.get("role") == "technician" and user.get("technician_id") == order["lead_technician_id"]


def _can_manage(user: dict) -> bool:
    return user.get("role") in ("advisor", "manager")


def _can_edit_lines(user: dict, detail: dict) -> bool:
    return detail["editable"] and (_can_manage(user) or _is_lead(user, detail["order"]))


def _status_targets(user: dict, detail: dict) -> list[str]:
    allowed = [s for s in detail["allowed_transitions"] if s != "Cancelled"]
    if _can_manage(user):
        return allowed
    if _is_lead(user, detail["order"]):
        return [s for s in allowed if s in TECH_TARGETS]
    return []


# --- read-only blocks -------------------------------------------------------------------------
def _header(o: dict) -> None:
    year = f" · {o['model_year']}" if o.get("model_year") else ""
    fleet = '<span class="tag tag--muted" style="margin-left:0">Fleet</span>' if o["customer_type"] == "Fleet" else ""
    st.html(
        f'<div class="order-head">{c.plate_badge(o["plate_number"], "lg")}'
        f'<div><p class="order-head__title">{escape(o["brand"])} {escape(o["model"])}{year}</p>'
        f'<div class="order-head__sub">Order <span class="mono">#{o["order_id"]}</span> · '
        f'{escape(o["customer_name"] or "")} · <span class="mono">{escape(o["customer_phone"] or "")}</span> {fleet}</div></div>'
        f'<div style="margin-left:auto">{c.status_chip(o["status"])}</div></div>')
    st.html(c.lifecycle(o["status"]))


def _info(o: dict) -> None:
    due = escape(str(o["estimated_delivery_date"]))
    if o.get("is_overdue"):
        due += f' <span class="tag tag--alert" style="margin-left:.3rem">{c.icon("alert")}Overdue</span>'
    items = [
        ("Checked in", f'<span class="mono">{escape(str(o["check_in_at"])[:16].replace("T", " "))}</span>'),
        ("Estimated delivery", f'<span class="mono">{due}</span>'),
        ("Intake mileage", f'<span class="mono">{c.km(o["intake_mileage"])}</span>'),
        ("Order type", escape(o["order_type"])),
        ("Lead technician", f'{escape(o["lead_name"])} <span class="muted">· {escape(o["lead_specialty"])}</span>'),
    ]
    if o.get("insurance_company"):
        items.append(("Insurance", f'{escape(o["insurance_company"])} · <span class="mono">'
                                   f'{escape(o.get("insurance_claim_no") or "")}</span>'))
    if o.get("delivered_at"):
        items.append(("Delivered", f'<span class="mono">{escape(str(o["delivered_at"])[:16].replace("T", " "))}</span>'))
    st.html(c.info_grid(items))
    if o.get("customer_complaint"):
        st.html(f'<div class="card" style="margin-top:.6rem"><span class="info__label">Customer complaint</span>'
                f'<p style="margin:.25rem 0 0">{escape(o["customer_complaint"])}</p></div>')


def _labor_table(rows: list[dict]) -> str:
    if not rows:
        return '<table class="lines"><tbody><tr><td class="empty">No labor yet.</td></tr></tbody></table>'
    body = "".join(
        f'<tr><td>{escape(r["operation_name"])}<br><span class="muted" style="font-size:.78rem">'
        f'{escape(r["operation_category"])} · {escape(r["technician_name"])}</span></td>'
        f'<td class="num">{float(r["duration_hours"]):.2f} h</td>'
        f'<td class="num">{c.money(r["applied_hourly_rate"])}</td>'
        f'<td class="num">{float(r["discount_rate"]):g}%</td>'
        f'<td class="num">{c.money(r["line_amount"])}</td></tr>' for r in rows)
    return ('<table class="lines"><thead><tr><th>Labor</th><th class="num">Hours</th><th class="num">Rate</th>'
            f'<th class="num">Disc.</th><th class="num">Amount</th></tr></thead><tbody>{body}</tbody></table>')


def _parts_table(rows: list[dict]) -> str:
    if not rows:
        return '<table class="lines"><tbody><tr><td class="empty">No parts yet.</td></tr></tbody></table>'
    body = "".join(
        f'<tr><td>{escape(r["part_name"])}<br><span class="muted mono" style="font-size:.76rem">'
        f'{escape(r["part_code"])}</span></td>'
        f'<td class="num">{r["quantity_used"]}</td><td class="num">{c.money(r["unit_sold_price"])}</td>'
        f'<td class="num">{c.money(r["line_amount"])}</td></tr>' for r in rows)
    return ('<table class="lines"><thead><tr><th>Part</th><th class="num">Qty</th><th class="num">Unit price</th>'
            f'<th class="num">Amount</th></tr></thead><tbody>{body}</tbody></table>')


def _totals(detail: dict) -> None:
    inv, est = detail["invoice"], detail["estimate"]
    src = inv or est
    if inv:
        paid = inv["payment_status"] == "Paid"
        cap = (f'Invoice <span class="mono">{escape(inv["invoice_number"])}</span> · '
               f'<span class="tag {"tag--good" if paid else "tag--warn"}" style="margin-left:.2rem">'
               f'{"Paid" if paid else "Payment pending"}</span>')
    else:
        cap = "Running estimate · not invoiced"
    rows = [("Parts", src["parts_total"]), ("Labor (after discount)", src["labor_total"]),
            ("Subtotal", src["subtotal"]), (f'VAT {float(src["tax_rate"]):g}%', src["tax_amount"])]
    body = "".join(f'<div class="totals__row"><span>{escape(k)}</span><span>{c.money(v)}</span></div>' for k, v in rows)
    st.html(f'<div class="totals"><div class="totals__cap">{cap}</div>{body}'
            f'<div class="totals__row totals__row--grand"><span>Total</span><span>{c.money(src["grand_total"])}</span></div></div>')


# --- actions -------------------------------------------------------------------------------------
@st.dialog("Cancel this order?")
def _confirm_cancel(api: ApiClient, order_id: int, has_parts: bool) -> None:
    st.write("The order is closed for good. "
             + ("Its parts go back to stock (BR-07)." if has_parts else "It has no parts to return."))
    slot = st.empty()
    left, right = st.columns(2)
    if left.button("Keep order", width="stretch"):
        st.rerun()
    if right.button("Cancel order", type="primary", icon=":material/cancel:", width="stretch"):
        if attempt(lambda: api.patch(f"/orders/{order_id}/status", {"status": "Cancelled"}), slot) is not None:
            flash(f"Order #{order_id} cancelled.")
            st.rerun()


def _status_actions(api: ApiClient, user: dict, detail: dict) -> None:
    o = detail["order"]
    targets = _status_targets(user, detail)
    can_cancel = _can_manage(user) and "Cancelled" in detail["allowed_transitions"]
    if not targets and not can_cancel:
        if o["status"] == "Ready" and not detail["invoice"]:
            st.caption("Waiting for the invoice. Delivery opens once it is paid.")
        elif o["status"] == "Ready" and detail["invoice"]["payment_status"] != "Paid":
            st.caption("Delivery opens once the invoice is paid (BR-03).")
        return
    slot = st.empty()
    for t in targets:
        label, icon = STATUS_BUTTON[t]
        if st.button(label, key=f"st-{o['order_id']}-{t}", icon=icon, type="primary", width="stretch"):
            if attempt(lambda t=t: api.patch(f"/orders/{o['order_id']}/status", {"status": t}), slot) is not None:
                flash(f"Order #{o['order_id']} is now {t}.")
                st.rerun()
    if o["status"] == "Ready" and detail["invoice"] and detail["invoice"]["payment_status"] != "Paid":
        st.caption("Delivery opens once the invoice is paid (BR-03).")
    if can_cancel and st.button("Cancel order", key=f"cancel-{o['order_id']}", icon=":material/cancel:",
                                type="tertiary", width="stretch"):
        _confirm_cancel(api, o["order_id"], bool(detail["parts"]))


def _invoice_actions(api: ApiClient, user: dict, detail: dict) -> None:
    o, inv = detail["order"], detail["invoice"]
    role = user.get("role")
    if o["status"] == "Ready" and inv is None and role in ("advisor", "manager"):  # spec 6: advisor issues
        slot = st.empty()
        if st.button("Issue invoice", key=f"inv-{o['order_id']}", icon=":material/receipt_long:", width="stretch"):
            res = attempt(lambda: api.post(f"/orders/{o['order_id']}/invoice"), slot)
            if res is not None:
                flash(f"Invoice {res['invoice_number']} issued.")
                st.rerun()
    if inv and inv["payment_status"] == "Pending" and role == "manager":  # accounting pays on the Invoices page; the board is read-only for them
        with st.form(f"pay-{inv['invoice_id']}", border=False):
            method = st.selectbox("Payment method", ["Cash", "Credit Card", "Bank Transfer"])
            go = st.form_submit_button("Record payment", icon=":material/payments:", width="stretch")
        slot = st.empty()
        if go and attempt(lambda: api.patch(f"/invoices/{inv['invoice_id']}/payment",
                                            {"payment_method": method}), slot) is not None:
            flash(f"Payment recorded for {inv['invoice_number']}.")
            st.rerun()


def _manage_order(api: ApiClient, detail: dict) -> None:
    o = detail["order"]
    if o["status"] not in OPEN:
        return
    with st.expander("Change lead technician", icon=":material/swap_horiz:"):
        techs = load(lambda: api.get("/technicians", active=True), []) or []
        options = [t for t in techs if t["technician_id"] != o["lead_technician_id"] and t["is_available"]]
        if not options:
            st.caption("No other technician is free right now (each leads at most 2 active orders).")
        else:
            with st.form(f"lead-{o['order_id']}", border=False):
                pick = st.selectbox("New lead", options, format_func=lambda t: (
                    f"{t['first_name']} {t['last_name']} · {t['specialty']} · {t['active_lead_orders']}/2 active"))
                go = st.form_submit_button("Change lead", width="stretch")
            slot = st.empty()
            if go and attempt(lambda: api.patch(f"/orders/{o['order_id']}/lead",
                                                {"technician_id": pick["technician_id"]}), slot) is not None:
                flash(f"{pick['first_name']} now leads order #{o['order_id']}.")
                st.rerun()
    with st.expander("Edit order details", icon=":material/edit_note:"):
        with st.form(f"edit-{o['order_id']}", border=False):
            check_in = date.fromisoformat(str(o["check_in_at"])[:10])
            est = st.date_input("Estimated delivery", value=max(date.fromisoformat(str(o["estimated_delivery_date"])), check_in),
                                min_value=check_in, format="YYYY-MM-DD")
            km = st.number_input("Intake mileage (km)", min_value=0, value=int(o["intake_mileage"]), step=100)
            complaint = st.text_area("Customer complaint", value=o.get("customer_complaint") or "", height=80)
            ins_c = st.text_input("Insurance company", value=o.get("insurance_company") or "")
            ins_n = st.text_input("Insurance claim no.", value=o.get("insurance_claim_no") or "")
            go = st.form_submit_button("Save details", width="stretch")
        slot = st.empty()
        if go:
            body = {"estimated_delivery_date": est.isoformat(), "intake_mileage": int(km),
                    "customer_complaint": complaint, "insurance_company": ins_c, "insurance_claim_no": ins_n}
            if attempt(lambda: api.patch(f"/orders/{o['order_id']}", body), slot) is not None:
                flash("Order details saved.")
                st.rerun()


def _line_editor(api: ApiClient, detail: dict) -> None:
    o = detail["order"]
    oid = o["order_id"]
    add_labor, add_part, edit = st.tabs([":material/build: Add labor", ":material/settings: Add part",
                                         ":material/edit: Edit or remove"])
    with add_labor:
        cat = st.segmented_control("Operation category", SPECIALTIES, default=o["lead_specialty"],
                                   key=f"cat-{oid}", required=True)
        techs = load(lambda: api.get("/technicians", active=True, specialty=cat), []) or []
        if not techs:
            st.caption(f"No active {cat.lower()} technician.")
        else:
            fleet = o["customer_type"] == "Fleet"
            with st.form(f"labor-{oid}", border=False, clear_on_submit=True):
                name = st.text_input("Operation", placeholder="e.g. Timing belt replacement", max_chars=100)
                tech = st.selectbox("Done by", techs, format_func=lambda t: f"{t['first_name']} {t['last_name']}",
                                    index=next((i for i, t in enumerate(techs)
                                                if t["technician_id"] == o["lead_technician_id"]), 0),
                                    help="Only technicians with this specialty are listed (BR-09).")
                a, b = st.columns(2)
                hours = a.number_input("Hours", min_value=0.25, max_value=24.0, value=1.0, step=0.25)
                disc = b.number_input("Discount %", min_value=0.0, max_value=20.0, value=10.0 if fleet else 0.0,
                                      step=0.5, help="Fleet customers start at 10%. The cap is 20% (BR-08).")
                go = st.form_submit_button("Add labor line", type="primary", width="stretch")
            slot = st.empty()
            if go:
                if not name.strip():
                    slot.error("Enter the operation name.", icon=":material/error:")
                elif attempt(lambda: api.post(f"/orders/{oid}/labor", {
                        "technician_id": tech["technician_id"], "operation_name": name.strip(),
                        "operation_category": cat, "duration_hours": hours, "discount_rate": disc}), slot) is not None:
                    flash("Labor line added.")
                    st.rerun()
    with add_part:
        parts = load(lambda: api.get("/parts"), []) or []
        used = {p["part_id"] for p in detail["parts"]}
        options = {p["part_id"]: p for p in parts if p["part_id"] not in used}
        with st.form(f"part-{oid}", border=False, clear_on_submit=True):
            part_id = st.selectbox("Part", list(options), index=None, placeholder="Search by code or name",
                                   key=f"part-pick-{oid}", format_func=lambda i: f"{options[i]['part_code']} · "
                                   f"{options[i]['part_name']} — {options[i]['stock_quantity']} in stock")
            qty = st.number_input("Quantity", min_value=1, max_value=10_000, value=1, step=1)
            go = st.form_submit_button("Add part", type="primary", width="stretch")
        slot = st.empty()
        if go:
            if part_id is None:
                slot.error("Choose a part.", icon=":material/error:")
            else:
                res = attempt(lambda: api.post(f"/orders/{oid}/parts",
                                               {"part_id": part_id, "quantity_used": int(qty)}), slot)
                if res is not None:
                    if res.get("warning"):
                        flash(res["warning"], icon=":material/inventory:")
                        st.session_state[f"warn-{oid}"] = res["warning"]
                    else:
                        flash("Part added; stock updated.")
                    st.rerun()
        warn = st.session_state.pop(f"warn-{oid}", None)
        if warn:
            st.warning(f"Low stock: {warn}", icon=":material/inventory:")
    with edit:
        lines = ([("labor", l["labor_id"], f"Labor · {l['operation_name']} ({float(l['duration_hours']):g} h)", l)
                  for l in detail["labor"]]
                 + [("parts", p["usage_id"], f"Part · {p['part_name']} × {p['quantity_used']}", p)
                    for p in detail["parts"]])
        if not lines:
            st.caption("No lines to edit yet.")
            return
        by_key = {f"{kind}:{lid}": (kind, lid, label, row) for kind, lid, label, row in lines}
        chosen = st.selectbox("Line", list(by_key), format_func=lambda k: by_key[k][2], key=f"pick-{oid}")
        kind, lid, _, row = by_key[chosen]
        with st.form(f"edit-line-{oid}-{kind}-{lid}", border=False):
            if kind == "labor":
                a, b = st.columns(2)
                hours = a.number_input("Hours", min_value=0.25, max_value=24.0,
                                       value=float(row["duration_hours"]), step=0.25)
                disc = b.number_input("Discount %", min_value=0.0, max_value=20.0,
                                      value=float(row["discount_rate"]), step=0.5)
                body = {"duration_hours": hours, "discount_rate": disc}
            else:
                qty = st.number_input("Quantity", min_value=1, max_value=10_000, value=int(row["quantity_used"]))
                body = {"quantity_used": int(qty)}
            a, b = st.columns(2)
            save = a.form_submit_button("Save", type="primary", width="stretch")
            remove = b.form_submit_button("Remove line", icon=":material/delete:", width="stretch")
        slot = st.empty()
        if save and attempt(lambda: api.patch(f"/orders/{oid}/{kind}/{lid}", body), slot) is not None:
            flash("Line updated.")
            st.rerun()
        if remove and attempt(lambda: api.delete(f"/orders/{oid}/{kind}/{lid}"), slot) is not None:
            flash("Line removed" + ("; parts returned to stock." if kind == "parts" else "."))
            st.rerun()


# --- entry point -------------------------------------------------------------------------------------
def render(api: ApiClient, order_id: int, user: dict, lines_editable: bool = True) -> dict | None:
    detail = load(lambda: api.get(f"/orders/{order_id}"))
    if not detail:
        return None
    o = detail["order"]
    _header(o)
    st.write("")
    main, side = st.columns([1.8, 1], gap="large")
    with main:
        _info(o)
        st.write("")
        st.html(_labor_table(detail["labor"]))
        st.html(_parts_table(detail["parts"]))
        if lines_editable and _can_edit_lines(user, detail):
            st.write("")
            with st.container(border=True):
                _line_editor(api, detail)
        elif o["status"] in OPEN and detail["invoice"]:
            st.caption("Lines are locked because the order is invoiced (BR-11).")
    with side:
        _totals(detail)
        st.write("")
        _status_actions(api, user, detail)
        _invoice_actions(api, user, detail)
        if _can_manage(user):
            _manage_order(api, detail)
    return detail
