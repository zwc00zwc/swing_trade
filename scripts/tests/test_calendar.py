from datetime import date, datetime, timedelta
import sys
from unittest.mock import MagicMock, Mock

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


@pytest.fixture
def connection(monkeypatch):
    conn = MagicMock()
    conn.__enter__.return_value = conn
    monkeypatch.setattr(calendar, "connection_factory", lambda: lambda: conn)
    return conn


@pytest.mark.parametrize("state", [True, False])
@pytest.mark.parametrize("apply", [False, True])
def test_today_skips_without_external_request(connection, monkeypatch, state, apply):
    today = datetime.now(calendar.TZ).date()
    connection.execute.return_value.fetchall.return_value = [(today, state)]
    fetch = Mock()
    monkeypatch.setattr(calendar, "fetch_days", fetch)
    calendar.run(None, apply, False)
    fetch.assert_not_called()
    connection.transaction.assert_not_called()
    assert connection.execute.call_args.args[1] == (today, today)


@pytest.mark.parametrize("mode", ["apply", "preview", "rollback", "concurrent", "init"])
def test_calendar_transaction(connection, monkeypatch, mode):
    conn = connection
    today = datetime.now(calendar.TZ).date()
    first = calendar.year_start(today)
    days = {first + timedelta(days=i): False for i in range((today-first).days+1)}
    days[first] = True
    old = dict(days)
    del old[today]
    old[first] = False
    monkeypatch.setattr(calendar, "fetch_days", lambda root: ([], today))
    monkeypatch.setattr(calendar, "normalize", lambda items, day: days)
    cursor = conn.execute.return_value
    if mode == "init":
        cursor.fetchone.return_value = (None,)
        cursor.fetchall.side_effect = [[], list(days.items()), list(days.items())]
    else:
        cursor.fetchall.side_effect = [
            [], list(days.items()) if mode == "concurrent" else list(old.items()),
            [] if mode == "rollback" else list(days.items()), list(days.items())]
    if mode == "rollback":
        with pytest.raises(RuntimeError, match="verification failed"):
            calendar.run(None, True, False)
        assert conn.transaction.return_value.__exit__.call_args.args[0] is RuntimeError
    else:
        calendar.run(None, mode != "preview", mode == "init")
    writes = conn.cursor.return_value.__enter__.return_value.executemany.call_args_list
    deletes = [c for c in conn.execute.call_args_list if "DELETE" in c.args[0]]
    if mode in ("preview", "concurrent"):
        assert not writes and not deletes
        return
    if mode == "init":
        assert len(writes) == 1 and dict(writes[0].args[1]) == days
        assert any("CREATE TABLE" in c.args[0] for c in conn.execute.call_args_list)
    else:
        assert len(writes) == 2
        assert "INSERT" in writes[0].args[0] and writes[0].args[1] == [(today, False)]
        assert "UPDATE" in writes[1].args[0] and writes[1].args[1] == [(True, first, True)]
    if mode == "rollback":
        assert not deletes
    else:
        assert len(deletes) == 1 and deletes[0].args[1] == (first,)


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
