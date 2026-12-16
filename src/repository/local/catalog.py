import duckdb

from src.common.config import data_dir
from src.repository.boards import BOARD_SQL
from .releases import publish, snapshot


def publish_csv(catalog, bars=None, required_date=None):
    with duckdb.connect() as db:
        db.read_csv(str(catalog), header=True, all_varchar=True).create_view("catalog")
        db.execute(f"""
            CREATE TABLE stocks AS SELECT
                CASE right("同花顺代码",2) WHEN 'SH' THEN 1000000
                    WHEN 'SZ' THEN 2000000 WHEN 'BJ' THEN 3000000 END
                    + CAST("股票代码" AS INTEGER) AS stock_id,
                "股票代码" AS stock_code, "股票简称" AS stock_name,
                right("同花顺代码",2) AS exchange_code,
                {BOARD_SQL} AS listing_board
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
