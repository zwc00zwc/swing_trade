from src.domain.stock import Stock
from src.repository.boards import BOARD_SQL


def count_active(conn):
    return conn.execute("""
        SELECT count(*) FROM public.stock
        WHERE exchange_code IN ('SH', 'SZ', 'BJ') AND delist_date IS NULL
    """).fetchone()[0]


def list_stocks(conn, start, end, codes):
    return [Stock(*row) for row in conn.execute("""
        SELECT id, stock_code, exchange_code, list_date, delist_date FROM public.stock
        WHERE exchange_code IN ('SH','SZ','BJ') AND currency_code='CNY'
          AND (list_date IS NULL OR list_date <= %s) AND (delist_date IS NULL OR delist_date >= %s)
        ORDER BY id
    """, (end, start)) if codes is None or f"{row[1]}.{row[2]}" in codes]


def write(conn, stocks):
    with conn.cursor() as cur:
        cur.execute("CREATE TEMP TABLE incoming(exchange varchar, code varchar, name varchar, listed date) ON COMMIT DROP")
        with cur.copy("COPY incoming FROM STDIN") as copy:
            for key, values in stocks.items():
                copy.write_row((*key, *values))
        merge_incoming(cur)
        changed = cur.rowcount
        if verify(cur) != len(stocks):
            raise RuntimeError("Verification failed")
        return changed


def merge_incoming(cur):
    cur.execute("""
        INSERT INTO public.stock AS s
            (exchange_code,stock_code,stock_name,currency_code,list_date,source_code)
        SELECT exchange,code,name,'CNY',listed,'hithink' FROM incoming i
        WHERE NOT EXISTS (
            SELECT 1 FROM public.stock old
            WHERE old.exchange_code=i.exchange AND old.stock_code=i.code
              AND old.stock_name=i.name AND old.currency_code='CNY'
              AND old.source_code='hithink'
              AND (i.listed IS NULL OR old.list_date=i.listed)
        )
        ON CONFLICT (exchange_code,stock_code) DO UPDATE SET
            stock_name=excluded.stock_name, currency_code=excluded.currency_code,
            list_date=coalesce(excluded.list_date,s.list_date),
            source_code=excluded.source_code, gmt_modified=now()
        WHERE (s.stock_name,s.currency_code,s.list_date,s.source_code)
            IS DISTINCT FROM (excluded.stock_name,excluded.currency_code,
                coalesce(excluded.list_date,s.list_date),excluded.source_code)
    """)


def verify(cur):
    cur.execute("""
        SELECT count(*) FROM incoming i JOIN public.stock s
        ON s.exchange_code=i.exchange AND s.stock_code=i.code
        WHERE s.stock_name=i.name AND s.currency_code='CNY' AND s.source_code='hithink'
          AND (i.listed IS NULL OR s.list_date=i.listed)
    """)
    return cur.fetchone()[0]


def fill_boards(conn):
    return conn.execute(f"""
        WITH classified AS (
            SELECT id, {BOARD_SQL} AS board FROM public.stock
            WHERE stock_code ~ '^[0-9]{{6}}$' AND nullif(trim(listing_board),'') IS NULL
        )
        UPDATE public.stock AS s SET listing_board=c.board, gmt_modified=now()
        FROM classified c WHERE c.id=s.id AND c.board IS NOT NULL
          AND nullif(trim(s.listing_board),'') IS NULL
    """).rowcount
