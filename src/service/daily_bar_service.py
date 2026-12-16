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


def plan(rows, previous, observed):
    changes = []
    for (stock_id, day), values in rows.items():
        revision, prev_close, turnover = 1, None, None
        old = previous.get((stock_id, day))
        if old:
            revision, source, available, prev_close, turnover, *stored = old
            if source == SOURCE and tuple(stored) == values:
                continue
            if source not in (SOURCE, "hithink") or available >= observed or tuple(stored[:2]) != values[:2]:
                raise BarError(f"conflict stock_id={stock_id} {day}")
            if source != SOURCE or tuple(stored[2:6]) != values[2:6]:
                prev_close = None  # An earlier adjustment basis cannot be reused.
            revision += 1
        changes.append((stock_id, day, revision, *values, prev_close, turnover, SOURCE, observed))
    return changes


def collect(fetch, group, previous, start, end, calendar, refresh=False):
    # Compare the last three stored bars per stock, even across suspensions.
    history = {s.id: [] for s in group.values()}
    identity = {s.id: (s.code, s.exchange) for s in group.values()}
    for key, stored in previous.items():
        if tuple(stored[5:7]) != identity[key[0]]:
            raise BarError(f"stock identity mismatch stock_id={key[0]} {key[1]}")
        history[key[0]].append(key)
    full, probe, overlap = {}, {}, {}
    for symbol, stock in group.items():
        keys = sorted(history[stock.id])
        if refresh or len(keys) < OVERLAP or any(previous[k][1] != SOURCE for k in keys):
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
            if any(k not in recent or recent[k][2:6] != tuple(previous[k][7:11]) for k in keys):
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
        changes = plan(rows, previous, observed)
        gaps = {(s.id, d) for s in stocks.values() for d, opened in calendar.items()
                if opened and s.active(d)} - rows.keys() - previous.keys()
        if gaps:
            for i, d, suspended in daily_bar.statuses(conn, params):
                if suspended:
                    gaps.discard((i, d))
        if apply and changes:
            daily_bar.insert(conn, changes)
        if apply:
            verified = sorted({i for i, _ in rows.keys() | previous.keys()} - {i for i, _ in gaps})
            if verified:
                removed = daily_bar.prune(conn, verified, start)
    new = sum(row[2] == 1 for row in changes)
    return Counter(new=new, revisions=len(changes)-new, unchanged=len(rows)-len(changes),
                   gaps=len(gaps), deleted=removed), gaps


def sync(conn, fetch, start, now, codes, apply, refresh=False):
    end = latest_day(now) if refresh else now.date()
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
        if now.time() < time(15, 30):
            print("before 15:30 Asia/Shanghai, skipped")
            return total

    calendar = read_window(conn, start, end)
    if not refresh and calendar.get(end) is False:
        print("market closed")
        return total
    unknown = (end-start).days + 1 - len(calendar)
    if unknown:
        raise BarError("incomplete trade_calendar, sync calendar first")
    if refresh and not any(calendar.values()):
        print("market closed")
        return total
    if not refresh:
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
