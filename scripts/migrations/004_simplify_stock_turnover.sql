-- Upgrade an existing 003 schema without discarding populated fields.
BEGIN;
SET LOCAL lock_timeout = '5s';
LOCK TABLE public.stock, public.stock_daily_bar IN ACCESS EXCLUSIVE MODE;

DO $$
BEGIN
    IF EXISTS (SELECT FROM public.stock WHERE total_shares IS NOT NULL
               OR capital_effective_date IS NOT NULL OR top10_pct IS NOT NULL
               OR top10_float_pct IS NOT NULL OR holder_report_date IS NOT NULL
               OR holder_available_at IS NOT NULL)
       OR EXISTS (SELECT FROM public.stock_daily_bar WHERE raw_volume IS NOT NULL)
    THEN
        RAISE EXCEPTION '004: columns to remove contain data';
    END IF;
END $$;

DROP TRIGGER trg_daily_turnover ON public.stock_daily_bar;
DROP FUNCTION public.calculate_daily_turnover();
ALTER TABLE public.stock_daily_bar DROP COLUMN raw_volume;

-- Dropping total_shares also removes its combined check with float_shares.
ALTER TABLE public.stock
    DROP COLUMN top10_float_pct,
    DROP COLUMN total_shares,
    DROP COLUMN capital_effective_date,
    DROP COLUMN top10_pct,
    DROP COLUMN holder_report_date,
    DROP COLUMN holder_available_at;
ALTER TABLE public.stock
    ADD CONSTRAINT ck_stock_float_shares CHECK (float_shares >= 0),
    ADD CONSTRAINT ck_stock_float_holding CHECK (top10_float_shares <= float_shares);
COMMIT;
