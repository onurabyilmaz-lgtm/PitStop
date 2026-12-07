"""Manager Dashboard: KPIs, revenue, workload, stock and receivables (Workshop Manager).

Charts follow the dataviz skill: one series each, so one validated colour (the accent) and no
legend (the title names the series); a hover tooltip on every mark; one y-axis; thin bars with
4px rounded data ends; recessive grid; a table view under each chart.
"""
from datetime import date, datetime
from html import escape

import altair as alt
import pandas as pd
import streamlit as st

from ui import components as c
from ui.actions import load, show_flash
from ui.api import ApiFailure, get_api

api = get_api()
show_flash()
ACCENT, INK, MUTED, GRID = "#C2410C", "#15171C", "#5B5F69", "#ECEBE6"
FONT = "Fira Sans"


def styled(chart: alt.Chart, height: int = 260) -> alt.Chart:
    return (chart.properties(height=height)
            .configure(font=FONT, background="transparent")
            .configure_view(stroke=None)
            .configure_axis(labelColor=MUTED, titleColor=MUTED, labelFontSize=11, titleFontSize=11,
                            gridColor=GRID, domain=False, tickColor=GRID, titleFontWeight=500)
            .configure_axisX(grid=False))


def panel_title(title: str, sub: str = "") -> None:
    st.html(f'<div style="margin:.2rem 0 .5rem"><div style="font-weight:600;font-size:1.02rem">{escape(title)}</div>'
            f'<div class="muted" style="font-size:.82rem">{escape(sub)}</div></div>')


today = date.today()
st.html(c.section_title("Workshop overview", f"{today:%A, %d %B %Y} · figures are calculated live from the database"))

s = load(lambda: api.get("/reports/summary"), {}) or {}
if s:
    tiles = [
        ("Open orders", str(s["open_orders"]), "in the workshop now", "accent"),
        ("Overdue", str(s["overdue_orders"]), "past estimated delivery", "alert" if s["overdue_orders"] else "good"),
        ("Ready for pickup", str(s["ready_for_pickup"]), "waiting for the customer", "good"),
        ("Unpaid", c.money(s["unpaid_total"]), "issued, not yet paid", "warn" if float(s["unpaid_total"]) else "good"),
        ("Revenue this month", c.money(s["revenue_this_month"]), "paid invoices, incl. VAT", "neutral"),
        ("Critical parts", str(s["critical_parts"]), "at or below reorder level", "alert" if s["critical_parts"] else "good"),
    ]
    for row in (tiles[:3], tiles[3:]):  # 3 per row: money values stay on one line
        for col, (label, value, hint, tone) in zip(st.columns(3), row):
            col.html(c.kpi_tile(label, value, hint=hint, tone=tone))
st.write("")

# --- revenue + technicians ---------------------------------------------------------------------------
left, right = st.columns([1.6, 1], gap="large")
with left, st.container(border=True):
    panel_title("Monthly revenue", "Paid invoices by month of payment, incl. VAT (business query Q4)")
    rev = load(lambda: api.get("/reports/revenue"), []) or []
    if rev:
        df = pd.DataFrame(rev)
        df["Month"] = pd.to_datetime(df["month"] + "-01")
        df["Gross"] = df["gross_revenue"].astype(float)
        df["Net"] = df["net_revenue"].astype(float)
        chart = alt.Chart(df).mark_bar(color=ACCENT, cornerRadiusTopLeft=4, cornerRadiusTopRight=4, size=26).encode(
            x=alt.X("yearmonth(Month):O", title=None, axis=alt.Axis(format="%b %Y", labelAngle=0)),
            y=alt.Y("Gross:Q", title="₺ gross", axis=alt.Axis(format="~s", tickCount=5)),
            tooltip=[alt.Tooltip("yearmonth(Month):T", title="Month", format="%B %Y"),
                     alt.Tooltip("Gross:Q", title="Gross (₺)", format=",.2f"),
                     alt.Tooltip("Net:Q", title="Net (₺)", format=",.2f"),
                     alt.Tooltip("paid_invoices:Q", title="Invoices")])
        st.altair_chart(styled(chart), width="stretch")
        with st.expander("Show data", icon=":material/table:"):
            st.dataframe(df[["month", "paid_invoices", "net_revenue", "vat", "gross_revenue"]], hide_index=True)
    else:
        st.caption("No paid invoices yet.")

with right, st.container(border=True):
    panel_title("Labor revenue by technician", "Invoiced labor, all time (Q1)")
    tech = load(lambda: api.get("/reports/technicians"), []) or []
    if tech:
        df = pd.DataFrame(tech)
        df["Revenue"] = df["labor_revenue_all_time"].astype(float)
        df["Last 30 days"] = df["labor_revenue_last_30_days"].astype(float)
        df["Hours"] = df["invoiced_hours_all_time"].astype(float)
        chart = alt.Chart(df).mark_bar(color=ACCENT, cornerRadiusTopRight=4, cornerRadiusBottomRight=4, size=14).encode(
            y=alt.Y("technician:N", sort="-x", title=None, axis=alt.Axis(labelLimit=140)),
            x=alt.X("Revenue:Q", title="₺", axis=alt.Axis(format="~s", tickCount=4)),
            tooltip=[alt.Tooltip("technician:N", title="Technician"), alt.Tooltip("specialty:N", title="Specialty"),
                     alt.Tooltip("Revenue:Q", title="All time (₺)", format=",.2f"),
                     alt.Tooltip("Last 30 days:Q", title="Last 30 days (₺)", format=",.2f"),
                     alt.Tooltip("Hours:Q", title="Invoiced hours", format=",.2f")])
        st.altair_chart(styled(chart, height=278), width="stretch")
        with st.expander("Show data", icon=":material/table:"):
            st.dataframe(df[["technician", "specialty", "labor_revenue_last_30_days", "labor_revenue_all_time",
                             "invoiced_hours_all_time"]], hide_index=True)

# --- open orders + receivables -----------------------------------------------------------------------
left, right = st.columns([1.6, 1], gap="large")
with left, st.container(border=True):
    panel_title("Open orders", "Overdue first (Q6)")
    rows = load(lambda: api.get("/reports/open-orders"), []) or []
    if rows:
        df = pd.DataFrame([{
            "Order": r["order_id"], "Plate": c.plate_text(r["plate_number"]), "Customer": r["customer"],
            "Type": r["order_type"], "Status": r["status"], "Due": str(r["estimated_delivery_date"]),
            "Days late": r["days_overdue"] or None, "Lead": r["lead_technician"]} for r in rows])
        st.dataframe(df, hide_index=True, height=300,
                     column_config={"Order": st.column_config.NumberColumn(format="#%d"),
                                    "Days late": st.column_config.NumberColumn(help="Days past the estimated delivery")})
    else:
        st.caption("No open orders.")

with right, st.container(border=True):
    panel_title("Receivables", "Unpaid invoices (Q9)")
    unpaid = load(lambda: api.get("/reports/unpaid"), {}) or {}
    if unpaid.get("invoices"):
        st.html(c.kpi_tile("Total outstanding", c.money(unpaid["total"]["total_outstanding"]),
                           hint=f"{unpaid['total']['unpaid_invoices']} invoice(s)", tone="warn"))
        for i in unpaid["invoices"]:
            st.html(f'<div style="display:flex;justify-content:space-between;gap:.6rem;padding:.45rem 0;'
                    f'border-bottom:1px solid var(--line);font-size:.88rem"><div><span class="mono">'
                    f'{escape(i["invoice_number"])}</span><br><span class="muted">{escape(i["customer"])} · '
                    f'{i["days_open"]} days</span></div><span class="mono" style="font-weight:600">'
                    f'{c.money(i["grand_total"])}</span></div>')
    else:
        st.caption("Every invoice is paid.")

# --- parts + insurance + fleet ------------------------------------------------------------------------
left, mid = st.columns([1.15, 1], gap="large")
with left, st.container(border=True):
    panel_title("Fastest-moving parts", "Top 10 by units used, cancelled orders excluded (Q2)")
    parts = load(lambda: api.get("/reports/parts"), []) or []
    if parts:
        df = pd.DataFrame(parts)
        df["Units"] = df["units_used"].astype(int)
        chart = alt.Chart(df).mark_bar(color=ACCENT, cornerRadiusTopRight=4, cornerRadiusBottomRight=4, size=12).encode(
            y=alt.Y("part_name:N", sort="-x", title=None, axis=alt.Axis(labelLimit=170)),
            x=alt.X("Units:Q", title="Units used", axis=alt.Axis(tickMinStep=1, tickCount=5)),
            tooltip=[alt.Tooltip("part_code:N", title="Code"), alt.Tooltip("part_name:N", title="Part"),
                     alt.Tooltip("Units:Q", title="Units used"), alt.Tooltip("orders:Q", title="Orders"),
                     alt.Tooltip("stock_now:Q", title="In stock now")])
        st.altair_chart(styled(chart, height=300), width="stretch")
        with st.expander("Show data", icon=":material/table:"):
            st.dataframe(df[["part_code", "part_name", "category", "units_used", "orders", "stock_now",
                             "critical_stock_threshold"]], hide_index=True)

with mid:
    with st.container(border=True):
        panel_title("Insurance work", "Damage Repair per insurer (Q10)")
        ins = load(lambda: api.get("/reports/insurance"), []) or []
        if ins:
            st.dataframe(pd.DataFrame([{
                "Insurer": r["insurance_company"], "Orders": r["damage_orders"], "Open claims": r["open_claims"],
                "Invoiced": float(r["invoiced_total"]), "Paid": float(r["paid_total"])} for r in ins]),
                hide_index=True, column_config={"Invoiced": st.column_config.NumberColumn(format="₺%.2f"),
                                                "Paid": st.column_config.NumberColumn(format="₺%.2f")})
    with st.container(border=True):
        panel_title("Fleet customers", "Vehicles in the workshop now (Q3)")
        fleet = load(lambda: api.get("/reports/fleet"), []) or []
        for f in fleet:
            st.html(f'<div style="display:flex;justify-content:space-between;padding:.35rem 0;'
                    f'border-bottom:1px solid var(--line);font-size:.88rem"><span>{escape(f["company_name"])}</span>'
                    f'<span class="mono">{f["vehicles_in_workshop"]} / {f["fleet_size"]}</span></div>')
        st.write("")
        if fleet:
            pick = st.selectbox("Export service history", fleet, format_func=lambda f: f["company_name"],
                                help="Fleet customers do not log in; send them this file instead.")
            try:
                data = api.get_bytes(f"/customers/{pick['customer_id']}/history", format="csv")
            except ApiFailure as e:
                st.error(e.message, icon=":material/error:")
            else:
                slug = "".join(ch for ch in pick["company_name"].lower() if ch.isalnum())[:24]
                st.download_button("Download CSV", data, file_name=f"history-{slug}-{datetime.now():%Y%m%d}.csv",
                                   mime="text/csv", icon=":material/download:", width="stretch")
