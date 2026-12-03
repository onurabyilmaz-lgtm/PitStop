"""Technician Management (Workshop Manager). No delete: technicians are deactivated (D6)."""
from datetime import date

import pandas as pd
import streamlit as st

from ui import components as c
from ui.actions import attempt, flash, load, show_flash
from ui.api import get_api

api = get_api()
show_flash()
SPECIALTIES = ["Engine", "Electrical", "Bodywork", "Suspension"]

st.html(c.section_title("Technicians", "Specialty, hourly rate and workload. A technician leads at most "
                                      "2 active orders (BR-02) and is deactivated, never deleted."))

techs = load(lambda: api.get("/technicians"), []) or []
active = [t for t in techs if t["is_active"]]
k1, k2, k3 = st.columns(3)
k1.html(c.kpi_tile("Active technicians", str(len(active)), tone="accent"))
k2.html(c.kpi_tile("Free to lead", str(sum(t["is_available"] for t in active)), hint="fewer than 2 active orders",
                   tone="good"))
k3.html(c.kpi_tile("Inactive", str(len(techs) - len(active))))
st.write("")

table, side = st.columns([1.7, 1], gap="large")
with table:
    df = pd.DataFrame([{
        "Name": f"{t['first_name']} {t['last_name']}", "Specialty": t["specialty"],
        "Rate / h": float(t["hourly_rate"]), "Hired": str(t["hire_date"]),
        "Active leads": t["active_lead_orders"],
        "Status": ("Free" if t["is_available"] else "Busy") if t["is_active"] else "Inactive",
    } for t in techs])
    st.dataframe(df, hide_index=True, height=420, column_config={
        "Rate / h": st.column_config.NumberColumn(format="₺%.2f"),
        "Active leads": st.column_config.ProgressColumn(format="%d / 2", min_value=0, max_value=2),
    })

with side:
    edit, new = st.tabs(["Edit", "Add technician"])
    with edit:
        by_id = {x["technician_id"]: x for x in techs}
        picked = st.selectbox("Technician", list(by_id), index=None, placeholder="Choose a technician", key="tech_pick",
                              format_func=lambda i: f"{by_id[i]['first_name']} {by_id[i]['last_name']} · "
                                                    f"{by_id[i]['specialty']}")
        t = by_id.get(picked)
        if t is None:
            st.caption("Choose a technician to change the rate, specialty or status.")
        else:
            with st.form(f"tech-{t['technician_id']}", border=False):
                specialty = st.selectbox("Specialty", SPECIALTIES, index=SPECIALTIES.index(t["specialty"]))
                rate = st.number_input("Hourly rate (₺)", min_value=1.0, value=float(t["hourly_rate"]), step=10.0,
                                       format="%.2f", help="New labor lines copy this rate; old lines keep theirs (D7).")
                active_flag = st.toggle("Active", value=t["is_active"],
                                        help="Someone who leads active orders cannot be deactivated (D6).")
                go = st.form_submit_button("Save", type="primary", width="stretch")
            slot = st.empty()
            if go:
                body = {"specialty": specialty, "hourly_rate": round(rate, 2), "is_active": active_flag}
                if attempt(lambda: api.patch(f"/technicians/{t['technician_id']}", body), slot):
                    flash(f"{t['first_name']} {t['last_name']} saved.")
                    st.rerun()
    with new:
        with st.form("new-tech", border=False, clear_on_submit=True):
            a, b = st.columns(2)
            first = a.text_input("First name *", max_chars=50)
            last = b.text_input("Last name *", max_chars=50)
            specialty = st.selectbox("Specialty *", SPECIALTIES)
            a, b = st.columns(2)
            rate = a.number_input("Hourly rate (₺) *", min_value=1.0, value=500.0, step=10.0, format="%.2f")
            hired = b.date_input("Hire date *", value=date.today(), max_value=date.today(), format="YYYY-MM-DD")
            go = st.form_submit_button("Add technician", type="primary", width="stretch")
        slot = st.empty()
        if go:
            if not first.strip() or not last.strip():
                slot.error("Enter first and last name.", icon=":material/error:")
            elif attempt(lambda: api.post("/technicians", {
                    "first_name": first.strip(), "last_name": last.strip(), "specialty": specialty,
                    "hourly_rate": round(rate, 2), "hire_date": hired.isoformat()}), slot):
                flash(f"{first.strip()} {last.strip()} added. Create a login with api/scripts/make_accounts.py.")
                st.rerun()
