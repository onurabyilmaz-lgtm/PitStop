"""Order Board & Order Detail (Service Advisor, Workshop Manager; Accounting reads)."""
import pandas as pd
import streamlit as st

from ui import components as c
from ui import order_detail
from ui.actions import load, show_flash
from ui.api import current_user, get_api

api, user = get_api(), current_user()
show_flash()
COLUMNS = ("Pending", "In Progress", "Testing", "Ready")


def open_order(order_id: int) -> None:
    st.query_params["order"] = str(order_id)


def close_order() -> None:
    st.query_params.pop("order", None)


selected = st.query_params.get("order")
if selected:
    st.button("Back to board", icon=":material/arrow_back:", type="tertiary", on_click=close_order)
    order_detail.render(api, int(selected), user, lines_editable=user.get("role") in ("advisor", "manager"))
    st.stop()

st.html(c.section_title("Order board", "Every open order by stage. Overdue orders carry a red edge."))

orders = load(lambda: api.get("/orders"), []) or []
techs = load(lambda: api.get("/technicians"), []) or []

f1, f2, f3 = st.columns([2, 1.4, 1], vertical_alignment="bottom")
q = f1.text_input("Search", placeholder="Plate, customer or company", label_visibility="collapsed")
tech_names = {t["technician_id"]: f"{t['first_name']} {t['last_name']}" for t in techs}
lead = f2.selectbox("Lead technician", [None, *tech_names], format_func=lambda t: "All technicians" if t is None
                    else tech_names[t], label_visibility="collapsed")
overdue_only = f3.toggle("Overdue only")


def keep(o: dict) -> bool:
    if lead and o["lead_technician_id"] != lead:
        return False
    if overdue_only and not o["is_overdue"]:
        return False
    if q:
        needle = q.replace(" ", "").lower()
        hay = f"{o['plate_number']}{o['customer_name']}".replace(" ", "").lower()
        return needle in hay
    return True


visible = [o for o in orders if keep(o)]
open_orders = [o for o in visible if o["status"] in COLUMNS]
overdue = sum(1 for o in open_orders if o["is_overdue"])

k1, k2, k3, k4 = st.columns(4)
k1.html(c.kpi_tile("Open orders", str(len(open_orders)), tone="accent"))
k2.html(c.kpi_tile("Overdue", str(overdue), hint="past estimated delivery", tone="alert" if overdue else "neutral"))
k3.html(c.kpi_tile("Ready for pickup", str(sum(o["status"] == "Ready" for o in open_orders)), tone="good"))
k4.html(c.kpi_tile("In testing", str(sum(o["status"] == "Testing" for o in open_orders))))
st.write("")

board, closed = st.tabs([":material/view_kanban: Board", ":material/history: Delivered & cancelled"])
with board:
    cols = st.columns(len(COLUMNS), gap="medium")
    for col, status in zip(cols, COLUMNS):
        items = sorted((o for o in open_orders if o["status"] == status),
                       key=lambda o: (not o["is_overdue"], -o["days_open"]))
        with col:
            st.html(f'<div class="col-head">{c.status_chip(status)}'
                    f'<span class="col-head__count">{len(items)}</span></div>')
            if not items:
                st.html('<div class="col-empty">Nothing here</div>')
            for o in items:
                st.html(c.order_card(o))
                st.button("Open order", key=f"open-{o['order_id']}", icon=":material/open_in_new:",
                          type="tertiary", on_click=open_order, args=(o["order_id"],))

with closed:
    done = [o for o in visible if o["status"] not in COLUMNS]
    if not done:
        st.caption("No delivered or cancelled orders match the filters.")
    else:
        df = pd.DataFrame([{
            "Order": o["order_id"], "Plate": c.plate_text(o["plate_number"]), "Vehicle": f"{o['brand']} {o['model']}",
            "Customer": o["customer_name"], "Type": o["order_type"], "Status": o["status"],
            "Checked in": str(o["check_in_at"])[:10], "Delivered": str(o["delivered_at"] or "")[:10],
            "Invoice": o.get("invoice_number") or "",
        } for o in done])
        st.caption("Select a row to open the order.")
        event = st.dataframe(df, hide_index=True, on_select="rerun", selection_mode="single-row",
                             key="closed-table", column_config={"Order": st.column_config.NumberColumn(format="#%d")})
        if event.selection.rows:
            open_order(int(df.iloc[event.selection.rows[0]]["Order"]))
            st.rerun()
