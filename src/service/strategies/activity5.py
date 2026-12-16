"""ACTIVITY5: positive daily change and amount above the prior five observations."""
STRATEGIES = {
    "ACTIVITY5": """
        WITH history AS (
            SELECT *, count(*) OVER w AS n, avg(amount) OVER w AS baseline
            FROM bars WHERE trade_date <= ? AND volume > 0
            WINDOW w AS (PARTITION BY stock_id ORDER BY trade_date
                         ROWS BETWEEN 5 PRECEDING AND 1 PRECEDING)
        )
        SELECT stock_id, stock_code, exchange_code, stock_name, amount,
               baseline, round((close_price-prev_close)*100/prev_close, 6) AS change_pct
        FROM history JOIN stocks USING(stock_id)
        WHERE trade_date=? AND n=5 AND close_price>prev_close AND amount>baseline
        ORDER BY amount DESC, stock_id
    """
}
