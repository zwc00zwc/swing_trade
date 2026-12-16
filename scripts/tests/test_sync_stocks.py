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
