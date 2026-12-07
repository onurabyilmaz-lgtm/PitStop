"""Invoice & Payment (Service Advisor issues, Accounting collects; Manager both).

Amounts come only from v_invoice_summary (BR-12); an invoice cannot be changed or
deleted once issued (D10), only its payment is recorded.
"""
from html import escape

import pandas as pd
import streamlit as st

from ui import components as c
from ui.actions import attempt, flash, load, show_flash
from ui.api import current_user, get_api

api, user = get_api(), current_user()
show_flash()
role = user.get("role")
CAN_PAY = role in ("accountant", "manager")
CAN_ISSUE = role in ("advisor", "manager")  # spec 6: the service advisor issues invoices


def open_invoice(invoice_id: int) -> None:
    st.query_params["invoice"] = str(invoice_id)


def close_invoice() -> None:
    st.query_params.pop("invoice", None)


def paper(d: dict) -> str:
    inv, o = d["invoice"], d["order"]
    paid = inv["payment_status"] == "Paid"
    rows = "".join(
        f'<tr><td>{escape(l["operation_name"])}<br><span class="muted" style="font-size:.76rem">'
        f'Labor · {escape(l["technician_name"])}</span></td><td class="num">{float(l["duration_hours"]):.2f} h</td>'
        f'<td class="num">{c.money(l["applied_hourly_rate"])}</td><td class="num">{float(l["discount_rate"]):g}%</td>'
        f'<td class="num">{c.money(l["line_amount"])}</td></tr>' for l in d["labor"])
    rows += "".join(
        f'<tr><td>{escape(p["part_name"])}<br><span class="muted mono" style="font-size:.74rem">'
        f'{escape(p["part_code"])}</span></td><td class="num">{p["quantity_used"]}</td>'
        f'<td class="num">{c.money(p["unit_sold_price"])}</td><td class="num">—</td>'
        f'<td class="num">{c.money(p["line_amount"])}</td></tr>' for p in d["parts"])
    paid_line = (f'Paid {escape(str(inv["paid_at"])[:16].replace("T", " "))} · {escape(inv["payment_method"] or "")}'
                 if paid else "Payment pending")
    totals = "".join(f'<div class="totals__row"><span>{k}</span><span>{c.money(v)}</span></div>' for k, v in [
        ("Parts", inv["parts_total"]), ("Labor (after discount)", inv["labor_total"]),
        ("Subtotal", inv["subtotal"]), (f'VAT {float(inv["tax_rate"]):g}%', inv["tax_amount"])])
    return (
        f'<div class="paper"><div class="paper__head"><div class="paper__brand">PitStop Workshop'
        f'<small>Istanbul · Service and repair</small></div>'
        f'<div class="paper__no"><span class="eyebrow">Invoice</span><br><b>{escape(inv["invoice_number"])}</b><br>'
        f'<span class="muted" style="font-size:.8rem">Issued {escape(str(inv["issued_at"])[:10])}</span></div></div>'
        f'<div style="display:flex;justify-content:space-between;gap:1rem;flex-wrap:wrap;margin-bottom:1rem">'
        f'<div><span class="info__label">Bill to</span><br><b>{escape(o["customer_name"])}</b><br>'
        f'<span class="mono muted" style="font-size:.85rem">{escape(o["customer_phone"])}</span></div>'
        f'<div><span class="info__label">Vehicle</span><br>{c.plate_badge(o["plate_number"], "sm")} '
        f'{escape(o["brand"])} {escape(o["model"])}<br><span class="muted" style="font-size:.85rem">Order '
        f'<span class="mono">#{o["order_id"]}</span> · {escape(o["order_type"])} · {c.km(o["intake_mileage"])}</span></div>'
        f'<div style="text-align:right"><span class="info__label">Status</span><br>'
        f'<span class="tag {"tag--good" if paid else "tag--warn"}" style="margin:0">{escape(paid_line)}</span></div></div>'
        f'<table><thead><tr><th>Item</th><th class="num">Qty</th><th class="num">Unit</th><th class="num">Disc.</th>'
        f'<th class="num">Amount</th></tr></thead><tbody>{rows}</tbody></table>'
        f'<div style="display:flex;justify-content:flex-end;margin-top:1rem"><div style="min-width:280px">{totals}'
        f'<div class="totals__row totals__row--grand"><span>Total due</span><span>{c.money(inv["grand_total"])}</span>'
        f'</div></div></div></div>')


# --- single invoice --------------------------------------------------------------------------------
selected = st.query_params.get("invoice")
if selected:
    st.button("Back to invoices", icon=":material/arrow_back:", type="tertiary", on_click=close_invoice)
    d = load(lambda: api.get(f"/invoices/{selected}"))
    if d:
        left, right = st.columns([2.2, 1], gap="large")
        left.html(paper(d))
        with right:
            inv = d["invoice"]
            if inv["payment_status"] == "Pending" and CAN_PAY:
                with st.container(border=True):
                    st.html('<p class="eyebrow">Record payment</p>')
                    with st.form("pay", border=False):
                        method = st.radio("Payment method", ["Cash", "Credit Card", "Bank Transfer"])
                        go = st.form_submit_button(f"Paid {c.money(inv['grand_total'])}", type="primary",
                                                   icon=":material/payments:", width="stretch")
                    slot = st.empty()
                    if go and attempt(lambda: api.patch(f"/invoices/{inv['invoice_id']}/payment",
                                                        {"payment_method": method}), slot):
                        flash(f"Payment recorded for {inv['invoice_number']}.")
                        st.rerun()
            elif inv["payment_status"] == "Pending":
                st.info("Accounting records the payment.", icon=":material/info:")
            else:
                st.success("Paid. The order can now be delivered from the order board.", icon=":material/check_circle:")
            st.caption("An issued invoice is a legal record: it cannot be edited or deleted (D10).")
    st.stop()

# --- lists -------------------------------------------------------------------------------------------
st.html(c.section_title("Invoices & payments", "Issue invoices for finished orders and record payments."))

invoices = load(lambda: api.get("/invoices"), []) or []
ready = [o for o in (load(lambda: api.get("/orders", status="Ready"), []) or []) if not o.get("invoice_id")]
unpaid = [i for i in invoices if i["payment_status"] == "Pending"]
outstanding = sum(float(i["grand_total"]) for i in unpaid)

k1, k2, k3 = st.columns(3)
k1.html(c.kpi_tile("Ready to invoice", str(len(ready)), tone="accent"))
k2.html(c.kpi_tile("Unpaid invoices", str(len(unpaid)), tone="warn" if unpaid else "good"))
k3.html(c.kpi_tile("Outstanding", c.money(outstanding), hint="to be collected"))
st.write("")

t_ready, t_unpaid, t_all = st.tabs([f"Ready to invoice · {len(ready)}", f"Unpaid · {len(unpaid)}", "All invoices"])

with t_ready:
    if not ready:
        st.caption("No finished order is waiting for an invoice.")
    for o in ready:
        with st.container(border=True):
            a, b, d = st.columns([3, 1.3, 1.2], vertical_alignment="center")
            a.html(f'<div style="display:flex;gap:.8rem;align-items:center">{c.plate_badge(o["plate_number"])}'
                   f'<div><b>{escape(o["brand"])} {escape(o["model"])}</b> <span class="muted mono">#{o["order_id"]}</span>'
                   f'<br><span class="muted" style="font-size:.85rem">{escape(o["customer_name"])} · '
                   f'{escape(o["order_type"])}</span></div></div>')
            detail = load(lambda: api.get(f"/orders/{o['order_id']}"))
            if detail:
                b.html(f'<span class="info__label">Estimate</span><br>'
                       f'<span class="mono" style="font-weight:600">{c.money(detail["estimate"]["grand_total"])}</span>')
            slot = st.empty()
            if not CAN_ISSUE:
                d.caption("Issued by the service advisor")
            elif d.button("Issue invoice", key=f"issue-{o['order_id']}", icon=":material/receipt_long:", type="primary",
                        width="stretch"):
                res = attempt(lambda: api.post(f"/orders/{o['order_id']}/invoice"), slot)
                if res:
                    flash(f"Invoice {res['invoice_number']} issued.")
                    open_invoice(res["invoice_id"])
                    st.rerun()


def invoice_table(rows: list[dict], key: str) -> None:
    if not rows:
        st.caption("Nothing to show.")
        return
    df = pd.DataFrame([{
        "id": i["invoice_id"], "Invoice": i["invoice_number"], "Issued": str(i["issued_at"])[:10],
        "Customer": i["customer_name"], "Plate": c.plate_text(i["plate_number"]),
        "Total": float(i["grand_total"]), "Status": i["payment_status"],
        "Days open": i["days_since_issue"] if i["payment_status"] == "Pending" else None,
        "Method": i["payment_method"] or "",
    } for i in rows])
    st.caption("Select a row to open the invoice.")
    ev = st.dataframe(df, hide_index=True, on_select="rerun", selection_mode="single-row", key=key,
                      column_order=["Invoice", "Issued", "Customer", "Plate", "Total", "Status", "Days open", "Method"],
                      column_config={"Total": st.column_config.NumberColumn(format="₺%.2f")})
    if ev.selection.rows:
        open_invoice(int(df.iloc[ev.selection.rows[0]]["id"]))
        st.rerun()


with t_unpaid:
    invoice_table(sorted(unpaid, key=lambda i: str(i["issued_at"])), "unpaid-table")

with t_all:
    q = st.text_input("Search invoices", placeholder="Invoice no., plate or customer", label_visibility="collapsed")
    rows = [i for i in invoices if not q or q.replace(" ", "").lower() in
            f"{i['invoice_number']}{i['plate_number']}{i['customer_name']}".replace(" ", "").lower()]
    invoice_table(rows, "all-table")
