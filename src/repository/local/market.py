from src.common.config import data_dir
from src.common.errors import SnapshotUnavailable
from .releases import rows, snapshot


def summary():
    with snapshot() as (db, version):
        return {"version_id": version, **rows(db, """
            SELECT (SELECT count(*) FROM stocks) AS stocks,
                   count(*) AS bars, max(trade_date) AS latest_date FROM bars
        """)[0]}


def open_version(version):
    if not version and not (data_dir() / "CURRENT").is_file():
        raise SnapshotUnavailable("请先同步数据")
    return snapshot(version)


def search(keyword, exchange_code, listing_board, page, size, version_id):
    with open_version(version_id) as (db, version):
        where = """FROM stocks WHERE (contains(stock_name, ?) OR
            contains(stock_code || '.' || exchange_code, ?))
            AND (?='' OR exchange_code=?) AND (?='' OR listing_board=?)"""
        args = [keyword, keyword.upper(), exchange_code, exchange_code, listing_board, listing_board]
        total = db.execute("SELECT count(*) " + where, args).fetchone()[0]
        items = rows(db, "SELECT * " + where + " ORDER BY stock_id LIMIT ? OFFSET ?",
                     args + [size, (page - 1) * size])
        return dict(version_id=version, total=total, items=items)


def get_stock(db, stock_id):
    found = rows(db, "SELECT * FROM stocks WHERE stock_id=?", [stock_id])
    if not found:
        raise FileNotFoundError("股票不存在")
    return found[0]


def detail(stock_id, version_id):
    with open_version(version_id) as (db, version):
        return {"version_id": version, **get_stock(db, stock_id)}


def daily_bars(stock_id, start, end, version_id):
    with open_version(version_id) as (db, version):
        get_stock(db, stock_id)
        items = rows(db, """SELECT *, round((close_price-prev_close)*100/prev_close,6)
            AS change_pct FROM bars WHERE stock_id=? AND trade_date BETWEEN ? AND ?
            ORDER BY trade_date""", [stock_id, start, end])
        return dict(version_id=version, items=items)
