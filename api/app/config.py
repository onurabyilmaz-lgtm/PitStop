"""Settings read from the repository-root .env file (never committed)."""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import os

from dotenv import load_dotenv

REPO = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    db_host: str
    db_port: int
    db_user: str
    db_password: str
    db_name: str
    jwt_secret: str
    accounts_path: Path
    demo_password: str


MIN_SECRET_LENGTH = 32


@lru_cache
def get_settings() -> Settings:
    load_dotenv(REPO / ".env")
    secret = os.getenv("JWT_SECRET", "")
    if len(secret) < MIN_SECRET_LENGTH:
        # An empty or short secret would let anyone sign their own tokens.
        raise RuntimeError(f"JWT_SECRET in .env must have at least {MIN_SECRET_LENGTH} characters")
    return Settings(
        db_host=os.getenv("DB_HOST", "127.0.0.1"),
        db_port=int(os.getenv("DB_PORT", "3307")),
        db_user=os.environ["DB_USER"],
        db_password=os.environ["DB_PASSWORD"],
        db_name=os.getenv("DB_NAME", "pitstop"),
        jwt_secret=secret,
        accounts_path=Path(os.getenv("ACCOUNTS_PATH", REPO / "api" / "accounts.json")),
        demo_password=os.getenv("DEMO_PASSWORD", ""),
    )
