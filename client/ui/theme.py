"""Injects style.css into the page (st.html with only a <style> block takes no layout space)."""
from pathlib import Path

import streamlit as st

from .components import icon_css

CSS_FILE = Path(__file__).with_name("style.css")


def apply() -> None:
    # Read on every run (a few KB): style edits show up without restarting the server.
    st.html(f"<style>{CSS_FILE.read_text(encoding='utf-8')}\n{icon_css()}</style>")
