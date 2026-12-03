"""Injects style.css into the page (st.html with only a <style> block takes no layout space)."""
from functools import lru_cache
from pathlib import Path

import streamlit as st

from .components import icon_css


@lru_cache
def _css() -> str:
    return (Path(__file__).with_name("style.css")).read_text(encoding="utf-8") + "\n" + icon_css()


def apply() -> None:
    st.html(f"<style>{_css()}</style>")
