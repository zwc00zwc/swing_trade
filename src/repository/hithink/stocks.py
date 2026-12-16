from datetime import date

from src.domain.stock import StockCode


def normalize(items):
    result = {}
    for item in items:
        code, exchange = item["ticker"], item["exchange"]
        name = item["name"].strip()
        identifier = StockCode(exchange, code)
        if (not name or item["thscode"] != identifier.symbol
                or item["asset_type"] != "a-share" or item["currency"] != "CNY"):
            raise ValueError("Invalid stock")
        key = exchange, code
        if key in result:
            raise ValueError("Duplicate stock")
        listed = date.fromisoformat(item["list_date"]) if item.get("list_date") else None
        result[key] = (name, listed)
    if {k[0] for k in result} != {"SH", "SZ", "BJ"}:
        raise ValueError("Incomplete exchange coverage")
    return result


def count_matches(tickers_list, local_count):
    # The API omits total. Exactly one row from offset N-1 means total == N.
    offset = max(local_count - 1, 0)
    tail = tickers_list(exchange="SH,SZ,BJ", asset_type="a-share", offset=offset, limit=2)
    return len(tail) == local_count - offset


def fetch_all(tickers_list):
    return normalize(tickers_list(exchange="SH,SZ,BJ", asset_type="a-share",
                                  limit=1000, fetch_all=True))
