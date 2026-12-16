"""Immutable local Parquet releases. A single writer switches CURRENT atomically."""
import re
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import duckdb

from src.common.config import data_dir
from src.repository.boards import BOARD_SQL


def resolve_version(version=None):
    if not version:
        version = (data_dir() / "CURRENT").read_text().strip()
    if not re.fullmatch("[a-f0-9]{32}", version):
        raise ValueError("无效版本号")
    return version


@contextmanager
def snapshot(version=None):
    version = resolve_version(version)
    with duckdb.connect() as db:
        for table in ("stocks", "bars"):
            path = data_dir() / "releases" / version / f"{table}.parquet"
            if not path.is_file():
                raise FileNotFoundError("数据版本不存在，请先同步")
            relation = db.read_parquet(str(path))
            if table == "stocks" and "listing_board" not in relation.columns:
                relation = relation.project(f"*, {BOARD_SQL} AS listing_board")
            relation.create_view(table)
        yield db, version


def rows(db, sql, params=()):
    cursor = db.execute(sql, params)
    keys = [col[0] for col in cursor.description]
    return [dict(zip(keys, row)) for row in cursor.fetchall()]


def publish(db, required_date=None):
    count, unique_ids, unique_codes = db.execute("""
        SELECT count(*), count(DISTINCT stock_id),
               count(DISTINCT (exchange_code, stock_code)) FROM stocks
    """).fetchone()
    if not count or count != unique_ids or count != unique_codes or db.execute("""
        SELECT 1 FROM stocks WHERE stock_name IS NULL OR trim(stock_name)=''
        OR stock_code IS NULL OR NOT regexp_full_match(stock_code,'[0-9]{6}')
        OR exchange_code IS NULL OR exchange_code NOT IN ('SH','SZ','BJ') LIMIT 1
    """).fetchone():
        raise ValueError("股票目录为空、重复或格式错误")
    if db.execute("""
        SELECT 1 FROM bars b LEFT JOIN stocks s USING (stock_id)
        WHERE s.stock_id IS NULL OR trade_date IS NULL OR volume IS NULL OR volume < 0
        OR amount IS NULL OR amount < 0 OR NOT isfinite(amount)
        OR open_price IS NULL OR high_price IS NULL OR low_price IS NULL OR close_price IS NULL
        OR NOT isfinite(open_price + high_price + low_price + close_price)
        OR low_price <= 0 OR open_price NOT BETWEEN low_price AND high_price
        OR close_price NOT BETWEEN low_price AND high_price
        OR prev_close <= 0 OR NOT isfinite(coalesce(prev_close,1)) LIMIT 1
    """).fetchone() or db.execute("""
        SELECT 1 FROM bars GROUP BY stock_id, trade_date HAVING count(*) > 1 LIMIT 1
    """).fetchone():
        raise ValueError("日线存在重复、未知股票或无效量价")
    if required_date and not db.execute(
        "SELECT 1 FROM bars WHERE trade_date=? LIMIT 1", [required_date]
    ).fetchone():
        raise ValueError("缺少目标日行情，未切换版本")
    bar_count, last = db.execute("SELECT count(*), max(trade_date) FROM bars").fetchone()
    version = uuid4().hex
    root = data_dir()
    releases = root / "releases"
    releases.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=root) as tmp:
        stage = Path(tmp) / version
        stage.mkdir()
        for table in ("stocks", "bars"):
            db.table(table).write_parquet(str(stage / f"{table}.parquet"))
        stage.rename(releases / version)
        pointer = Path(tmp) / "CURRENT"
        pointer.write_text(version)
        pointer.replace(root / "CURRENT")
    return dict(version_id=version, stocks=count, bars=bar_count, latest_date=last)
