from unittest.mock import MagicMock, Mock

import pytest

from src.service import stock_service as stocks
from src.repository.hithink.stocks import normalize


def directory():
    return [dict(ticker=code, exchange=market, thscode=f"{code}.{market}",
                 name="示例", asset_type="a-share", currency="CNY")
            for market, code in [("SH", "600001"), ("SZ", "000001"), ("BJ", "920001")]]


@pytest.mark.parametrize("count", [0, 1, 5587])
def test_equal_counts_skip_pagination_and_write(count):
    conn = MagicMock()
    conn.execute.return_value.fetchone.return_value = (count,)
    api = Mock(return_value=[{}] if count else [])
    stocks.sync(conn, api, True)
    api.assert_called_once_with(exchange="SH,SZ,BJ", asset_type="a-share",
                                offset=max(count - 1, 0), limit=2)
    conn.transaction.assert_not_called()
    conn.cursor.assert_not_called()


@pytest.mark.parametrize("count", [0, 1, 2, 4, 5000])
def test_count_difference_fetches_pages(count):
    items = directory()
    api = Mock(side_effect=[items[max(0, count-1):][:2], items])
    result = stocks.fetch_if_changed(api, count)
    assert result[("SZ", "000001")] == ("示例", None)
    assert api.call_count == 2
    assert api.call_args.kwargs == dict(exchange="SH,SZ,BJ", asset_type="a-share",
                                        limit=1000, fetch_all=True)


@pytest.mark.parametrize("apply", [False, True])
def test_only_apply_merges_directory(monkeypatch, apply):
    conn = MagicMock()
    conn.execute.return_value.fetchone.return_value = (2,)
    api = Mock(side_effect=[directory()[1:], directory()])
    write, fill = Mock(), Mock()
    monkeypatch.setattr(stocks, "write", write)
    monkeypatch.setattr(stocks, "fill_boards", fill)
    stocks.sync(conn, api, apply)
    if apply:
        write.assert_called_once_with(conn, normalize(directory()))
        fill.assert_called_once_with(conn)
    else:
        write.assert_not_called()
        fill.assert_not_called()


def test_merge_inserts_renames_and_preserves_unchanged_and_missing():
    """Exercise the actual merge SQL in memory, without live PostgreSQL or COPY."""
    import sqlite3
    from contextlib import closing
    from src.repository.postgres.stock import merge_incoming, verify

    with closing(sqlite3.connect(":memory:")) as db:
        db.create_function("now", 0, lambda: "updated")
        cur = db.cursor()
        cur.executescript("""
            ATTACH DATABASE ':memory:' AS public;
            CREATE TABLE public.stock (
                id INTEGER PRIMARY KEY, exchange_code TEXT, stock_code TEXT, stock_name TEXT,
                currency_code TEXT, list_date TEXT, source_code TEXT, gmt_modified TEXT,
                UNIQUE(exchange_code, stock_code)
            );
            CREATE TEMP TABLE incoming(exchange TEXT, code TEXT, name TEXT, listed TEXT);
            INSERT INTO public.stock VALUES
                (1,'SZ','000001','旧名','CNY','2020-01-01','hithink','old'),
                (2,'SH','600001','未变','CNY',NULL,'hithink','old'),
                (3,'BJ','920001','漏返','CNY',NULL,'hithink','old');
            INSERT INTO incoming VALUES
                ('SZ','000001','新名',NULL),
                ('SH','600001','未变',NULL),
                ('BJ','920002','新增','2026-01-01');
        """)
        merge_incoming(cur)
        assert cur.rowcount == 2 and verify(cur) == 3
        assert cur.execute("""SELECT id, stock_code, stock_name, list_date, gmt_modified
                              FROM public.stock ORDER BY id""").fetchall() == [
            (1, "000001", "新名", "2020-01-01", "updated"),
            (2, "600001", "未变", None, "old"),
            (3, "920001", "漏返", None, "old"),
            (4, "920002", "新增", "2026-01-01", None),
        ]
        merge_incoming(cur)
        assert cur.rowcount == 0
