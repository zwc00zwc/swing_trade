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
    {"volume": 0.49}, {"turnover": None}, {"high_price": 10}, {"low_price": -1},
    {"volume": -0.01}, {"turnover": "0.00001"}, {"high_price": "10.49999999"},
    {"volume": "9223372036854775807.5"}, {"high_price": "99999999999999.9999995"},
    {"close_price": "NaN"}, {"volume": 0}, {"date_ms": milliseconds(DAY)-1},
])
def test_invalid_bars(fields):
    with pytest.raises(ValueError):
        normalize(payload([STOCK.symbol], **fields))


def test_forward_precision():
    rows, issues = normalize(payload([STOCK.symbol], open_price=65.68714285714286,
                                    high_price=67.95857142857145, low_price=65.33000000000001,
                                    close_price=66.43714285714286, volume=12039448.399999999,
                                    turnover="809747125.02005"))
    assert not issues
    assert rows[1, DAY][2:] == (Decimal("65.687143"), Decimal("67.958571"), Decimal("65.33"),
                                Decimal("66.437143"), 12039448, Decimal("809747125.0201"))
    rows, _ = normalize(payload([STOCK.symbol], volume="100.5", open_price="10.0000005"))
    assert rows[1, DAY].volume == 101
    assert rows[1, DAY].open_price == Decimal("10.000001")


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


def test_update_and_conflict():
    rows, issues = normalize(payload([STOCK.symbol]))
    assert not issues
    key = (1, DAY)
    assert rows[key] == ("000001", "SZ", 10, 11, 9, 10.5, 100, Decimal("1050.05"))
    assert bars.plan(rows, {}, NOW, {DAY: True}) == [(1, DAY, *rows[key], None, bars.SOURCE, NOW)]
    old = (bars.SOURCE, NOW-timedelta(hours=1), 10, *rows[key])
    assert not bars.plan(rows, {key: old}, NOW, {DAY: True})
    changed = {key: (*old[:-1], 1050)}
    assert bars.plan(rows, changed, NOW, {DAY: True}) == [(1, DAY, *rows[key], 10, bars.SOURCE, NOW)]
    for source, observed in [("other", NOW-timedelta(hours=1)), (bars.SOURCE, NOW)]:
        with pytest.raises(ValueError, match="conflict"):
            bars.plan(rows, {key: (source, observed, *changed[key][2:])}, NOW, {DAY: True})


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


def test_upsert_matches_stock_by_code():
    conn = database(4)
    fetch = Mock(return_value=payload(["000001.SZ", "000003.SZ"]))
    result = bars.sync(conn, fetch, DAY, NOW, ["000001.SZ", "000003.SZ"], True)
    assert result["new"] == 2 and result["deleted"] == 1
    assert conn.execute.call_args.args[1] == ([1, 3], DAY)
    sql, values = conn.cursor.return_value.__enter__.return_value.executemany.call_args.args
    assert "ON CONFLICT (stock_id, trade_date) DO UPDATE" in sql
    assert "turnover_pct" not in sql
    assert sql.count("%s") == len(values[0]) == 13
    assert [(r[0], r[2]) for r in values] == [(1, "000001"), (3, "000003")]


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
    return {(s.id, d): (bars.SOURCE, NOW-timedelta(days=1), None if d == DAYS[0] else 10.5,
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
    changes = bars.plan(rows, history(), NOW, dict.fromkeys(DAYS, True))
    assert sum(r[:2] in history() for r in changes) == 4
    previous = history()
    for (i, d), values in rows.items():
        previous[i, d] = (bars.SOURCE, NOW, None, *values)
    again = Mock(return_value=series(GROUP, DAYS[-3:], True))
    assert bars.collect(again, GROUP, previous, START, DAY, {}) == ({}, [], 0)


def test_rounding_noise_does_not_reload_or_update():
    previous = history()
    data = series(GROUP, DAYS[1:])
    for group in data["item"]:
        for bar in group["item"]:
            bar.update(open_price=10.00000001, volume=100.4, turnover="1050.05001")
    fetch = Mock(return_value=data)
    rows, issues, full = bars.collect(fetch, GROUP, previous, START, DAY, {})
    fetch.assert_called_once()
    assert not issues and full == 0 and len(rows) == 2
    annual, _ = normalize_rows(data, GROUP, START, DAY, {})
    calendar = dict.fromkeys(DAYS, True)
    assert bars.plan(annual, previous, NOW, calendar) == bars.plan(rows, previous, NOW, calendar)


def test_full_reload_updates_next_reference_even_if_next_prices_unchanged():
    previous = history()
    days = DAYS[:-1]
    calendar = dict.fromkeys(days, True)
    data = series(GROUP, list(reversed(days)))
    for group in data["item"]:
        if group["thscode"] == STOCK.symbol:
            group["item"][-1]["close_price"] = 11
    rows, _ = normalize_rows(data, GROUP, START, DAY, calendar)
    changes = bars.plan(rows, previous, NOW, calendar)
    assert [(r[0], r[1], r[-3]) for r in changes] == [(1, days[0], None), (1, days[1], 11)]
    for row in changes:
        previous[row[:2]] = (bars.SOURCE, NOW, row[-3], *row[2:10])
    assert not bars.plan(rows, previous, NOW, calendar)


def test_incremental_reference_only_crosses_confirmed_suspension():
    rows, _ = normalize(payload([STOCK.symbol]))
    previous = history()
    calendar = dict.fromkeys(DAYS, True)
    assert bars.plan(rows, previous, NOW, calendar)[0][-3] == 10.5
    missing = (1, DAYS[-2])
    del previous[missing]
    assert bars.plan(rows, previous, NOW, calendar)[0][-3] is None
    assert bars.plan(rows, previous, NOW, calendar, {missing})[0][-3] == 10.5


def test_annual_previous_close_and_stock_isolation():
    calendar = dict.fromkeys(DAYS, True)
    data = series(GROUP, DAYS)
    for group in data["item"]:
        if group["thscode"] == STOCK.symbol:
            group["item"][0]["close_price"] = 11
    rows, _ = normalize_rows(data, GROUP, START, DAY, calendar)
    refs = {r[:2]: r[-3] for r in bars.plan(rows, {}, NOW, calendar)}
    assert refs[1, DAYS[0]] is refs[2, DAYS[0]] is None
    assert refs[1, DAYS[1]] == 11 and refs[2, DAYS[1]] == 10.5


def test_missing_overlap_requires_complete_replacement():
    fetch = Mock(side_effect=[series(GROUP, DAYS[2:]), series(GROUP, DAYS[1:])])
    with pytest.raises(bars.BarError, match="incomplete annual"):
        bars.collect(fetch, GROUP, history(), START, DAY, {})


def test_legacy_unadjusted_source_requires_annual_reload():
    old = history()
    key = (1, DAYS[0])
    old[key] = ("hithink", NOW-timedelta(days=1), 11, *old[key][3:])
    fetch = Mock(side_effect=[series([SECOND.symbol], DAYS[1:]), series([STOCK.symbol], DAYS)])
    rows, _, full = bars.collect(fetch, GROUP, old, START, DAY, {})
    assert full == 1 and fetch.call_args.args[0] == [STOCK.symbol]
    revised = next(r for r in bars.plan(rows, old, NOW, dict.fromkeys(DAYS, True)) if r[:2] == key)
    assert revised[-2] == bars.SOURCE and revised[-3] is None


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
    old[key] = (*old[key][:3], "000002", *old[key][4:])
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
