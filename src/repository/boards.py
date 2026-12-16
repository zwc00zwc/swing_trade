"""Shared SQL for the SH/SZ/BJ A-share catalog in PostgreSQL and DuckDB."""

BOARD_SQL = """
CASE
    WHEN exchange_code='SH' AND left(stock_code,3) IN ('688','689') THEN '科创板'
    WHEN exchange_code='SZ' AND left(stock_code,2)='30' THEN '创业板'
    WHEN exchange_code='SH' AND left(stock_code,2)='60' THEN '主板'
    WHEN exchange_code='SZ' AND left(stock_code,2)='00' THEN '主板'
    WHEN exchange_code='BJ' THEN '北交所'
END
"""
