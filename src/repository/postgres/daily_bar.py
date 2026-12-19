def recorded_ids(conn, ids, day):
    """An existing bar on the target date counts as already synchronized."""
    return {row[0] for row in conn.execute("""
        SELECT DISTINCT stock_id FROM public.stock_daily_bar
        WHERE trade_date = %s AND stock_id = ANY(%s)
    """, (day, ids))}


def read_previous(conn, params):
    return {(i, d): fields for i, d, *fields in conn.execute("""
        SELECT stock_id, trade_date,
            source_code, available_at, prev_close, stock_code, exchange_code,
            open_price, high_price, low_price, close_price, volume, amount
        FROM public.stock_daily_bar WHERE stock_id = ANY(%s) AND trade_date BETWEEN %s AND %s
    """, params)}


def lock(conn):
    conn.execute("LOCK TABLE public.stock_daily_bar IN SHARE ROW EXCLUSIVE MODE")


def statuses(conn, params):
    return conn.execute("""
        SELECT DISTINCT ON (stock_id, trade_date) stock_id, trade_date, is_suspended
        FROM public.stock_daily_status WHERE stock_id = ANY(%s) AND trade_date BETWEEN %s AND %s
        ORDER BY stock_id, trade_date, revision DESC
    """, params).fetchall()


def upsert(conn, changes):
    with conn.cursor() as cur:
        cur.executemany("""
            INSERT INTO public.stock_daily_bar (stock_id, trade_date, stock_code,
                exchange_code, open_price, high_price, low_price, close_price, volume,
                amount, prev_close, source_code, available_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (stock_id, trade_date) DO UPDATE SET
                open_price = EXCLUDED.open_price, high_price = EXCLUDED.high_price,
                low_price = EXCLUDED.low_price, close_price = EXCLUDED.close_price,
                volume = EXCLUDED.volume, amount = EXCLUDED.amount,
                prev_close = EXCLUDED.prev_close, source_code = EXCLUDED.source_code,
                available_at = EXCLUDED.available_at, gmt_modified = CURRENT_TIMESTAMP
        """, changes)


def prune(conn, verified, start):
    return conn.execute("""
        DELETE FROM public.stock_daily_bar WHERE stock_id = ANY(%s)
          AND trade_date < %s AND source_code IN ('hithink', 'hithink_forward')
    """, (verified, start)).rowcount
