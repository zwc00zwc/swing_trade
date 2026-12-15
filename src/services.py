import json
from datetime import date
from pathlib import Path
from uuid import uuid4

import duckdb

from .storage import ROOT, data_dir, publish, rows, snapshot
from .strategies import STRATEGIES


def sync(symbols=None, bars=None, required_date=None):
    """CSV mode is a full snapshot, never a partial merge."""
    catalog = symbols or ROOT / "data" / "沪深北A股_代码简称_2026-12-15.csv"
    with duckdb.connect() as db:
        db.read_csv(str(catalog), header=True, all_varchar=True).create_view("catalog")
        db.execute("""
            CREATE TABLE stocks AS SELECT
                CASE right("同花顺代码",2) WHEN 'SH' THEN 1000000
                    WHEN 'SZ' THEN 2000000 WHEN 'BJ' THEN 3000000 END
                    + CAST("股票代码" AS INTEGER) AS stock_id,
                "股票代码" AS stock_code, "股票简称" AS stock_name,
                right("同花顺代码",2) AS exchange_code
            FROM catalog
        """)
        if db.execute("""SELECT 1 FROM catalog WHERE "同花顺代码" IS NULL OR
            "同花顺代码" <> "股票代码" || '.' || right("同花顺代码",2) LIMIT 1""").fetchone():
            raise ValueError("目录中的完整代码不一致")
        db.execute("""CREATE TABLE bars(stock_id BIGINT, trade_date DATE,
            open_price DECIMAL(20,6), high_price DECIMAL(20,6), low_price DECIMAL(20,6),
            close_price DECIMAL(20,6), prev_close DECIMAL(20,6), volume BIGINT,
            amount DECIMAL(24,4))""")
        if bars:
            db.read_csv(str(bars), header=True, all_varchar=True).create_view("raw_bars")
            db.execute("""INSERT INTO bars SELECT s.stock_id, b.trade_date, b.open_price,
                b.high_price, b.low_price, b.close_price, b.prev_close, b.volume, b.amount
                FROM raw_bars b LEFT JOIN stocks s USING(exchange_code,stock_code)""")
        elif (data_dir() / "CURRENT").exists():
            with snapshot() as (old, _):
                if old.execute("SELECT 1 FROM bars LIMIT 1").fetchone():
                    raise ValueError("已有行情，请提供完整日线文件，避免空行情覆盖")
        return publish(db, required_date)


def screen(strategy: str, day: date, version=None):
    with snapshot(version) as (db, version_id):
        if not db.execute("SELECT 1 FROM bars WHERE trade_date=? LIMIT 1", [day]).fetchone():
            raise ValueError("该版本缺少目标日行情")
        candidates = rows(db, STRATEGIES[strategy], [day, day])
    result = dict(run_id=uuid4().hex, version_id=version_id, strategy=strategy,
                  trade_date=day.isoformat(), count=len(candidates), items=candidates)
    directory = data_dir() / "results"
    directory.mkdir(parents=True, exist_ok=True)
    temp = directory / (result["run_id"] + ".tmp")
    temp.write_text(json.dumps(result, default=str, ensure_ascii=False), encoding="utf-8")
    temp.replace(temp.with_suffix(".json"))
    return {k: v for k, v in result.items() if k != "items"}
