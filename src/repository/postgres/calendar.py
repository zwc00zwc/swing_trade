from src.common.config import ROOT

DDL = ROOT / "scripts" / "migrations" / "001_trade_calendar.sql"


def initialize(conn):
    if conn.execute("SELECT to_regclass('public.trade_calendar')").fetchone()[0] is None:
        conn.execute(DDL.read_text(encoding="utf-8-sig"))


def lock(conn):
    conn.execute("LOCK TABLE public.trade_calendar IN SHARE ROW EXCLUSIVE MODE")


def read_window(conn, start, end):
    return dict(conn.execute("""
        SELECT calendar_date, is_open FROM public.trade_calendar
        WHERE calendar_date BETWEEN %s AND %s
    """, (start, end)).fetchall())


def insert(conn, new):
    if new:
        with conn.cursor() as cur:
            cur.executemany("""
                INSERT INTO public.trade_calendar (calendar_date, is_open, source_code)
                VALUES (%s, %s, 'hithink')
            """, new)


def prune(conn, start):
    return conn.execute(
        "DELETE FROM public.trade_calendar WHERE calendar_date < %s", (start,)
    ).rowcount
