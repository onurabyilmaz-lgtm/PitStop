"""HTTP client for the PitStop API. Every error becomes an ApiFailure with a readable message."""
import os
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")
DEFAULT_URL = os.getenv("API_URL", "http://127.0.0.1:8000")
TIMEOUT = 15


class ApiFailure(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


class ApiClient:
    def __init__(self, base_url: str = DEFAULT_URL, token: str | None = None):
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.session = requests.Session()

    def _call(self, method: str, path: str, **kw) -> requests.Response:
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        try:
            r = self.session.request(method, self.base_url + path, headers=headers, timeout=TIMEOUT, **kw)
        except requests.RequestException:
            raise ApiFailure(0, "OFFLINE", "The PitStop service is not reachable. Is the API running?")
        if not r.ok:
            try:
                body = r.json()
                raise ApiFailure(r.status_code, body.get("code", "ERROR"),
                                 body.get("message") or "The request could not be completed.")
            except ValueError:
                raise ApiFailure(r.status_code, "ERROR", f"The service answered with an error ({r.status_code}).")
        return r

    def _json(self, r: requests.Response) -> Any:
        if r.status_code == 204 or not r.content:
            return None
        return r.json()

    def get(self, path: str, **params) -> Any:
        params = {k: v for k, v in params.items() if v is not None and v != ""}
        return self._json(self._call("GET", path, params=params))

    def get_bytes(self, path: str, **params) -> bytes:
        return self._call("GET", path, params=params).content

    def post(self, path: str, json: dict | None = None) -> Any:
        return self._json(self._call("POST", path, json=json or {}))

    def patch(self, path: str, json: dict) -> Any:
        return self._json(self._call("PATCH", path, json=json))

    def delete(self, path: str) -> Any:
        return self._json(self._call("DELETE", path))


# --- Streamlit session helpers ---------------------------------------------------
def get_api() -> ApiClient:
    import streamlit as st
    return ApiClient(DEFAULT_URL, st.session_state.get("token"))


def current_user() -> dict:
    import streamlit as st
    return st.session_state.get("user") or {}


def logout(message: str | None = None) -> None:
    import streamlit as st
    for key in list(st.session_state.keys()):
        del st.session_state[key]
    st.query_params.clear()  # an open ?order= / ?invoice= must not carry over to the next user
    if message:
        st.session_state["login_notice"] = message
    st.rerun()


def handle(e: ApiFailure) -> None:
    """Show an API failure where it happened; an expired session goes back to the login page."""
    import streamlit as st
    if e.status == 401:
        logout("Your session has expired. Please sign in again.")
    st.error(e.message, icon=":material/error:")
