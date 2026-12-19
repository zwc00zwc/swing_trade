-- Apply after 004. Refuse to discard any populated values.
BEGIN;
SET LOCAL lock_timeout = '5s';
LOCK TABLE public.stock, public.stock_daily_bar IN ACCESS EXCLUSIVE MODE;

DO $$
BEGIN
    IF EXISTS (SELECT FROM public.stock
               WHERE float_shares IS NOT NULL OR top10_float_shares IS NOT NULL)
       OR EXISTS (SELECT FROM public.stock_daily_bar
                  WHERE turnover_pct IS NOT NULL OR actual_turnover_pct IS NOT NULL)
    THEN
        RAISE EXCEPTION '005: columns to remove contain data';
    END IF;
END $$;

ALTER TABLE public.stock DROP COLUMN float_shares, DROP COLUMN top10_float_shares;
ALTER TABLE public.stock_daily_bar DROP COLUMN turnover_pct, DROP COLUMN actual_turnover_pct;
COMMIT;
