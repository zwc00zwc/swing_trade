from getpass import getpass

import psycopg

from src.common.config import sync_database_url


def connection_factory():
    dsn = sync_database_url()
    config = {} if dsn else dict(host="127.0.0.1", port=5432, user="swing_ops",
                                 dbname="swing_trade", password=getpass("PostgreSQL password: "))

    def connect():
        return psycopg.connect(dsn or "", connect_timeout=8, autocommit=True, **config)

    return connect
