"""Create api/accounts.json with the demo accounts (one per role + one per technician).

All accounts use DEMO_PASSWORD from .env. The file is git-ignored.
Usage:  .venv/Scripts/python api/scripts/make_accounts.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.auth import hash_password  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.db import fetch_all  # noqa: E402

TR = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")

STAFF = [
    ("advisor", "Selin Aksoy", "advisor"),
    ("manager", "Murat Demir", "manager"),
    ("warehouse", "Hakan Yıldız", "warehouse"),
    ("accountant", "Zeynep Kaya", "accountant"),
]


def username_for(first_name: str) -> str:
    return "".join(ch for ch in first_name.translate(TR).lower() if ch.isalnum())


def main() -> None:
    s = get_settings()
    if not s.demo_password:
        sys.exit("DEMO_PASSWORD is empty in .env")
    accounts = [{"username": u, "display_name": n, "role": r, "technician_id": None,
                 "password_hash": hash_password(s.demo_password)} for u, n, r in STAFF]
    for t in fetch_all("SELECT technician_id, first_name, last_name FROM Technician ORDER BY technician_id"):
        accounts.append({"username": username_for(t["first_name"]),
                         "display_name": f"{t['first_name']} {t['last_name']}",
                         "role": "technician", "technician_id": t["technician_id"],
                         "password_hash": hash_password(s.demo_password)})
    s.accounts_path.write_text(json.dumps(accounts, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(accounts)} accounts written to {s.accounts_path}")
    for a in accounts:
        print(f"  {a['username']:<12} {a['role']}")


if __name__ == "__main__":
    main()
