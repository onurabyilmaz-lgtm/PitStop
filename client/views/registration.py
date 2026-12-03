"""Customer & Vehicle Registration (Service Advisor)."""
from html import escape

import streamlit as st

from ui import components as c
from ui.actions import attempt, flash, load, show_flash
from ui.api import get_api

api = get_api()
show_flash()
FUELS = ["Gasoline", "Diesel", "LPG", "Hybrid", "Electric"]

st.html(c.section_title("Customers & vehicles", "Find a customer, register a new one, or add a vehicle to an account."))

if "cust_mode" not in st.session_state:
    st.session_state["cust_mode"] = "view"


def select_customer(customer_id: int | None) -> None:
    st.session_state["cust_id"] = customer_id
    st.session_state["cust_mode"] = "view"


left, right = st.columns([1, 1.35], gap="large")

# --- search -------------------------------------------------------------------------------------
with left:
    q = st.text_input("Search customers", placeholder="Name, company, phone or tax no.",
                      label_visibility="collapsed", key="cust_q")
    results = load(lambda: api.get("/customers", q=q), []) or []
    if not results:
        st.caption("No customer matches this search.")
    with st.container(height=460, border=False, key="cust_list"):
        for r in results:
            name = r["company_name"] if r["customer_type"] == "Fleet" else f"{r['first_name']} {r['last_name']}"
            kind = "Fleet" if r["customer_type"] == "Fleet" else "Individual"
            label = f"**{name}**  \n{kind} · {r['phone_number']} · {r['vehicle_count']} vehicle(s)"
            selected = r["customer_id"] == st.session_state.get("cust_id")
            st.button(label, key=f"cust-{r['customer_id']}", width="stretch",
                      type="secondary" if selected else "tertiary",
                      on_click=select_customer, args=(r["customer_id"],))
    st.button("New customer", icon=":material/person_add:", width="stretch",
              on_click=lambda: st.session_state.update(cust_mode="new"))


# --- new customer --------------------------------------------------------------------------------
def customer_form(prefix: str, current: dict | None = None) -> dict | None:
    cur = current or {}
    ctype = st.segmented_control("Customer type", ["Individual", "Fleet"], required=True,
                                 default=cur.get("customer_type", "Individual"), key=f"{prefix}-type")
    with st.form(f"{prefix}-form", border=False):
        company = None
        if ctype == "Fleet":
            company = st.text_input("Company name *", value=cur.get("company_name") or "", max_chars=120)
        a, b = st.columns(2)
        first = a.text_input("First name *", value=cur.get("first_name", ""), max_chars=50,
                             help="For fleets: the contact person.")
        last = b.text_input("Last name *", value=cur.get("last_name", ""), max_chars=50)
        a, b = st.columns(2)
        phone = a.text_input("Phone *", value=cur.get("phone_number", ""), max_chars=15, placeholder="0555 000 00 00")
        email = b.text_input("E-mail", value=cur.get("email") or "", max_chars=100)
        tax = st.text_input("National ID / tax no. *", value=cur.get("national_id_or_tax_no", ""), max_chars=11,
                            help="11-digit national ID or 10-digit tax number.")
        go = st.form_submit_button("Save customer", type="primary", width="stretch")
    if not go:
        return None
    errors = []
    if ctype == "Fleet" and not (company or "").strip():
        errors.append("A fleet customer needs a company name.")
    if not first.strip() or not last.strip():
        errors.append("Enter first and last name.")
    if len(phone.replace(" ", "")) < 7:
        errors.append("Enter a phone number.")
    if not tax.isdigit() or len(tax) not in (10, 11):
        errors.append("The ID / tax number must have 10 or 11 digits.")
    if errors:
        for e in errors:
            st.error(e, icon=":material/error:")
        return None
    return {"customer_type": ctype, "first_name": first.strip(), "last_name": last.strip(),
            "company_name": company, "phone_number": phone.strip(), "email": email.strip() or None,
            "national_id_or_tax_no": tax}


with right:
    if st.session_state["cust_mode"] == "new":
        with st.container(border=True):
            st.html('<p class="eyebrow">New customer</p>')
            body = customer_form("new")
            slot = st.empty()
            if body:
                res = attempt(lambda: api.post("/customers", body), slot)
                if res:
                    select_customer(res["customer_id"])
                    flash("Customer registered.")
                    st.rerun()
            st.button("Cancel", type="tertiary", on_click=lambda: st.session_state.update(cust_mode="view"))
        st.stop()

    cid = st.session_state.get("cust_id")
    if not cid:
        st.html('<div class="col-empty" style="padding:3rem 1rem">Select a customer on the left, '
                'or register a new one.</div>')
        st.stop()

    cust = load(lambda: api.get(f"/customers/{cid}"))
    if not cust:
        st.stop()
    title = cust["company_name"] if cust["customer_type"] == "Fleet" else f"{cust['first_name']} {cust['last_name']}"
    contact = f"Contact: {cust['first_name']} {cust['last_name']} · " if cust["customer_type"] == "Fleet" else ""
    st.html(
        f'<div class="card"><div class="card__top"><span class="eyebrow">{escape(cust["customer_type"])} customer</span>'
        f'<span class="card__id">#{cust["customer_id"]}</span></div>'
        f'<h3 class="card__title" style="font-size:1.25rem">{escape(title)}</h3>'
        f'<p class="card__meta">{escape(contact)}<span class="mono">{escape(cust["phone_number"])}</span>'
        f'{" · " + escape(cust["email"]) if cust.get("email") else ""} · ID/tax '
        f'<span class="mono">{escape(cust["national_id_or_tax_no"])}</span></p></div>')

    with st.expander("Edit contact details", icon=":material/edit:"):
        body = customer_form(f"edit-{cid}", cust)
        slot = st.empty()
        if body and attempt(lambda: api.patch(f"/customers/{cid}", body), slot):
            flash("Contact details saved.")
            st.rerun()

    st.html(f'<p class="eyebrow" style="margin-top:1rem">Vehicles · {len(cust["vehicles"])}</p>')
    if not cust["vehicles"]:
        st.caption("No vehicles on this account yet.")
    for v in cust["vehicles"]:
        km = c.km(v["current_mileage"]) if v["current_mileage"] is not None else "No visits yet"
        st.html(
            f'<div class="card" style="display:flex;align-items:center;gap:1rem;margin-bottom:.5rem">'
            f'{c.plate_badge(v["plate_number"])}<div><div style="font-weight:600">{escape(v["brand"])} '
            f'{escape(v["model"])} <span class="muted">· {v["model_year"]} · {escape(v["fuel_type"])}</span></div>'
            f'<div class="muted mono" style="font-size:.8rem">VIN {escape(v["vin_number"])} · {escape(km)}</div></div></div>')

    with st.expander("Add a vehicle", icon=":material/add:", expanded=not cust["vehicles"]):
        with st.form(f"veh-{cid}", border=False, clear_on_submit=True):
            a, b = st.columns(2)
            plate = a.text_input("Plate *", max_chars=12, placeholder="34 ABC 123",
                                 help="Spaces and lower case are fine; it is stored as 34ABC123.")
            vin = b.text_input("VIN *", max_chars=17, placeholder="17 characters")
            a, b, d = st.columns([1.2, 1.2, 1])
            brand = a.text_input("Brand *", max_chars=40)
            model = b.text_input("Model *", max_chars=40)
            year = d.number_input("Model year *", min_value=1980, max_value=2027, value=2020, step=1)
            fuel = st.segmented_control("Fuel *", FUELS, default="Gasoline", required=True)
            go = st.form_submit_button("Add vehicle", type="primary", width="stretch")
        slot = st.empty()
        if go:
            errs = []
            if not plate.replace(" ", ""):
                errs.append("Enter the plate.")
            if len(vin.strip()) != 17:
                errs.append(f"The VIN must have exactly 17 characters (now {len(vin.strip())}).")
            if not brand.strip() or not model.strip():
                errs.append("Enter brand and model.")
            if errs:
                slot.error("  \n".join(errs), icon=":material/error:")
            elif attempt(lambda: api.post("/vehicles", {
                    "customer_id": cid, "plate_number": plate, "vin_number": vin.strip(), "brand": brand.strip(),
                    "model": model.strip(), "model_year": int(year), "fuel_type": fuel}), slot):
                flash("Vehicle added.")
                st.rerun()
