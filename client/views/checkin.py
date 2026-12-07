"""Vehicle Check-in / New Service Order (Service Advisor)."""
from datetime import date, timedelta
from html import escape

import streamlit as st

from ui import components as c
from ui.actions import attempt, flash, load, show_flash
from ui.api import get_api

api = get_api()
show_flash()
ORDER_TYPES = ["Periodic Maintenance", "Repair", "Damage Repair"]

st.html(c.section_title("Vehicle check-in", "Find the vehicle by plate, then open a service order."))

done = st.session_state.get("checkin_done")
if done:
    st.success(f"Order #{done} is open and waiting on the board.", icon=":material/check_circle:")
    if st.button("Open it on the board", icon=":material/view_kanban:"):
        st.session_state.pop("checkin_done", None)
        st.switch_page("views/board.py", query_params={"order": str(done)})

plate = st.text_input("Plate", placeholder="34 ABC 123", key=f"ci_plate_{st.session_state.get('ci_nonce', 0)}",
                      help="Spaces and lower case are fine.")
if plate.strip():
    st.session_state.pop("checkin_done", None)  # a new check-in starts; the last success note can go
else:
    st.caption("Not registered yet? Add the customer and vehicle under Customers & vehicles first.")
    st.stop()

found = load(lambda: api.get("/vehicles", plate=plate), []) or []
if not found:
    st.warning("No vehicle with this plate. Register it under Customers & vehicles.", icon=":material/search_off:")
    if st.button("Go to Customers & vehicles", icon=":material/badge:"):
        st.switch_page("views/registration.py")
    st.stop()

if len(found) > 1:
    v = st.radio("Several plates match", found, horizontal=True,
                 format_func=lambda x: f"{c.plate_text(x['plate_number'])} · {x['brand']} {x['model']}")
else:
    v = found[0]

last_km = v["current_mileage"]
st.html(
    f'<div class="card" style="display:flex;align-items:center;gap:1.1rem;flex-wrap:wrap">'
    f'{c.plate_badge(v["plate_number"], "lg")}'
    f'<div><div style="font-weight:600;font-size:1.05rem">{escape(v["brand"])} {escape(v["model"])} '
    f'<span class="muted">· {v["model_year"]} · {escape(v["fuel_type"])}</span></div>'
    f'<div class="muted">{escape(v["owner_name"])}{" · Fleet" if v["customer_type"] == "Fleet" else ""} · '
    f'<span class="mono">{escape(v["owner_phone"])}</span></div></div>'
    f'<div style="margin-left:auto;text-align:right"><span class="info__label">Last recorded mileage</span><br>'
    f'<span class="mono" style="font-size:1.15rem;font-weight:600">'
    f'{c.km(last_km) if last_km is not None else "No visits yet"}</span></div></div>')

if v["active_order_id"]:
    st.html(f'<div class="banner banner--alert" style="margin-top:.8rem">{c.icon("alert")}<div>'
            f'<b>This vehicle already has an active order (#{v["active_order_id"]}).</b><br>'
            f'A vehicle can have only one open order at a time (BR-14).</div></div>')
    if st.button("Open the active order", icon=":material/open_in_new:"):
        st.switch_page("views/board.py", query_params={"order": str(v["active_order_id"])})
    st.stop()

st.write("")
with st.container(border=True):
    st.html('<p class="eyebrow">New service order</p>')
    order_type = st.segmented_control("Order type", ORDER_TYPES, default="Repair", required=True, key="ci_type")
    techs = load(lambda: api.get("/technicians", active=True), []) or []
    free = [t for t in techs if t["is_available"]]
    busy = [t for t in techs if not t["is_available"]]
    with st.form("checkin", border=False):
        a, b = st.columns(2)
        lead = a.selectbox("Lead technician *", free, index=None, placeholder="Choose a free technician",
                           format_func=lambda t: f"{t['first_name']} {t['last_name']} · {t['specialty']} · "
                                                 f"{t['active_lead_orders']}/2 active")
        km = b.number_input("Intake mileage (km) *", min_value=int(last_km or 0), value=int(last_km or 0), step=100,
                            help="Cannot be lower than the last recorded mileage (BR-04).")
        a, b = st.columns(2)
        due = a.date_input("Estimated delivery *", value=date.today() + timedelta(days=1), min_value=date.today(),
                           format="YYYY-MM-DD", help="Not before today (BR-13).")
        complaint = st.text_area("Customer complaint", placeholder="What the customer reports", height=90)
        ins_company = ins_claim = ""
        if order_type == "Damage Repair":
            a, b = st.columns(2)
            ins_company = a.text_input("Insurance company *", max_chars=80)
            ins_claim = b.text_input("Insurance claim no. *", max_chars=30)
        go = st.form_submit_button("Open service order", type="primary", icon=":material/add_task:", width="stretch")
    if busy:
        st.caption("Busy (already lead 2 active orders, BR-02): "
                   + ", ".join(f"{t['first_name']} {t['last_name']}" for t in busy))
    slot = st.empty()
    if go:
        errs = []
        if lead is None:
            errs.append("Choose the lead technician.")
        if order_type == "Damage Repair" and (not ins_company.strip() or not ins_claim.strip()):
            errs.append("Damage Repair needs the insurance company and claim number (BR-10).")
        if errs:
            slot.error("  \n".join(errs), icon=":material/error:")
        else:
            res = attempt(lambda: api.post("/orders", {
                "vehicle_id": v["vehicle_id"], "lead_technician_id": lead["technician_id"], "order_type": order_type,
                "estimated_delivery_date": due.isoformat(), "intake_mileage": int(km),
                "customer_complaint": complaint, "insurance_company": ins_company or None,
                "insurance_claim_no": ins_claim or None}), slot)
            if res:
                st.session_state["checkin_done"] = res["order"]["order_id"]
                flash(f"Order #{res['order']['order_id']} opened.")
                st.session_state["ci_nonce"] = st.session_state.get("ci_nonce", 0) + 1  # fresh, empty plate box
                st.rerun()
