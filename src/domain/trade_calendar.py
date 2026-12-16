from datetime import date
from typing import NamedTuple


class TradeCalendarDay(NamedTuple):
    calendar_date: date
    is_open: bool
