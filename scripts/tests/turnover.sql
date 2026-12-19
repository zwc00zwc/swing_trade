-- Run only in an isolated test schema inside a transaction that will roll back.
DO $$
DECLARE
    sid bigint;
    bar stock_daily_bar%ROWTYPE;
BEGIN
    ASSERT NOT EXISTS (
        SELECT FROM information_schema.columns WHERE table_schema = current_schema()
        AND ((table_name = 'stock' AND column_name IN ('float_shares', 'top10_float_shares', 'total_shares', 'capital_effective_date',
            'top10_pct', 'top10_float_pct', 'holder_report_date', 'holder_available_at'))
            OR (table_name = 'stock_daily_bar' AND column_name IN ('raw_volume', 'turnover_pct', 'actual_turnover_pct')))
    );
    ASSERT to_regprocedure(current_schema() || '.calculate_daily_turnover()') IS NULL;
    ASSERT NOT EXISTS (SELECT FROM pg_trigger WHERE tgrelid = 'stock_daily_bar'::regclass
                       AND tgname = 'trg_daily_turnover');
    INSERT INTO stock (stock_code, stock_name, exchange_code, source_code)
    VALUES ('000001', '测试', 'SZ', 'test') RETURNING id INTO sid;
    INSERT INTO stock_daily_bar (stock_id, stock_code, exchange_code, trade_date,
        open_price, high_price, low_price, close_price, prev_close, volume, amount, source_code, available_at)
    VALUES (sid, '000001', 'SZ', '2026-04-16', 10, 11, 9, 11, 10, 40000000, 400000000, 'test', now())
    RETURNING * INTO bar;
    ASSERT bar.volume = 40000000 AND bar.amount = 400000000;
    ASSERT bar.change_amount = 1 AND bar.change_pct = 10 AND bar.amplitude_pct = 20;
    UPDATE stock_daily_bar SET volume = 50500000 WHERE stock_id = sid RETURNING * INTO bar;
    ASSERT bar.volume = 50500000 AND bar.amount = 400000000;
END $$;
