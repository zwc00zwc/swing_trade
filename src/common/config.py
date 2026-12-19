import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FINANCIAL_API_ROOT = Path(os.getenv("FINANCIAL_API_ROOT", "D:/github/Financial-API"))


def data_dir():
    return Path(os.getenv("SWING_DATA_DIR", ROOT / "data")).resolve()


def database_url():
    return os.getenv("SWING_DATABASE_URL")


def sync_database_url():
    """Only the three sync jobs may use the local writer connection."""
    if dsn := database_url():
        return dsn
    try:
        return (ROOT / ".env.sync").read_text(encoding="utf-8-sig").strip() or None
    except FileNotFoundError:
        return None
