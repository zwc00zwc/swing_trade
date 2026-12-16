from datetime import datetime, timedelta

from src.common.clock import TZ, milliseconds
from src.domain.daily_bar import BarError, DailyBar, number

PRICES = ("open_price", "high_price", "low_price", "close_price")


def normalize(payload, stocks, start, end, calendar):
    if payload.get("interval") != "1d" or payload.get("adjust") != "forward":
        raise BarError("expected forward-adjusted daily bars")
    rows, seen, dates, issues = {}, set(), set(), []
    for group in payload["item"]:
        symbol = group["thscode"]
        if symbol not in stocks or symbol in seen:
            raise BarError("unexpected or duplicate symbol")
        seen.add(symbol)
        stock = stocks[symbol]
        if not group["item"]:
            issues.append(f"empty {symbol}")
        for bar in group["item"]:
            stamp = bar["date_ms"]
            if type(stamp) is not int:
                raise BarError(f"invalid date_ms {symbol}")
            day = datetime.fromtimestamp(stamp / 1000, TZ).date()
            key = stock.id, day
            if (key in dates or not start <= day <= end or not stock.active(day)
                    or day.weekday() >= 5 or calendar.get(day) is False):
                raise BarError(f"duplicate or invalid date {symbol} {day}")
            dates.add(key)
            volume = int(number(bar["volume"], 0))
            amount = number(bar["turnover"], 4)
            if volume == 0 and amount == 0:
                issues.append(f"no trades {symbol} {day}")
                continue
            prices = tuple(number(bar[field], 6) for field in PRICES)
            row = DailyBar(stock.code, stock.exchange, *prices, volume, amount)
            row.validate()
            rows[key] = row
    issues.extend(f"missing group {s}" for s in stocks if s not in seen)
    return rows, issues


def fetch_rows(fetch, group, start, end, calendar):
    payload = fetch(list(group), milliseconds(start), milliseconds(end + timedelta(days=1))-1,
                    interval="1d", adjust="forward")
    return normalize(payload, group, start, end, calendar)
