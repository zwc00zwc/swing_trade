from src.repository.local import market
from src.repository.hithink.client import load_client
from src.repository.hithink.stocks import count_matches, fetch_all
from src.repository.postgres.connection import connection_factory
from src.repository.postgres.stock import count_active, fill_boards, write


def run(root, apply):
    connect = connection_factory()
    with connect() as conn:
        sync(conn, load_client(root).tickers_list, apply)


def fetch_if_changed(tickers_list, local_count):
    if count_matches(tickers_list, local_count):
        return None
    return fetch_all(tickers_list)


def sync(conn, tickers_list, apply):
    local_count = count_active(conn)
    stocks = fetch_if_changed(tickers_list, local_count)
    if stocks is None:
        print("Same stock count", local_count, "skipped")
        return
    print("Local", local_count, "remote", len(stocks))
    if apply:
        with conn.transaction():
            changed = write(conn, stocks)
            filled = fill_boards(conn)
        print("Committed changes", changed, "boards filled", filled)



def search(keyword, exchange_code, listing_board, page, size, version_id):
    return market.search(keyword, exchange_code, listing_board, page, size, version_id)


def detail(stock_id, version_id):
    return market.detail(stock_id, version_id)
