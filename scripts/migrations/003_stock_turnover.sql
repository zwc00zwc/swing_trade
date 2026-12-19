BEGIN;
SET LOCAL lock_timeout = '5s';

ALTER TABLE public.stock
    ADD COLUMN total_shares bigint CHECK (total_shares > 0),
    ADD COLUMN float_shares bigint CHECK (float_shares >= 0 AND float_shares <= total_shares),
    ADD COLUMN capital_effective_date date,
    ADD COLUMN top10_pct numeric(9,6) CHECK (top10_pct BETWEEN 0 AND 100),
    ADD COLUMN top10_float_shares bigint CHECK (top10_float_shares >= 0),
    ADD COLUMN holder_report_date date,
    ADD COLUMN holder_available_at timestamptz,
    ADD COLUMN top10_float_pct numeric(9,6) GENERATED ALWAYS AS (
        CASE WHEN capital_effective_date <= holder_report_date AND float_shares > 0
             THEN top10_float_shares * 100::numeric / float_shares END
    ) STORED,
    ADD CONSTRAINT ck_stock_holder_date CHECK (
        holder_report_date <= (holder_available_at AT TIME ZONE 'Asia/Shanghai')::date
    ),
    ADD CONSTRAINT ck_stock_float_holding CHECK (
        capital_effective_date > holder_report_date OR top10_float_shares <= float_shares
    );

ALTER TABLE public.stock_daily_bar
    ADD COLUMN raw_volume bigint CHECK (raw_volume >= 0),
    ADD COLUMN actual_turnover_pct numeric(16,6) CHECK (actual_turnover_pct >= 0);

COMMENT ON COLUMN public.stock.total_shares IS '最新总股本，股';
COMMENT ON COLUMN public.stock.float_shares IS '最新流通 A 股股本，股';
COMMENT ON COLUMN public.stock.capital_effective_date IS '当前股本生效日期';
COMMENT ON COLUMN public.stock.top10_pct IS '报告期前十大股东合计占总股本比例，百分数';
COMMENT ON COLUMN public.stock.top10_float_shares IS '前十大流通股东合计持有的无限售流通 A 股，股';
COMMENT ON COLUMN public.stock.top10_float_pct IS '前十大流通股东持有流通 A 股占流通 A 股股本比例，百分数';
COMMENT ON COLUMN public.stock.holder_report_date IS '股东持股报告期末日期';
COMMENT ON COLUMN public.stock.holder_available_at IS '股东持股信息可知时间';
COMMENT ON COLUMN public.stock_daily_bar.raw_volume IS '未复权实际成交股数';
COMMENT ON COLUMN public.stock_daily_bar.actual_turnover_pct IS '扣除前十大流通股东持股后的估算换手率，百分数';

CREATE FUNCTION public.calculate_daily_turnover() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    capital public.stock%ROWTYPE;
BEGIN
    IF NEW.raw_volume IS NULL THEN
        IF TG_OP = 'UPDATE' THEN
            NEW.turnover_pct := NULL;
            NEW.actual_turnover_pct := NULL;
        END IF;
        RETURN NEW;
    END IF;
    NEW.turnover_pct := NULL;
    NEW.actual_turnover_pct := NULL;
    SELECT * INTO capital FROM public.stock
    WHERE id = NEW.stock_id AND capital_effective_date <= NEW.trade_date AND float_shares > 0;
    IF FOUND THEN
        NEW.turnover_pct := NEW.raw_volume * 100::numeric / capital.float_shares;
        IF capital.holder_report_date >= capital.capital_effective_date
           AND capital.holder_available_at <= ((NEW.trade_date + TIME '15:00') AT TIME ZONE 'Asia/Shanghai')
           AND capital.top10_float_shares < capital.float_shares THEN
            NEW.actual_turnover_pct := NEW.raw_volume * 100::numeric
                                      / (capital.float_shares - capital.top10_float_shares);
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_daily_turnover
BEFORE INSERT OR UPDATE OF raw_volume ON public.stock_daily_bar
FOR EACH ROW EXECUTE FUNCTION public.calculate_daily_turnover();
COMMIT;
