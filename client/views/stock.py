"""Spare Part Stock (Warehouse / Parts Manager)."""
from decimal import Decimal
from html import escape

import pandas as pd
import streamlit as st

from ui import components as c
from ui.actions import attempt, flash, load, show_flash
from ui.api import ApiFailure, get_api

api = get_api()
show_flash()
CATEGORIES = ["Brake", "Filter", "Fluid", "Electrical", "Body"]

st.html(c.section_title("Spare parts", "Catalog, stock levels and receiving. Stock also moves when parts are used "
                                       "on an order (BR-05) or returned by a cancellation (BR-07)."))

parts = load(lambda: api.get("/parts"), []) or []
critical = [p for p in parts if p["is_critical"]]
value = sum(Decimal(str(p["unit_price"])) * p["stock_quantity"] for p in parts)

k1, k2, k3, k4 = st.columns(4)
k1.html(c.kpi_tile("Parts in catalog", str(len(parts)), tone="accent"))
k2.html(c.kpi_tile("At or below critical", str(len(critical)), hint="BR-05 warning list",
                   tone="alert" if critical else "good"))
k3.html(c.kpi_tile("Units on hand", f"{sum(p['stock_quantity'] for p in parts):,}"))
k4.html(c.kpi_tile("Stock value", c.money(value), hint="at current unit prices"))

if critical:
    names = ", ".join(f"{escape(p['part_name'])} ({p['stock_quantity']}/{p['critical_stock_threshold']})"
                      for p in critical[:6])
    more = f" and {len(critical) - 6} more" if len(critical) > 6 else ""
    st.html(f'<div class="banner banner--warn" style="margin:1rem 0 .4rem">{c.icon("alert")}<div>'
            f'<b>{len(critical)} part(s) need reordering.</b> {names}{more}</div></div>')
st.write("")

table, side = st.columns([1.75, 1], gap="large")
with table:
    f1, f2 = st.columns([1.3, 2], vertical_alignment="bottom")
    q = f1.text_input("Search parts", placeholder="Code or name", label_visibility="collapsed")
    cats = f2.pills("Category", CATEGORIES, selection_mode="multi", label_visibility="collapsed")
    only_critical = st.toggle("Only critical parts")
    rows = [p for p in parts
            if (not q or q.lower() in f"{p['part_code']} {p['part_name']}".lower())
            and (not cats or p["category"] in cats) and (not only_critical or p["is_critical"])]
    df = pd.DataFrame([{
        "id": p["part_id"], "Code": p["part_code"], "Part": p["part_name"], "Category": p["category"],
        "Unit price": float(p["unit_price"]), "Stock": p["stock_quantity"], "Critical at": p["critical_stock_threshold"],
        "Status": "Reorder" if p["is_critical"] else "OK", "Used on orders": p["times_used"],
    } for p in rows])
    if df.empty:
        st.caption("No parts match the filters.")
    else:
        st.dataframe(
            df, hide_index=True, height=520, column_order=["Code", "Part", "Category", "Unit price", "Stock",
                                                           "Critical at", "Status", "Used on orders"],
            column_config={
                "Unit price": st.column_config.NumberColumn(format="₺%.2f"),
                "Stock": st.column_config.ProgressColumn(
                    format="%d", min_value=0, max_value=max(int(df["Stock"].max()), 1),
                    help="Units on hand"),
                "Status": st.column_config.TextColumn(help="Reorder = at or below the critical level (BR-05)"),
            })

with side:
    # Options are ids under a fixed key: the label carries the stock count, which changes after saving.
    by_id = {p["part_id"]: p for p in parts}
    picked = st.selectbox("Part", list(by_id), index=None, placeholder="Choose a part to work on", key="stock_part",
                          format_func=lambda i: f"{by_id[i]['part_code']} · {by_id[i]['part_name']} "
                                                f"({by_id[i]['stock_quantity']} in stock)")
    part = by_id.get(picked)
    receive, edit, new, remove = st.tabs(["Receive", "Edit", "New part", "Delete"])
    with receive:
        with st.form("stock-in", border=False, clear_on_submit=True):
            qty = st.number_input("Units received", min_value=1, max_value=100_000, value=10, step=1)
            go = st.form_submit_button("Add to stock", type="primary", icon=":material/move_to_inbox:",
                                       width="stretch", disabled=part is None)
        slot = st.empty()
        if go and part and attempt(lambda: api.post(f"/parts/{part['part_id']}/stock-in",
                                                    {"quantity": int(qty)}), slot):
            flash(f"{qty} × {part['part_name']} received.")
            st.rerun()
        if part is None:
            st.caption("Choose a part above.")
    with edit:
        if part is None:
            st.caption("Choose a part above.")
        else:
            with st.form(f"edit-part-{part['part_id']}", border=False):
                name = st.text_input("Name", value=part["part_name"], max_chars=100)
                a, b = st.columns(2)
                price = a.number_input("Unit price (₺)", min_value=0.0, value=float(part["unit_price"]), step=10.0,
                                       format="%.2f", help="New orders copy this price; old lines keep theirs (D7).")
                threshold = b.number_input("Critical level", min_value=0, value=int(part["critical_stock_threshold"]))
                category = st.selectbox("Category", CATEGORIES, index=CATEGORIES.index(part["category"]))
                go = st.form_submit_button("Save part", type="primary", width="stretch")
            slot = st.empty()
            if go and attempt(lambda: api.patch(f"/parts/{part['part_id']}", {
                    "part_name": name.strip(), "unit_price": round(price, 2),
                    "critical_stock_threshold": int(threshold), "category": category}), slot):
                flash("Part saved.")
                st.rerun()
    with new:
        with st.form("new-part", border=False, clear_on_submit=True):
            a, b = st.columns([1, 1.6])
            code = a.text_input("Part code *", max_chars=20)
            name = b.text_input("Name *", max_chars=100)
            category = st.selectbox("Category *", CATEGORIES)
            a, b, d = st.columns(3)
            price = a.number_input("Unit price (₺) *", min_value=0.0, step=10.0, format="%.2f")
            stock = b.number_input("Opening stock", min_value=0, value=0)
            threshold = d.number_input("Critical level", min_value=0, value=5)
            go = st.form_submit_button("Create part", type="primary", width="stretch")
        slot = st.empty()
        if go:
            if not code.strip() or not name.strip():
                slot.error("Enter the part code and name.", icon=":material/error:")
            elif attempt(lambda: api.post("/parts", {
                    "part_code": code.strip(), "part_name": name.strip(), "category": category,
                    "unit_price": round(price, 2), "stock_quantity": int(stock),
                    "critical_stock_threshold": int(threshold)}), slot):
                flash(f"Part {code.strip()} created.")
                st.rerun()
    with remove:
        if part is None:
            st.caption("Choose a part above.")
        elif part["times_used"]:
            st.info(f"{part['part_name']} is on {part['times_used']} order line(s), so it stays in the catalog "
                    "for the service history.", icon=":material/lock:")
        else:
            st.caption("Only a part that was never used on an order can be deleted.")
            confirm = st.checkbox(f"Yes, delete {part['part_code']}")
            slot = st.empty()
            if st.button("Delete part", icon=":material/delete:", disabled=not confirm, width="stretch"):
                try:
                    api.delete(f"/parts/{part['part_id']}")  # 204: nothing to return
                except ApiFailure as e:
                    slot.error(e.message, icon=":material/error:")
                else:
                    flash(f"Part {part['part_code']} deleted.")
                    st.rerun()
