CREATE TABLE IF NOT EXISTS public.trade_calendar (
    id bigint GENERATED ALWAYS AS IDENTITY,
    calendar_date date NOT NULL,
    is_open boolean NOT NULL,
    source_code varchar(64) NOT NULL,
    gmt_create timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    gmt_modified timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_trade_calendar_id PRIMARY KEY (id),
    CONSTRAINT uk_trade_calendar_calendar_date UNIQUE (calendar_date)
);

COMMENT ON TABLE public.trade_calendar IS '沪深北 A 股共用交易日历，无记录表示未知';
COMMENT ON COLUMN public.trade_calendar.id IS '主键';
COMMENT ON COLUMN public.trade_calendar.calendar_date IS '北京时间自然日';
COMMENT ON COLUMN public.trade_calendar.is_open IS '当日市场是否开市，不反映个股停牌';
COMMENT ON COLUMN public.trade_calendar.source_code IS '数据来源标识';
COMMENT ON COLUMN public.trade_calendar.gmt_create IS '创建时间';
COMMENT ON COLUMN public.trade_calendar.gmt_modified IS '最后修改时间';
