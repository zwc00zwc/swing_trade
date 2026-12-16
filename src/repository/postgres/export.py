"""Export a consistent view of the existing business database, without modifying it."""
from tempfile import TemporaryDirectory
from pathlib import Path

import duckdb
import psycopg

from src.common.config import database_url
from src.repository.local.releases import publish


def is_trading_day(conn, day):
    row = conn.execute(
        "SELECT is_open FROM public.trade_calendar WHERE calendar_date=%s", (day,)
    ).fetchone()
    if row is None:
        raise ValueError(f"{day} 日历未知，请先同步交易日历或补齐历史日历")
    return row[0]


def export(required_date=None):
    dsn = database_url()
    if not dsn:
        raise ValueError("请配置 SWING_DATABASE_URL")
    queries = {
        "stocks": "SELECT id AS stock_id, stock_code, stock_name, exchange_code, listing_board FROM stock",
        "bars": """SELECT DISTINCT ON (stock_id, trade_date) stock_id, trade_date,
            open_price, high_price, low_price, close_price, prev_close, volume, amount
            FROM stock_daily_bar ORDER BY stock_id, trade_date, revision DESC""",
    }
    with TemporaryDirectory() as tmp, duckdb.connect() as db, psycopg.connect(
        dsn, connect_timeout=10
    ) as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        if required_date is not None and not is_trading_day(conn, required_date):
            return {"skipped": True, "trade_date": required_date, "reason": "市场休市"}
        for name, sql in queries.items():
            path = Path(tmp) / f"{name}.csv"
            with conn.cursor().copy(f"COPY ({sql}) TO STDOUT WITH CSV HEADER") as copy:
                with path.open("wb") as f:
                    for chunk in copy:
                        f.write(chunk)
            db.read_csv(str(path), header=True, all_varchar=True).create_view("raw_" + name)
        db.execute("""CREATE TABLE stocks AS SELECT stock_id::BIGINT AS stock_id,
            stock_code, stock_name, exchange_code, listing_board FROM raw_stocks""")
        db.execute("""CREATE TABLE bars AS SELECT stock_id::BIGINT AS stock_id,
            trade_date::DATE AS trade_date, open_price::DECIMAL(20,6) AS open_price,
            high_price::DECIMAL(20,6) AS high_price, low_price::DECIMAL(20,6) AS low_price,
            close_price::DECIMAL(20,6) AS close_price, prev_close::DECIMAL(20,6) AS prev_close,
            volume::BIGINT AS volume, amount::DECIMAL(24,4) AS amount FROM raw_bars""")
        return publish(db, required_date)
