-- PostgreSQL。关联 ID 由应用校验，不建物理外键。更新时由应用同步写入 gmt_modified。
BEGIN;

CREATE TABLE stock (
    id bigint GENERATED ALWAYS AS IDENTITY,
    stock_code varchar(32) NOT NULL,
    stock_name varchar(100) NOT NULL,
    exchange_code varchar(16) NOT NULL,
    currency_code char(3) NOT NULL DEFAULT 'CNY',
    listing_board varchar(32),
    list_date date,
    delist_date date,
    source_code varchar(64) NOT NULL,
    gmt_create timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    gmt_modified timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_stock_id PRIMARY KEY (id),
    CONSTRAINT uk_stock_exchange_code_stock_code UNIQUE (exchange_code, stock_code),
    CONSTRAINT ck_stock_dates CHECK (delist_date >= list_date),
    CONSTRAINT ck_stock_name CHECK (btrim(stock_name) <> '' AND btrim(stock_code) <> '')
);
CREATE INDEX idx_stock_stock_name ON stock (stock_name);

COMMENT ON TABLE stock IS '股票主表';
COMMENT ON COLUMN stock.id IS '主键';
COMMENT ON COLUMN stock.stock_code IS '系统标准股票代码，保留前导零';
COMMENT ON COLUMN stock.stock_name IS '股票当前简称';
COMMENT ON COLUMN stock.exchange_code IS '交易所代码';
COMMENT ON COLUMN stock.currency_code IS '计价币种';
COMMENT ON COLUMN stock.listing_board IS '上市板块';
COMMENT ON COLUMN stock.list_date IS '上市日期';
COMMENT ON COLUMN stock.delist_date IS '退市日期';
COMMENT ON COLUMN stock.source_code IS '数据来源标识';
COMMENT ON COLUMN stock.gmt_create IS '创建时间';
COMMENT ON COLUMN stock.gmt_modified IS '最后修改时间';

CREATE TABLE stock_profile (
    id bigint GENERATED ALWAYS AS IDENTITY,
    stock_id bigint NOT NULL,
    stock_code varchar(32) NOT NULL,
    stock_name varchar(100) NOT NULL,
    company_name varchar(200) NOT NULL,
    registered_region varchar(128),
    company_intro text,
    source_code varchar(64) NOT NULL,
    source_url text,
    available_at timestamptz NOT NULL,
    gmt_create timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    gmt_modified timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_stock_profile_id PRIMARY KEY (id)
);

COMMENT ON TABLE stock_profile IS '股票基本资料历史';
COMMENT ON COLUMN stock_profile.id IS '主键';
COMMENT ON COLUMN stock_profile.stock_id IS '股票 ID，关联 stock.id';
COMMENT ON COLUMN stock_profile.stock_code IS '股票代码，写入时从 stock.stock_code 复制，保留前导零';
COMMENT ON COLUMN stock_profile.stock_name IS '当期股票简称';
COMMENT ON COLUMN stock_profile.company_name IS '公司全称';
COMMENT ON COLUMN stock_profile.registered_region IS '注册地区';
COMMENT ON COLUMN stock_profile.company_intro IS '公司简介';
COMMENT ON COLUMN stock_profile.source_code IS '数据来源标识';
COMMENT ON COLUMN stock_profile.source_url IS '资料原文链接';
COMMENT ON COLUMN stock_profile.available_at IS '本版资料可知时间';
COMMENT ON COLUMN stock_profile.gmt_create IS '创建时间';
COMMENT ON COLUMN stock_profile.gmt_modified IS '最后修改时间';

CREATE TABLE stock_business (
    id bigint GENERATED ALWAYS AS IDENTITY,
    stock_id bigint NOT NULL,
    stock_code varchar(32) NOT NULL,
    report_date date NOT NULL,
    main_business text NOT NULL,
    main_product text,
    source_code varchar(64) NOT NULL,
    source_url text,
    available_at timestamptz NOT NULL,
    gmt_create timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    gmt_modified timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_stock_business_id PRIMARY KEY (id)
);

COMMENT ON TABLE stock_business IS '股票主营业务披露记录';
COMMENT ON COLUMN stock_business.id IS '主键';
COMMENT ON COLUMN stock_business.stock_id IS '股票 ID，关联 stock.id';
COMMENT ON COLUMN stock_business.stock_code IS '股票代码，写入时从 stock.stock_code 复制，保留前导零';
COMMENT ON COLUMN stock_business.report_date IS '报告期末';
COMMENT ON COLUMN stock_business.main_business IS '主营业务';
COMMENT ON COLUMN stock_business.main_product IS '主要产品或服务';
COMMENT ON COLUMN stock_business.source_code IS '数据来源标识';
COMMENT ON COLUMN stock_business.source_url IS '披露原文链接';
COMMENT ON COLUMN stock_business.available_at IS '本版披露可知时间';
COMMENT ON COLUMN stock_business.gmt_create IS '创建时间';
COMMENT ON COLUMN stock_business.gmt_modified IS '最后修改时间';

CREATE TABLE tag (
    id bigint GENERATED ALWAYS AS IDENTITY,
    tag_type smallint NOT NULL,
    tag_name varchar(128) NOT NULL,
    description text,
    gmt_create timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    gmt_modified timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_tag_id PRIMARY KEY (id),
    CONSTRAINT uk_tag_type_name UNIQUE (tag_type, tag_name),
    CONSTRAINT ck_tag_type CHECK (tag_type IN (1, 2, 3)),
    CONSTRAINT ck_tag_name CHECK (tag_name = btrim(tag_name) AND tag_name <> '')
);

COMMENT ON TABLE tag IS '统一标签字典，类型创建后不变';
COMMENT ON COLUMN tag.id IS '标签 ID';
COMMENT ON COLUMN tag.tag_type IS '1 行业，2 题材，3 热点新闻';
COMMENT ON COLUMN tag.tag_name IS '同类型内唯一的规范名称';
COMMENT ON COLUMN tag.description IS '标签含义及适用范围';
COMMENT ON COLUMN tag.gmt_create IS '创建时间';
COMMENT ON COLUMN tag.gmt_modified IS '最后修改时间';

CREATE TABLE stock_tag (
    id bigint GENERATED ALWAYS AS IDENTITY,
    stock_id bigint NOT NULL,
    stock_code varchar(32) NOT NULL,
    tag_id bigint NOT NULL,
    is_active boolean NOT NULL,
    available_at timestamptz NOT NULL,
    source_code varchar(64) NOT NULL,
    gmt_create timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    gmt_modified timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_stock_tag_id PRIMARY KEY (id)
);
CREATE INDEX idx_stock_tag_tag_id_stock_id_time ON stock_tag (tag_id, stock_id, available_at DESC);

COMMENT ON TABLE stock_tag IS '股票标签关联，打标和撤标时追加';
COMMENT ON COLUMN stock_tag.id IS '主键';
COMMENT ON COLUMN stock_tag.stock_id IS '股票 ID，关联 stock.id';
COMMENT ON COLUMN stock_tag.stock_code IS '股票代码，写入时从 stock.stock_code 复制，保留前导零';
COMMENT ON COLUMN stock_tag.tag_id IS '关联 tag.id，应用校验仅允许行业或题材标签';
COMMENT ON COLUMN stock_tag.is_active IS '变更后是否有效，真为打标，假为撤标';
COMMENT ON COLUMN stock_tag.available_at IS '变更首次可知时间';
COMMENT ON COLUMN stock_tag.source_code IS '标注来源';
COMMENT ON COLUMN stock_tag.gmt_create IS '创建时间';
COMMENT ON COLUMN stock_tag.gmt_modified IS '最后修改时间';

CREATE TABLE news_item (
    id bigint GENERATED ALWAYS AS IDENTITY,
    source_code varchar(64) NOT NULL,
    source_item_id varchar(200) NOT NULL,
    news_type smallint NOT NULL,
    title varchar(512) NOT NULL,
    summary text,
    publisher varchar(200),
    source_url text,
    publish_date date NOT NULL,
    published_at timestamptz,
    available_at timestamptz NOT NULL,
    gmt_create timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    gmt_modified timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_news_item_id PRIMARY KEY (id),
    CONSTRAINT uk_news_item_source_code_news_type_source_item_id UNIQUE (source_code, news_type, source_item_id),
    CONSTRAINT ck_news_item_news_type CHECK (news_type IN (1, 2, 3)),
    CONSTRAINT ck_news_item_available_at CHECK (available_at >= published_at)
);
CREATE INDEX idx_news_item_publish_date ON news_item (publish_date DESC, id DESC);

COMMENT ON TABLE news_item IS '新闻、公告与热点专题';
COMMENT ON COLUMN news_item.id IS '主键';
COMMENT ON COLUMN news_item.source_code IS '数据来源标识';
COMMENT ON COLUMN news_item.source_item_id IS '来源内资讯标识';
COMMENT ON COLUMN news_item.news_type IS '类型，1 新闻，2 公告，3 专题';
COMMENT ON COLUMN news_item.title IS '标题';
COMMENT ON COLUMN news_item.summary IS '摘要';
COMMENT ON COLUMN news_item.publisher IS '原发布方';
COMMENT ON COLUMN news_item.source_url IS '原文链接';
COMMENT ON COLUMN news_item.publish_date IS '发布日期';
COMMENT ON COLUMN news_item.published_at IS '精确发布时间，只有日期时留空';
COMMENT ON COLUMN news_item.available_at IS '资讯首次可知时间';
COMMENT ON COLUMN news_item.gmt_create IS '创建时间';
COMMENT ON COLUMN news_item.gmt_modified IS '最后修改时间';

CREATE TABLE news_tag (
    id bigint GENERATED ALWAYS AS IDENTITY,
    news_id bigint NOT NULL,
    tag_id bigint NOT NULL,
    is_active boolean NOT NULL,
    available_at timestamptz NOT NULL,
    source_code varchar(64) NOT NULL,
    gmt_create timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    gmt_modified timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_news_tag_id PRIMARY KEY (id)
);
CREATE INDEX idx_news_tag_tag_id_news_id_time ON news_tag (tag_id, news_id, available_at DESC);

COMMENT ON TABLE news_tag IS '新闻标签关联，打标和撤标时追加';
COMMENT ON COLUMN news_tag.id IS '主键';
COMMENT ON COLUMN news_tag.news_id IS '新闻 ID，关联 news_item.id';
COMMENT ON COLUMN news_tag.tag_id IS '关联 tag.id，应用校验仅允许热点新闻标签';
COMMENT ON COLUMN news_tag.is_active IS '变更后是否有效，真为打标，假为撤标';
COMMENT ON COLUMN news_tag.available_at IS '变更首次可知时间';
COMMENT ON COLUMN news_tag.source_code IS '标注来源';
COMMENT ON COLUMN news_tag.gmt_create IS '创建时间';
COMMENT ON COLUMN news_tag.gmt_modified IS '最后修改时间';

CREATE TABLE stock_news (
    id bigint GENERATED ALWAYS AS IDENTITY,
    stock_id bigint NOT NULL,
    stock_code varchar(32) NOT NULL,
    news_id bigint NOT NULL,
    is_important boolean NOT NULL DEFAULT false,
    relation_reason text,
    available_at timestamptz NOT NULL,
    gmt_create timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    gmt_modified timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_stock_news_id PRIMARY KEY (id),
    CONSTRAINT uk_stock_news_stock_id_news_id UNIQUE (stock_id, news_id)
);
CREATE INDEX idx_stock_news_news_id ON stock_news (news_id);
CREATE INDEX idx_stock_news_important ON stock_news (stock_id, is_important, available_at DESC);

COMMENT ON TABLE stock_news IS '股票与热点资讯关联';
COMMENT ON COLUMN stock_news.id IS '主键';
COMMENT ON COLUMN stock_news.stock_id IS '股票 ID，关联 stock.id';
COMMENT ON COLUMN stock_news.stock_code IS '股票代码，写入时从 stock.stock_code 复制，保留前导零';
COMMENT ON COLUMN stock_news.news_id IS '资讯 ID，关联 news_item.id';
COMMENT ON COLUMN stock_news.is_important IS '是否为该股票的重要资讯';
COMMENT ON COLUMN stock_news.relation_reason IS '关联或入选热点的原因';
COMMENT ON COLUMN stock_news.available_at IS '关联关系首次可知时间';
COMMENT ON COLUMN stock_news.gmt_create IS '创建时间';
COMMENT ON COLUMN stock_news.gmt_modified IS '最后修改时间';

CREATE TABLE stock_daily_bar (
    id bigint GENERATED ALWAYS AS IDENTITY,
    stock_id bigint NOT NULL,
    stock_code varchar(32) NOT NULL,
    exchange_code varchar(16) NOT NULL,
    trade_date date NOT NULL,
    revision integer NOT NULL DEFAULT 1,
    open_price numeric(20,6) NOT NULL,
    high_price numeric(20,6) NOT NULL,
    low_price numeric(20,6) NOT NULL,
    close_price numeric(20,6) NOT NULL,
    prev_close numeric(20,6),
    volume bigint NOT NULL,
    amount numeric(24,4) NOT NULL,
    change_amount numeric(20,6) GENERATED ALWAYS AS (close_price - prev_close) STORED,
    change_pct numeric(24,6) GENERATED ALWAYS AS ((close_price - prev_close) * 100 / NULLIF(prev_close, 0)) STORED,
    amplitude_pct numeric(24,6) GENERATED ALWAYS AS ((high_price - low_price) * 100 / NULLIF(prev_close, 0)) STORED,
    turnover_pct numeric(16,6),
    source_code varchar(64) NOT NULL,
    available_at timestamptz NOT NULL,
    gmt_create timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    gmt_modified timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_stock_daily_bar_id PRIMARY KEY (id),
    CONSTRAINT uk_stock_daily_bar_stock_id_trade_date_revision UNIQUE (stock_id, trade_date, revision),
    CONSTRAINT ck_stock_daily_bar_revision CHECK (revision > 0),
    CONSTRAINT ck_stock_daily_bar_price CHECK (low_price > 0 AND open_price BETWEEN low_price AND high_price AND close_price BETWEEN low_price AND high_price),
    CONSTRAINT ck_stock_daily_bar_prev_close CHECK (prev_close > 0),
    CONSTRAINT ck_stock_daily_bar_volume_amount CHECK (volume >= 0 AND amount >= 0),
    CONSTRAINT ck_stock_daily_bar_turnover CHECK (turnover_pct >= 0)
);
CREATE INDEX idx_stock_daily_bar_date_stock ON stock_daily_bar (trade_date, stock_id, revision DESC);

COMMENT ON TABLE stock_daily_bar IS '股票前复权日 K 线，按股票与交易日取可见的最大修订号';
COMMENT ON COLUMN stock_daily_bar.id IS '主键';
COMMENT ON COLUMN stock_daily_bar.stock_id IS '股票 ID，关联 stock.id';
COMMENT ON COLUMN stock_daily_bar.stock_code IS '股票代码，写入时从 stock.stock_code 复制，保留前导零';
COMMENT ON COLUMN stock_daily_bar.exchange_code IS '交易所代码，写入时从 stock.exchange_code 复制';
COMMENT ON COLUMN stock_daily_bar.trade_date IS '交易日';
COMMENT ON COLUMN stock_daily_bar.revision IS '同一交易日修订号，从 1 递增';
COMMENT ON COLUMN stock_daily_bar.open_price IS '开盘价，元';
COMMENT ON COLUMN stock_daily_bar.high_price IS '最高价，元';
COMMENT ON COLUMN stock_daily_bar.low_price IS '最低价，元';
COMMENT ON COLUMN stock_daily_bar.close_price IS '收盘价，元';
COMMENT ON COLUMN stock_daily_bar.prev_close IS '有效前收参考价，元，无可比基准时为空';
COMMENT ON COLUMN stock_daily_bar.volume IS '成交量，股';
COMMENT ON COLUMN stock_daily_bar.amount IS '成交额，元';
COMMENT ON COLUMN stock_daily_bar.change_amount IS '涨跌额，元';
COMMENT ON COLUMN stock_daily_bar.change_pct IS '涨跌幅，5 表示上涨 5%';
COMMENT ON COLUMN stock_daily_bar.amplitude_pct IS '振幅，百分数';
COMMENT ON COLUMN stock_daily_bar.turnover_pct IS '换手率，百分数';
COMMENT ON COLUMN stock_daily_bar.source_code IS '数据来源标识';
COMMENT ON COLUMN stock_daily_bar.available_at IS '本版日线可知时间';
COMMENT ON COLUMN stock_daily_bar.gmt_create IS '创建时间';
COMMENT ON COLUMN stock_daily_bar.gmt_modified IS '最后修改时间';

CREATE TABLE stock_daily_status (
    id bigint GENERATED ALWAYS AS IDENTITY,
    stock_id bigint NOT NULL,
    stock_code varchar(32) NOT NULL,
    exchange_code varchar(16) NOT NULL,
    trade_date date NOT NULL,
    revision integer NOT NULL DEFAULT 1,
    is_suspended boolean,
    is_st boolean,
    limit_up_price numeric(20,6),
    limit_down_price numeric(20,6),
    source_code varchar(64) NOT NULL,
    available_at timestamptz NOT NULL,
    gmt_create timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    gmt_modified timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_stock_daily_status_id PRIMARY KEY (id),
    CONSTRAINT uk_stock_daily_status_stock_id_trade_date_revision UNIQUE (stock_id, trade_date, revision),
    CONSTRAINT ck_stock_daily_status_revision CHECK (revision > 0),
    CONSTRAINT ck_stock_daily_status_limits CHECK (limit_up_price >= limit_down_price AND limit_down_price > 0 AND limit_up_price > 0)
);

COMMENT ON TABLE stock_daily_status IS '个股每日交易状态，停牌可单独记录';
COMMENT ON COLUMN stock_daily_status.id IS '主键';
COMMENT ON COLUMN stock_daily_status.stock_id IS '股票 ID，关联 stock.id';
COMMENT ON COLUMN stock_daily_status.stock_code IS '股票代码，写入时从 stock.stock_code 复制，保留前导零';
COMMENT ON COLUMN stock_daily_status.exchange_code IS '交易所代码，写入时从 stock.exchange_code 复制';
COMMENT ON COLUMN stock_daily_status.trade_date IS '交易日';
COMMENT ON COLUMN stock_daily_status.revision IS '修订号';
COMMENT ON COLUMN stock_daily_status.is_suspended IS '是否停牌，未知为空';
COMMENT ON COLUMN stock_daily_status.is_st IS '是否风险警示，未知为空';
COMMENT ON COLUMN stock_daily_status.limit_up_price IS '涨停价，元';
COMMENT ON COLUMN stock_daily_status.limit_down_price IS '跌停价，元';
COMMENT ON COLUMN stock_daily_status.source_code IS '数据来源标识';
COMMENT ON COLUMN stock_daily_status.available_at IS '本版状态可知时间';
COMMENT ON COLUMN stock_daily_status.gmt_create IS '创建时间';
COMMENT ON COLUMN stock_daily_status.gmt_modified IS '最后修改时间';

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

COMMIT;
