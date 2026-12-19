-- Run once as the table owner. Duplicate stock/date keys abort the transaction.
BEGIN;
SET LOCAL lock_timeout = '5s';
LOCK TABLE public.stock_daily_bar IN ACCESS EXCLUSIVE MODE;
ALTER TABLE public.stock_daily_bar
    ADD CONSTRAINT uk_stock_daily_bar_stock_id_trade_date UNIQUE (stock_id, trade_date);
ALTER TABLE public.stock_daily_bar DROP COLUMN revision;
CREATE INDEX idx_stock_daily_bar_date_stock ON public.stock_daily_bar (trade_date, stock_id);
COMMENT ON TABLE public.stock_daily_bar IS '股票前复权日 K 线，每只股票每个交易日只保留最新行情';
COMMENT ON COLUMN public.stock_daily_bar.available_at IS '当前日线观测时间';

-- Only fill missing references when all intervening dates are accounted for.
WITH ordered AS (
    SELECT id, stock_id, trade_date, source_code, prev_close,
           lag(trade_date) OVER w AS prior_day,
           lag(source_code) OVER w AS prior_source,
           lag(close_price) OVER w AS prior_close
    FROM public.stock_daily_bar
    WINDOW w AS (PARTITION BY stock_id ORDER BY trade_date)
)
UPDATE public.stock_daily_bar AS b
SET prev_close = o.prior_close, gmt_modified = CURRENT_TIMESTAMP
FROM ordered AS o
WHERE b.id = o.id AND o.prev_close IS NULL
  AND o.source_code = 'hithink_forward' AND o.prior_source = o.source_code
  AND (SELECT count(*) FROM public.trade_calendar AS c
       WHERE c.calendar_date BETWEEN o.prior_day AND o.trade_date
         AND CASE WHEN c.calendar_date IN (o.prior_day, o.trade_date) THEN c.is_open
                  ELSE NOT c.is_open OR (
                      SELECT s.is_suspended FROM public.stock_daily_status AS s
                      WHERE s.stock_id = o.stock_id AND s.trade_date = c.calendar_date
                      ORDER BY s.revision DESC LIMIT 1
                  ) END) = o.trade_date - o.prior_day + 1;
COMMIT;
