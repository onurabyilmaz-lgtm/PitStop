"""Running API calls from widgets: errors next to the form, success as a toast that survives st.rerun()."""
from typing import Any, Callable

import streamlit as st

from .api import ApiFailure, logout

FLASH_KEY = "_flash"


def flash(message: str, icon: str = ":material/check_circle:") -> None:
    st.session_state[FLASH_KEY] = (message, icon)


def show_flash() -> None:
    item = st.session_state.pop(FLASH_KEY, None)
    if item:
        st.toast(item[0], icon=item[1])


def attempt(fn: Callable[[], Any], slot=None) -> Any | None:
    """Run an API call; on failure show the readable message in `slot` (or here) and return None."""
    try:
        return fn()
    except ApiFailure as e:
        if e.status == 401:
            logout("Your session has expired. Please sign in again.")
        (slot or st).error(e.message, icon=":material/error:")
        return None


def load(fn: Callable[[], Any], default: Any = None) -> Any:
    """Read data for a page; a failure is shown once at the top and the page keeps rendering."""
    try:
        return fn()
    except ApiFailure as e:
        if e.status == 401:
            logout("Your session has expired. Please sign in again.")
        st.error(e.message, icon=":material/cloud_off:")
        return default
