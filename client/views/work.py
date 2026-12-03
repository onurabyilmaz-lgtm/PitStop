"""Technician Work Screen: my orders, labor and part lines, status steps (Technician; Manager for any technician)."""
import streamlit as st

from ui import components as c
from ui import order_detail
from ui.actions import load, show_flash
from ui.api import current_user, get_api

api, user = get_api(), current_user()
show_flash()
OPEN = ("Pending", "In Progress", "Testing", "Ready")


def open_order(order_id: int) -> None:
    st.query_params["order"] = str(order_id)


def close_order() -> None:
    st.query_params.pop("order", None)


selected = st.query_params.get("order")
if selected:
    st.button("Back to my orders", icon=":material/arrow_back:", type="tertiary", on_click=close_order)
    order_detail.render(api, int(selected), user, lines_editable=True)
    st.stop()

if user.get("role") == "technician":
    st.html(c.section_title(f"My work · {user.get('display_name', '')}",
                            "Orders you lead or work on. Add labor and parts while the order is open."))
    orders = load(lambda: api.get("/orders", mine=True), []) or []
    me = user.get("technician_id")
else:
    st.html(c.section_title("Technician work", "Pick a technician to see the orders they lead."))
    techs = load(lambda: api.get("/technicians", active=True), []) or []
    by_id = {t["technician_id"]: t for t in techs}
    me = st.selectbox("Technician", list(by_id), key="work_tech",
                      format_func=lambda i: f"{by_id[i]['first_name']} {by_id[i]['last_name']} · "
                                            f"{by_id[i]['specialty']} · {by_id[i]['active_lead_orders']}/2 active")
    orders = load(lambda: api.get("/orders", technician_id=me), []) if me else []

active = [o for o in orders if o["status"] in OPEN]
closed = [o for o in orders if o["status"] not in OPEN]

k1, k2, k3 = st.columns(3)
k1.html(c.kpi_tile("Open orders", str(len(active)), tone="accent"))
k2.html(c.kpi_tile("Leading", f"{sum(o['lead_technician_id'] == me for o in active)}/2",
                   hint="BR-02: at most 2 active orders"))
k3.html(c.kpi_tile("Overdue", str(sum(o["is_overdue"] for o in active)),
                   tone="alert" if any(o["is_overdue"] for o in active) else "neutral"))
st.write("")

if not active:
    st.html('<div class="col-empty" style="padding:2.5rem 1rem">No open orders right now.</div>')
else:
    cols = st.columns(3, gap="medium")
    for i, o in enumerate(sorted(active, key=lambda o: (not o["is_overdue"], OPEN.index(o["status"])))):
        with cols[i % 3]:
            role_tag = "Lead" if o["lead_technician_id"] == me else "Helper"
            st.html(f'<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:.35rem">'
                    f'{c.status_chip(o["status"])}<span class="tag tag--muted">{role_tag}</span></div>'
                    + c.order_card(o))
            st.button("Open order", key=f"w-open-{o['order_id']}", icon=":material/open_in_new:", type="tertiary",
                      on_click=open_order, args=(o["order_id"],))

if closed:
    with st.expander(f"Finished orders · {len(closed)}", icon=":material/history:"):
        for o in closed[:30]:
            st.html(f'<div style="display:flex;gap:.8rem;align-items:center;padding:.35rem 0;'
                    f'border-bottom:1px solid var(--line)">{c.plate_badge(o["plate_number"], "sm")}'
                    f'<span>{c.escape(o["brand"])} {c.escape(o["model"])}</span>'
                    f'<span class="muted mono">#{o["order_id"]}</span>'
                    f'<span style="margin-left:auto">{c.status_chip(o["status"])}</span></div>')
