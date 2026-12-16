from datetime import date, datetime, timedelta
import sys
from unittest.mock import Mock

import pytest

from scripts import cli
from src.repository.postgres.calendar import DDL
from src.repository.postgres.export import is_trading_day
from src.service import calendar_service as calendar
from src.service.calendar_service import normalize


def sample():
    start = date(2025, 12, 16)
    days = (start + timedelta(days=i) for i in range(366))
    return [{"date": d.strftime("%Y%m%d"),
             "date_ms": int(datetime(d.year, d.month, d.day, tzinfo=calendar.TZ).timestamp()*1000)}
            for d in days if d.weekday() < 5 and d != date(2026, 1, 1)]


def test_calendar_window():
    today = date(2026, 12, 16)
    days = normalize(sample(), today)
    assert len(days) == 365 and min(days) == date(2025, 12, 17)
    assert not days[date(2026, 12, 13)] and days[today]


def test_calendar_boundaries():
    first = calendar.year_start
    assert first(date(2024, 2, 29)) == date(2023, 3, 1)
    assert first(date(2025, 2, 28)) == date(2024, 2, 29)
    assert first(date(2026, 1, 1)) == date(2025, 1, 2)


def test_verify_before_pruning():
    today = datetime.now(calendar.TZ).date()
    first = calendar.year_start(today)
    days = {first + timedelta(days=i): False for i in range((today-first).days+1)}
    conn = Mock()
    cursor = conn.execute.return_value
    cursor.fetchall.side_effect = [list(days.items()), []]
    with pytest.raises(RuntimeError):
        calendar.write(conn, days)
    assert not any("DELETE" in call.args[0] for call in conn.execute.call_args_list)
    cursor.fetchall.side_effect = [list(days.items()), list(days.items())]
    cursor.rowcount = 1
    assert calendar.write(conn, days) == (0, 1)
    conn.cursor.assert_not_called()
    conn.execute.assert_called_with("DELETE FROM public.trade_calendar WHERE calendar_date < %s", (first,))


def test_reject_invalid_calendar():
    items = sample()
    for invalid in ([], items[:10], items + items[:1], items[20:]):
        with pytest.raises(ValueError):
            normalize(invalid, date(2026, 12, 16))
    items[0]["date_ms"] = 0
    with pytest.raises(ValueError):
        normalize(items, date(2026, 12, 16))


def test_calendar_state():
    conn = Mock()
    conn.execute.return_value.fetchone.side_effect = [(True,), (False,), None]
    day = date(2026, 12, 16)
    assert is_trading_day(conn, day)
    assert not is_trading_day(conn, day)
    with pytest.raises(ValueError, match="日历未知"):
        is_trading_day(conn, day)


def test_closed_day_skips_screen(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["swing-trade", "daily", "--postgres"])
    monkeypatch.setattr(cli, "export", lambda day: {"skipped": True})
    screen = Mock()
    monkeypatch.setattr(cli, "screen", screen)
    cli.main()
    screen.assert_not_called()
    assert '"skipped": true' in capsys.readouterr().out


def test_ddl_matches_initial_schema():
    sql = DDL.read_text(encoding="utf8").strip()
    assert sql in (DDL.parents[1] / "stock_schema.sql").read_text(encoding="utf8")
