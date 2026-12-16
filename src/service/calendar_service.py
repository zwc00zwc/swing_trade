from datetime import date, datetime, timedelta

from src.common.clock import TZ
from src.domain.trade_calendar import TradeCalendarDay
from src.repository.hithink.calendar import fetch_days, parse_day
from src.repository.postgres import calendar
from src.repository.postgres.connection import connection_factory


def year_start(today):
    """Exclude last year's corresponding date, clamped for leap days."""
    try:
        anniversary = today.replace(year=today.year - 1)
    except ValueError:
        anniversary = date(today.year - 1, 2, 28)
    return anniversary + timedelta(days=1)


def normalize(items, today):
    start_date = year_start(today)
    start = start_date - timedelta(days=1)  # Provider includes the anniversary.
    opened = set()
    for item in items:
        day = parse_day(item)
        if not start <= day <= today or day in opened or day.weekday() >= 5:
            raise ValueError("invalid calendar item")
        opened.add(day)
    # Reject implausible annual snapshots before inferring any closed dates.
    if not 210 <= len(opened) <= 263:
        raise ValueError("unexpected trading day count")
    boundaries = [start - timedelta(days=1), *sorted(opened), today + timedelta(days=1)]
    if any((b - a).days > 16 for a, b in zip(boundaries, boundaries[1:])):
        raise ValueError("calendar gap")
    days = (start_date + timedelta(days=i) for i in range((today - start_date).days + 1))
    return dict(TradeCalendarDay(d, d in opened) for d in days)


def write(conn, days):
    today = datetime.now(TZ).date()
    start = year_start(today)
    if not days or min(days) != start or max(days) != today or len(days) != (today-start).days + 1:
        raise ValueError("incomplete calendar range")
    calendar.lock(conn)
    old = calendar.read_window(conn, start, today)
    conflicts = [day for day, state in old.items() if days[day] != state]
    if conflicts:
        raise ValueError(f"calendar conflict: {conflicts}")
    new = [(d, state) for d, state in days.items() if d not in old]
    calendar.insert(conn, new)
    if calendar.read_window(conn, start, today) != days:
        raise RuntimeError("calendar verification failed")
    removed = calendar.prune(conn, start)
    return len(new), removed


def run(root, apply, init):
    days = normalize(*fetch_days(root))
    print(min(days), max(days), "open", sum(days.values()), "closed", len(days)-sum(days.values()))
    if not apply:
        return
    connect = connection_factory()
    with connect() as conn, conn.transaction():
        if init:
            calendar.initialize(conn)
        changed, removed = write(conn, days)
    with connect() as conn:
        if calendar.read_window(conn, min(days), max(days)) != days:
            raise RuntimeError("post-commit verification failed")
    print("inserted", changed, "deleted", removed, "verified", len(days))
