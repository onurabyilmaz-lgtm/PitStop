"""PitStop client: login gate and role-based navigation (spec section 6).

Run from the client folder:  ..\\.venv\\Scripts\\python -m streamlit run app.py
"""
from pathlib import Path

import streamlit as st

from ui import components as c
from ui import theme
from ui.api import ApiClient, ApiFailure, current_user, logout

HERE = Path(__file__).parent

st.set_page_config(page_title="PitStop", page_icon=str(HERE / "static" / "mark.svg"),
                   layout="wide", initial_sidebar_state="expanded")
theme.apply()


# --- Login -----------------------------------------------------------------------------
def login_view() -> None:
    st.html("<style>[data-testid='stSidebar'],[data-testid='stSidebarCollapsedControl']{display:none}</style>")
    left, gap, right = st.columns([1.15, 0.12, 1], vertical_alignment="center")
    with left:
        st.html(
            '<section class="login-panel">'
            '<div><img src="app/static/logo.svg" alt="PitStop" height="32"></div>'
            '<div><h1>Every car in the bay,<br><em>one clear board.</em></h1>'
            '<p>Check-in, workshop orders, parts and invoices for the PitStop workshop in Istanbul.</p>'
            f'<ul><li>{c.icon("check")}Rules checked by the database, not by memory</li>'
            f'<li>{c.icon("check")}Stock moves the moment a part is used</li>'
            f'<li>{c.icon("check")}Invoices that always add up to the cent</li></ul></div>'
            '<div class="login-foot">Squad 12 · Database Systems I · Haliç University</div>'
            '</section>')
    with right:
        st.html('<p class="eyebrow">Workshop console</p>'
                '<h2 style="margin:.2rem 0 .3rem;font-size:1.6rem;font-weight:700">Sign in</h2>'
                '<p class="muted" style="margin:0 0 1rem">Use your staff account.</p>')
        notice = st.session_state.pop("login_notice", None)
        if notice:
            st.info(notice, icon=":material/schedule:")
        with st.form("login", border=False):
            username = st.text_input("Username", autocomplete="username")
            password = st.text_input("Password", type="password", autocomplete="current-password")
            submitted = st.form_submit_button("Sign in", type="primary", use_container_width=True)
        if submitted:
            if not username or not password:
                st.error("Enter your username and password.", icon=":material/error:")
                return
            try:
                with st.spinner("Signing in…"):
                    res = ApiClient().post("/auth/login", {"username": username, "password": password})
            except ApiFailure as e:
                st.error(e.message, icon=":material/error:")
                return
            st.session_state["token"] = res["token"]
            st.session_state["user"] = res["user"]
            st.rerun()
        st.caption("Demo accounts: advisor · manager · warehouse · accountant · technicians by first name "
                   "(kemal, volkan, ali riza …)")


if "token" not in st.session_state:
    login_view()
    st.stop()


# --- Navigation by role ----------------------------------------------------------------------
user = current_user()
role = user.get("role", "")


def page(file: str, title: str, icon: str, roles: set[str], default_for: set[str] = frozenset()):
    if role != "manager" and role not in roles:
        return None
    return st.Page(str(HERE / "views" / file), title=title, icon=icon,
                   default=role in default_for, url_path=file.removesuffix(".py"))


SECTIONS = {
    "Overview": [
        page("dashboard.py", "Dashboard", ":material/monitoring:", set(), {"manager"}),
    ],
    "Front desk": [
        page("checkin.py", "Vehicle check-in", ":material/login:", {"advisor"}),
        page("registration.py", "Customers & vehicles", ":material/badge:", {"advisor"}),
    ],
    "Workshop": [
        page("board.py", "Order board", ":material/view_kanban:", {"advisor", "accountant"}, {"advisor"}),
        page("work.py", "My work", ":material/construction:", {"technician"}, {"technician"}),
    ],
    "Stock": [
        page("stock.py", "Spare parts", ":material/inventory_2:", {"warehouse"}, {"warehouse"}),
    ],
    "Billing": [
        page("invoices.py", "Invoices & payments", ":material/receipt_long:", {"advisor", "accountant"},
             {"accountant"}),
    ],
    "Team": [
        page("technicians.py", "Technicians", ":material/engineering:", set()),
    ],
}
nav = st.navigation({k: [p for p in v if p] for k, v in SECTIONS.items() if any(v)})

st.logo(str(HERE / "static" / "logo.svg"), size="large", icon_image=str(HERE / "static" / "mark.svg"))
with st.sidebar:
    st.html(f'<div class="who"><div class="who__name">{c.escape(user.get("display_name", ""))}</div>'
            f'<div class="who__role">{c.escape(c.role_label(role))}</div></div>')
    if st.button("Sign out", icon=":material/logout:", use_container_width=True):
        logout()

nav.run()
