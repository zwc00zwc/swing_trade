import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FINANCIAL_API_ROOT = Path(os.getenv("FINANCIAL_API_ROOT", "D:/github/Financial-API"))


def data_dir():
    return Path(os.getenv("SWING_DATA_DIR", ROOT / "data")).resolve()


def database_url():
    return os.getenv("SWING_DATABASE_URL")
