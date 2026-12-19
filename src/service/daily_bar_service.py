from collections import Counter
from datetime import datetime, time, timedelta
from functools import cache
from itertools import batched

from src.common.clock import TZ
from src.domain.daily_bar import BarError
from src.repository.hithink.client import load_client
from src.repository.hithink.daily_bars import fetch_rows
from src.repository.local import market
from src.repository.postgres import daily_bar
from src.repository.postgres.calendar import read_window
from src.repository.postgres.connection import connection_factory
from src.repository.postgres.daily_bar import read_previous
from src.repository.postgres.stock import list_stocks
from src.service.calendar_service import year_start

SOURCE = "hithink_forward"
OVERLAP = 3


def latest_day(now):
    return now.date() if now.time() >= time(15, 30) else now.date() - timedelta(days=1)


def plan(rows, previous, observed, calendar, suspended=()):
    """Build changes in market order, preferring recalculated closes over stored ones."""
    changes = []
    days = sorted(d for d, opened in calendar.items() if opened)
    for stock_id in sorted({i for i, _ in rows}):
        last_close = None
        for day in days:
            key = stock_id, day
            old = previous.get(key)
            values = rows.get(key)
            if values is None:
                if old and old[0] == SOURCE:
                    last_close = old[8]  # previous row's close_price
                elif key not in suspended:
                    last_close = None
                continue
            prev_close = last_close
            last_close = values[5]
            if old:
                source, available, prior, *stored = old
                # A rolling window may no longer contain the first bar's reference.
                if day == days[0] and source == SOURCE and tuple(stored[2:6]) == values[2:6]:
                    prev_close = prior
                if source == SOURCE and tuple(stored) == values and prior == prev_close:
                    continue
                if source not in (SOURCE, "hithink") or available >= observed or tuple(stored[:2]) != values[:2]:
                    raise BarError(f"conflict stock_id={stock_id} {day}")
            changes.append((stock_id, day, *values, prev_close, SOURCE, observed))
    return changes


def collect(fetch, group, previous, start, end, calendar, refresh=False):
    # Compare the last three stored bars per stock, even across suspensions.
    history = {s.id: [] for s in group.values()}
    identity = {s.id: (s.code, s.exchange) for s in group.values()}
    for key, stored in previous.items():
        if tuple(stored[3:5]) != identity[key[0]]:
            raise BarError(f"stock identity mismatch stock_id={key[0]} {key[1]}")
        history[key[0]].append(key)
    full, probe, overlap = {}, {}, {}
    for symbol, stock in group.items():
        keys = sorted(history[stock.id])
        if refresh or len(keys) < OVERLAP or any(previous[k][0] != SOURCE for k in keys):
            full[symbol] = stock
        else:
            probe[symbol] = stock
            overlap[stock.id] = keys[-OVERLAP:]
    rows, issues = {}, []
    if probe:
        first = min(keys[0][1] for keys in overlap.values())
        recent, warnings = fetch_rows(fetch, probe, first, end, calendar)
        for symbol, stock in probe.items():
            keys = overlap[stock.id]
            if any(k not in recent or recent[k][2:6] != tuple(previous[k][5:9]) for k in keys):
                full[symbol] = stock
                print("recheck", symbol)
        stable = {s.id for name, s in probe.items() if name not in full}
        # Historical rows are evidence for comparison only, even if missing locally.
        rows.update((k, v) for k, v in recent.items()
                    if k[0] in stable and k[1] == end and k not in previous)
        issues.extend(warnings)
    if full:
        annual, warnings = fetch_rows(fetch, full, start, end, calendar)
        issues.extend(warnings)
        for symbol, stock in full.items():
            required = set(history[stock.id])
            if symbol in probe:
                required.update(k for k in recent if k[0] == stock.id)
            if not required.issubset(annual):
                raise BarError(f"incomplete annual replacement {symbol}")
        rows.update(annual)
    return rows, issues, len(full)


def reconcile(conn, stocks, rows, start, end, calendar, observed, apply, previous):
    ids = [s.id for s in stocks.values()]
    params = (ids, start, end)
    removed = 0
    with conn.transaction():
        if apply:
            daily_bar.lock(conn)
            if read_previous(conn, params) != previous:
                raise BarError("concurrent change, retry batch")
        gaps = {(s.id, d) for s in stocks.values() for d, opened in calendar.items()
                if opened and s.active(d)} - rows.keys() - previous.keys()
        suspended = set()
        if gaps:
            suspended = {(i, d) for i, d, state in daily_bar.statuses(conn, params) if state}
            gaps.difference_update(suspended)
        changes = plan(rows, previous, observed, calendar, suspended)
        if apply and changes:
            daily_bar.upsert(conn, changes)
        if apply:
            verified = sorted({i for i, _ in rows.keys() | previous.keys()} - {i for i, _ in gaps})
            if verified:
                removed = daily_bar.prune(conn, verified, start)
    new = sum(row[:2] not in previous for row in changes)
    return Counter(new=new, updated=len(changes)-new, unchanged=len(rows)-len(changes),
                   gaps=len(gaps), deleted=removed), gaps


def sync(conn, fetch, start, now, codes, apply, refresh=False):
    cutoff = latest_day(now)
    calendar = read_window(conn, start, cutoff)
    if len(calendar) != (cutoff - start).days + 1:
        raise BarError("incomplete trade_calendar, sync calendar first")
    last_open = max((day for day, opened in calendar.items() if opened), default=None)
    if last_open is None:
        print("no trading day", start, cutoff)
        return Counter()
    end = cutoff if refresh else last_open
    print("target", end, "Asia/Shanghai")
    stocks = list_stocks(conn, start if refresh else end, end, codes)
    if not stocks or (codes and set(codes) != {s.symbol for s in stocks}):
        raise BarError("check requested symbols and listing dates in stock")
    total = Counter()
    if not refresh:
        recorded = daily_bar.recorded_ids(conn, [s.id for s in stocks], end)
        stocks = [s for s in stocks if s.id not in recorded]
        print("already recorded", len(recorded), "pending", len(stocks))
        if not stocks:
            return total
        params = ([s.id for s in stocks], end, end)
        suspended = {i for i, _, state in daily_bar.statuses(conn, params) if state}
        stocks = [s for s in stocks if s.id not in suspended]
        print("suspended", len(suspended))
    print("hithink", start, end, "Asia/Shanghai", "apply" if apply else "preview",
          "stocks", len(stocks))
    for batch in batched(stocks, 10):
        previous = read_previous(conn, ([s.id for s in batch], start, end))
        # Another sync may have committed while earlier batches were running.
        if not refresh:
            batch = [s for s in batch if (s.id, end) not in previous]
            if not batch:
                continue
            ids = {s.id for s in batch}
            previous = {k: v for k, v in previous.items() if k[0] in ids}
        group = {s.symbol: s for s in batch}
        print("batch", *group, flush=True)
        rows, issues, full = collect(fetch, group, previous, start, end, calendar, refresh)
        observed = datetime.now(TZ)
        counts, gaps = reconcile(conn, group, rows, start, end, calendar, observed, apply, previous)
        counts["annual_stocks"] = full
        counts["issues"] = len(issues)
        total.update(counts)
        for issue in issues:
            print(issue)
        for s in batch:
            missing = sorted(str(d) for i, d in gaps if i == s.id)
            if missing:
                print("gap", s.symbol, *missing)
        print(observed.isoformat(timespec="seconds"), dict(counts))
    print("total", dict(total))
    return total


def run(root, codes, apply, refresh):
    @cache
    def client():
        return load_client(root)

    def fetch(*args, **kwargs):
        return client().prices_historical_batch(*args, **kwargs)

    connect = connection_factory()
    with connect() as conn:
        now = datetime.now(TZ)
        return sync(conn, fetch, year_start(now.date()), now, codes, apply, refresh)


def history(stock_id, start, end, version_id):
    if start > end:
        raise ValueError("起始日晚于结束日")
    return market.daily_bars(stock_id, start, end, version_id)
