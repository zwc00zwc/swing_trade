from datetime import datetime

from src.common.clock import TZ
from .client import load_client


def fetch_days(root):
    client = load_client(root)
    day = datetime.now(TZ).date()
    items = client.calendar_trading_days()
    if datetime.now(TZ).date() != day:
        raise ValueError("retry after midnight")
    return items, day


def parse_day(item):
    day = datetime.strptime(item["date"], "%Y%m%d").date()
    stamp = datetime.fromtimestamp(item["date_ms"] / 1000, TZ).date()
    if day != stamp:
        raise ValueError("calendar date mismatch")
    return day
