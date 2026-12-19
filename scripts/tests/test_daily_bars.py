from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest.mock import MagicMock, Mock

import pytest

from src.service import daily_bar_service as bars
from src.domain.stock import Stock
from src.common.clock import milliseconds
from src.repository.hithink.daily_bars import normalize as normalize_rows

DAY = date(2026, 12, 16)
NOW = datetime(2026, 12, 16, 16, tzinfo=bars.TZ)
STOCK = Stock(1, "000001", "SZ", None, None)


def payload(codes, **fields):
    item = dict(date_ms=milliseconds(DAY), open_price=10, close_price=10.5,
                high_price=11, low_price=9, volume=100.0, turnover=1050.05)
    item.update(fields)
    return dict(interval="1d", adjust="forward",
                item=[dict(thscode=c, item=[item.copy()]) for c in reversed(codes)])


def normalize(data, opened=True):
    return normalize_rows(data, {STOCK.symbol: STOCK}, DAY, DAY, {DAY: opened})


def test_day_cutoff():
    assert bars.latest_day(NOW.replace(hour=15, minute=29)) == DAY - timedelta(days=1)
    assert bars.latest_day(NOW.replace(hour=15, minute=30)) == DAY


@pytest.mark.parametrize("fields", [
    {"volume": 0.5}, {"turnover": None}, {"high_price": 10}, {"low_price": -1},
    {"close_price": "NaN"}, {"volume": 0}, {"date_ms": milliseconds(DAY)-1},
])
def test_invalid_bars(fields):
    with pytest.raises(ValueError):
        normalize(payload([STOCK.symbol], **fields))


def test_contract_checks():
    data = payload([STOCK.symbol])
    with pytest.raises(ValueError):
        normalize(data, False)
    with pytest.raises(ValueError):
        normalize(dict(data, adjust="none"))
    with pytest.raises(ValueError):
        normalize(payload(["000001.SH"]))
    data["item"][0]["item"] *= 2
    with pytest.raises(ValueError):
        normalize(data)


def test_revision_and_conflict():
    rows, issues = normalize(payload([STOCK.symbol]))
    assert not issues
    key = (1, DAY)
    assert rows[key] == ("000001", "SZ", 10, 11, 9, 10.5, 100, Decimal("1050.05"))
    assert bars.plan(rows, {}, NOW) == [(1, DAY, 1, *rows[key], None, None, bars.SOURCE, NOW)]
    old = (2, bars.SOURCE, NOW-timedelta(hours=1), 10, 5, *rows[key])
    assert not bars.plan(rows, {key: old}, NOW)
    changed = {key: (*old[:-1], 1050)}
    assert bars.plan(rows, changed, NOW) == [(1, DAY, 3, *rows[key], 10, 5, bars.SOURCE, NOW)]
    for source, observed in [("other", NOW-timedelta(hours=1)), (bars.SOURCE, NOW)]:
        with pytest.raises(ValueError, match="conflict"):
            bars.plan(rows, {key: (2, source, observed, *changed[key][3:])}, NOW)


def database(n, recorded=(), suspended=(), calendar=None):
    conn = MagicMock()
    def execute(sql, params=None):
        if "trade_calendar" in sql:
            return Mock(fetchall=lambda: [(DAY, True)] if calendar is None else calendar)
        if "FROM public.stock\n" in sql:
            return [(i, f"{i:06}", "SZ", None, None) for i in range(1, n+1)]
        if "daily_status" in sql:
            return Mock(fetchall=lambda: [(i, DAY, True) for i in suspended])
        if "SELECT DISTINCT stock_id" in sql:
            return [(i,) for i in recorded]
        if "DELETE FROM" in sql:
            return Mock(rowcount=1)
        assert "stock_daily_bar" in sql
        return []
    conn.execute.side_effect = execute
    return conn


def test_batch_preview():
    conn = database(11)
    fetch = Mock(side_effect=lambda codes, *a, **kw: payload(codes))
    result = bars.sync(conn, fetch, DAY, NOW, None, False)
    assert result["new"] == 11 and not result["gaps"]
    assert [len(c.args[0]) for c in fetch.call_args_list] == [10, 1]
    assert fetch.call_args.kwargs == dict(interval="1d", adjust="forward")
    assert fetch.call_args.args[1:] == (milliseconds(DAY), milliseconds(DAY)+86399999)
    conn.cursor.assert_not_called()
    assert not any("LOCK" in c.args[0] for c in conn.execute.call_args_list)


def test_copy_matches_stock_by_code():
    conn = database(4)
    fetch = Mock(return_value=payload(["000001.SZ", "000003.SZ"]))
    result = bars.sync(conn, fetch, DAY, NOW, ["000001.SZ", "000003.SZ"], True)
    assert result["new"] == 2 and result["deleted"] == 1
    assert conn.execute.call_args.args[1] == ([1, 3], DAY)
    copy = conn.cursor.return_value.__enter__.return_value.copy.return_value.__enter__.return_value
    assert [(c.args[0][0], c.args[0][3]) for c in copy.write_row.call_args_list] == [
        (3, "000003"), (1, "000001")]


def test_missing_empty_and_gap(capsys):
    conn = database(3)
    data = payload(["000001.SZ", "000003.SZ"])
    data["item"][1]["item"] = []
    result = bars.sync(conn, Mock(return_value=data), DAY, NOW, None, False)
    assert result["new"] == 1 and result["gaps"] == 2 and result["issues"] == 2
    out = capsys.readouterr().out
    assert "gap 000002.SZ" in out and "gap 000001.SZ" in out
    assert "empty 000001.SZ" in out and "missing group 000002.SZ" in out


def test_zero_trade_placeholder_skipped():
    rows, issues = normalize(payload([STOCK.symbol], volume=0, turnover=0, open_price=None))
    assert not rows and issues == ["no trades 000001.SZ 2026-12-16"]


def test_no_open_day_skips_fetch():
    conn = database(1, calendar=[(DAY, False)])
    fetch = Mock()
    assert not bars.sync(conn, fetch, DAY, NOW, None, True)
    fetch.assert_not_called()
    conn.cursor.assert_not_called()

DAYS = [DAY - timedelta(days=i) for i in (6, 5, 2, 1, 0)]
START = DAY - timedelta(days=350)
SECOND = Stock(2, "000002", "SZ", None, None)
GROUP = {s.symbol: s for s in (STOCK, SECOND)}


def history():
    return {(s.id, d): (1, bars.SOURCE, NOW-timedelta(days=1), None, None,
                        s.code, s.exchange, 10, 11, 9, 10.5, 100, Decimal("1050.05"))
            for s in GROUP.values() for d in DAYS[:-1]}


def series(codes, dates, changed=False):
    data = payload(codes)
    for group in data["item"]:
        bar = group["item"][0]
        if changed and group["thscode"] == SECOND.symbol:
            bar["high_price"] = 12
        group["item"] = [dict(bar, date_ms=milliseconds(d)) for d in dates]
    return data


def test_only_changed_stock_reloads_and_replay_is_safe():
    fetch = Mock(side_effect=[series(GROUP, DAYS[1:], True), series([SECOND.symbol], DAYS, True)])
    rows, issues, full = bars.collect(fetch, GROUP, history(), START, DAY, {})
    assert not issues and full == 1
    assert fetch.call_args_list[0].args[1] == milliseconds(DAYS[1])
    assert fetch.call_args.args[:2] == ([SECOND.symbol], milliseconds(START))
    assert {d for i, d in rows if i == 1} == {DAY}
    assert {d for i, d in rows if i == 2} == set(DAYS)
    changes = bars.plan(rows, history(), NOW)
    assert sum(r[2] == 2 for r in changes) == 4
    previous = history()
    for (i, d), values in rows.items():
        previous[i, d] = (2, bars.SOURCE, NOW, None, None, *values)
    again = Mock(return_value=series(GROUP, DAYS[-3:], True))
    assert bars.collect(again, GROUP, previous, START, DAY, {}) == ({}, [], 0)


def test_missing_overlap_requires_complete_replacement():
    fetch = Mock(side_effect=[series(GROUP, DAYS[2:]), series(GROUP, DAYS[1:])])
    with pytest.raises(bars.BarError, match="incomplete annual"):
        bars.collect(fetch, GROUP, history(), START, DAY, {})


def test_legacy_unadjusted_source_requires_annual_reload():
    old = history()
    key = (1, DAYS[0])
    old[key] = (1, "hithink", NOW-timedelta(days=1), 11, None, *old[key][5:])
    fetch = Mock(side_effect=[series([SECOND.symbol], DAYS[1:]), series([STOCK.symbol], DAYS)])
    rows, _, full = bars.collect(fetch, GROUP, old, START, DAY, {})
    assert full == 1 and fetch.call_args.args[0] == [STOCK.symbol]
    revised = next(r for r in bars.plan(rows, old, NOW) if r[:2] == key)
    assert revised[2] == 2 and revised[-4] is None


def test_missing_calendar_prevents_sync():
    fetch = Mock()
    with pytest.raises(bars.BarError, match="calendar"):
        bars.sync(database(1), fetch, START, NOW, None, True)
    fetch.assert_not_called()


def test_all_recorded_on_friday_skips_weekend_fetch_and_pruning():
    friday = DAY + timedelta(days=2)
    saturday = friday + timedelta(days=1)
    conn = database(2, recorded=[1, 2], calendar=[(friday, True), (saturday, False)])
    fetch = Mock()
    assert not bars.sync(conn, fetch, friday, NOW + timedelta(days=3), None, True)
    assert conn.execute.call_args.args[1] == (friday, [1, 2])
    conn.transaction.assert_not_called()
    fetch.assert_not_called()


def test_only_missing_and_not_suspended_are_requested():
    conn = database(3, recorded=[1], suspended=[2])
    fetch = Mock(return_value=payload(["000003.SZ"]))
    result = bars.sync(conn, fetch, DAY, NOW.replace(hour=15, minute=30), None, True)
    assert result["new"] == 1
    assert fetch.call_args.args[0] == ["000003.SZ"]
    assert conn.execute.call_args.args[1] == ([3], DAY)


@pytest.mark.parametrize("offset,hour,minute,closed_days", [
    (1, 15, 29, 0),  # Thursday before cutoff
    (3, 16, 0, 1),   # Saturday
    (5, 9, 0, 2),    # Monday before cutoff
    (7, 16, 0, 5),   # extended holiday
])
def test_latest_open_day_drives_entire_batch(offset, hour, minute, closed_days):
    now = NOW.replace(hour=hour, minute=minute) + timedelta(days=offset)
    cutoff = now.date() - timedelta(days=int(hour < 15 or (hour == 15 and minute < 30)))
    target = cutoff - timedelta(days=closed_days)
    start = target - timedelta(days=1)
    calendar = [(target, True), (start, True)] + [
        (target + timedelta(days=i), False) for i in range(1, closed_days + 1)]
    conn = database(3, recorded=[1], suspended=[2], calendar=calendar)
    fetch = Mock(return_value=series(["000003.SZ"], [start, target]))
    result = bars.sync(conn, fetch, start, now, None, True)
    assert result["new"] == 2 and not result["gaps"]
    assert fetch.call_args.args == (["000003.SZ"], milliseconds(start), milliseconds(target)+86399999)
    params = [call.args[1] for call in conn.execute.call_args_list if len(call.args) > 1]
    assert params[:5] == [(start, cutoff), (target, target), (target, [1, 2, 3]),
                          ([2, 3], target, target), ([3], start, target)]
    assert params[-1] == ([3], start)


@pytest.mark.parametrize("today_available", [True, False])
def test_incremental_never_fills_historical_gap(today_available):
    group = {STOCK.symbol: STOCK}
    old = {k: v for k, v in history().items() if k[0] == 1 and k[1] != DAYS[2]}
    dates = DAYS if today_available else DAYS[:-1]
    fetch = Mock(return_value=series(group, dates))
    rows, _, full = bars.collect(fetch, group, old, START, DAY, {})
    assert full == 0
    assert set(rows) == ({(1, DAY)} if today_available else set())
    _, gaps = bars.reconcile(database(1), group, rows, START, DAY,
                              dict.fromkeys(DAYS, True), NOW, False, old)
    assert (1, DAYS[2]) in gaps
    assert ((1, DAY) in gaps) != today_available


def test_manual_refresh_rechecks_even_when_recorded():
    conn = database(1, recorded=[1])
    fetch = Mock(return_value=payload([STOCK.symbol]))
    result = bars.sync(conn, fetch, DAY, NOW, None, False, refresh=True)
    assert result["annual_stocks"] == 1
    fetch.assert_called_once()


def test_suspension_excluded_from_gaps():
    group = {STOCK.symbol: STOCK}
    conn = database(1, suspended=[1])
    _, gaps = bars.reconcile(conn, group, {}, DAY, DAY, {DAY: True}, NOW, False, {})
    assert not gaps


def test_concurrent_today_insert_skips_before_probe(monkeypatch):
    conn = database(1)
    fetch = Mock()
    monkeypatch.setattr(bars, "read_previous", lambda *_: {(1, DAY): ()})
    assert not bars.sync(conn, fetch, DAY, NOW, None, True)
    fetch.assert_not_called()
    conn.transaction.assert_not_called()


def test_mismatched_stock_identity_rejected_before_probe():
    old = history()
    key = (1, DAYS[0])
    old[key] = (*old[key][:5], "000002", *old[key][6:])
    fetch = Mock()
    with pytest.raises(bars.BarError, match="identity mismatch"):
        bars.collect(fetch, GROUP, old, START, DAY, {})
    fetch.assert_not_called()


def test_closed_today_does_not_hide_incomplete_calendar():
    fetch = Mock()
    conn = database(1, calendar=[(DAY, False)])
    with pytest.raises(bars.BarError, match="calendar"):
        bars.sync(conn, fetch, START, NOW, None, True)
    fetch.assert_not_called()
    conn.transaction.assert_not_called()
