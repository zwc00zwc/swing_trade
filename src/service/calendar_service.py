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


def differences(old, days):
    new = [(d, state) for d, state in days.items() if d not in old]
    changed = [(d, state) for d, state in days.items() if d in old and old[d] != state]
    return new, changed


def write(conn, days):
    today = datetime.now(TZ).date()
    start = year_start(today)
    if not days or min(days) != start or max(days) != today or len(days) != (today-start).days + 1:
        raise ValueError("incomplete calendar range")
    calendar.lock(conn)
    old = calendar.read_window(conn, start, today)
    if today in old:  # Another process completed while the API request was in flight.
        return None
    new, changed = differences(old, days)
    calendar.insert(conn, new)
    calendar.update(conn, changed)
    if calendar.read_window(conn, start, today) != days:
        raise RuntimeError("calendar verification failed")
    removed = calendar.prune(conn, start)
    return len(new), len(changed), removed


def run(root, apply, init):
    connect = connection_factory()
    today = datetime.now(TZ).date()
    with connect() as conn:
        exists = calendar.table_exists(conn)
        if exists and today in calendar.read_window(conn, today, today):
            print(today, "already recorded, skipped")
            return
        if not exists and not init:
            raise ValueError("missing trade_calendar, use --init --apply")
        items, fetched_day = fetch_days(root)
        if fetched_day != today:
            raise ValueError("retry after midnight")
        days = normalize(items, today)
        print(min(days), today, "open", sum(days.values()), "closed", len(days)-sum(days.values()))
        if not apply:
            old = calendar.read_window(conn, min(days), today)
            new, changed = differences(old, days)
            print("preview insert", len(new), "update", len(changed))
            return
        with conn.transaction():
            if init:
                calendar.initialize(conn)
            result = write(conn, days)
    if result is None:
        print(today, "already recorded, skipped")
        return
    inserted, updated, removed = result
    with connect() as conn:
        if calendar.read_window(conn, min(days), max(days)) != days:
            raise RuntimeError("post-commit verification failed")
    print("inserted", inserted, "updated", updated, "deleted", removed, "verified", len(days))
