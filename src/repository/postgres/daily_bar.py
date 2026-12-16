def recorded_ids(conn, ids, day):
    """Any revision on the target date counts as already synchronized."""
    return {row[0] for row in conn.execute("""
        SELECT DISTINCT stock_id FROM public.stock_daily_bar
        WHERE trade_date = %s AND stock_id = ANY(%s)
    """, (day, ids))}


def read_previous(conn, params):
    return {(i, d): fields for i, d, *fields in conn.execute("""
        SELECT DISTINCT ON (stock_id, trade_date) stock_id, trade_date, revision,
            source_code, available_at, prev_close, turnover_pct, stock_code, exchange_code,
            open_price, high_price, low_price, close_price, volume, amount
        FROM public.stock_daily_bar WHERE stock_id = ANY(%s) AND trade_date BETWEEN %s AND %s
        ORDER BY stock_id, trade_date, revision DESC
    """, params)}


def lock(conn):
    conn.execute("LOCK TABLE public.stock_daily_bar IN SHARE ROW EXCLUSIVE MODE")


def statuses(conn, params):
    return conn.execute("""
        SELECT DISTINCT ON (stock_id, trade_date) stock_id, trade_date, is_suspended
        FROM public.stock_daily_status WHERE stock_id = ANY(%s) AND trade_date BETWEEN %s AND %s
        ORDER BY stock_id, trade_date, revision DESC
    """, params).fetchall()


def insert(conn, changes):
    with conn.cursor() as cur, cur.copy("""
        COPY public.stock_daily_bar (stock_id, trade_date, revision, stock_code,
            exchange_code, open_price, high_price, low_price, close_price, volume,
            amount, prev_close, turnover_pct, source_code, available_at) FROM STDIN
    """) as copy:
        for row in changes:
            copy.write_row(row)


def prune(conn, verified, start):
    return conn.execute("""
        DELETE FROM public.stock_daily_bar WHERE stock_id = ANY(%s)
          AND trade_date < %s AND source_code IN ('hithink', 'hithink_forward')
    """, (verified, start)).rowcount
