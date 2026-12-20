BEGIN;
CREATE TABLE strategy_activity_rule (  -- 异动规则，每行对应一条不可修改的规则
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,  -- 规则主键，供入池证据中的 rule_id 引用
    rule_code varchar(32) NOT NULL UNIQUE,  -- 当前唯一的规则编号，例如 R001
    rule_name text NOT NULL,  -- 供查看和检索的中文规则名称
    rule_type varchar(48) NOT NULL,  -- 计算类型，例如 VOLUME_RATIO，用于选择 Python 函数
    observation_days integer NOT NULL,  -- 本规则自异动日之后的观察天数，单位为市场交易日
    rule_params jsonb NOT NULL,  -- 结构化参数，含组合逻辑、均量窗口、比较符和倍数等
    description text NOT NULL,  -- 由参数自动生成的中文条件说明，写明阈值是否含等号
    gmt_create timestamptz NOT NULL DEFAULT now()  -- 本条记录的创建时间
);
COMMENT ON TABLE strategy_activity_rule IS '异动规则，每行对应一条不可修改的规则';
COMMENT ON COLUMN strategy_activity_rule.id IS '规则主键，供入池证据中的 rule_id 引用';
COMMENT ON COLUMN strategy_activity_rule.rule_code IS '当前唯一的规则编号，例如 R001';
COMMENT ON COLUMN strategy_activity_rule.rule_name IS '供查看和检索的中文规则名称';
COMMENT ON COLUMN strategy_activity_rule.rule_type IS '计算类型，例如 VOLUME_RATIO，用于选择 Python 函数';
COMMENT ON COLUMN strategy_activity_rule.observation_days IS '本规则自异动日之后的观察天数，单位为市场交易日';
COMMENT ON COLUMN strategy_activity_rule.rule_params IS '结构化参数，含组合逻辑、均量窗口、比较符和倍数等';
COMMENT ON COLUMN strategy_activity_rule.description IS '由参数自动生成的中文条件说明，写明阈值是否含等号';
COMMENT ON COLUMN strategy_activity_rule.gmt_create IS '本条记录的创建时间';

CREATE TABLE strategy_activity_cycle (  -- 异动观察周期，每行对应一只股票的一轮观察
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,  -- 观察周期主键，供每日跟踪和周期复盘引用
    stock_id bigint NOT NULL,  -- 股票 ID，关联数据模块 stock.id
    stock_code varchar(32) NOT NULL,  -- 入池时的股票代码，冗余展示并保留前导零
    activity_date date NOT NULL,  -- 首次命中异动规则的交易日 T0
    observation_days integer NOT NULL,  -- 首次命中规则的最长观察天数 N，含 T0 共 N+1 个日期
    end_date date NOT NULL,  -- 本轮最后一个观察日 T+N，当天再次命中仍归本轮
    observation_status smallint NOT NULL DEFAULT 1,  -- 观察状态，1 观察中，2 观察结束
    analysis_status smallint NOT NULL DEFAULT 0,  -- 周期复盘状态，0 未分析，1 待分析，2 分析中，3 已分析，4 分析失败
    rule_snapshot jsonb NOT NULL,  -- 入池时全部规则的 ID、编号、名称、类型、参数、观察天数及中文说明，供回查入池条件和分规则评价
    matched_rules jsonb NOT NULL,  -- 首次实际命中的规则列表，含规则 ID、行情版本、基准量、实测值和门槛
    gmt_create timestamptz NOT NULL DEFAULT now(),  -- 本条记录的创建时间
    gmt_modified timestamptz NOT NULL DEFAULT now(),  -- 最后一次更新本条记录的时间，由应用维护
    UNIQUE (stock_id, activity_date, observation_days)
);
COMMENT ON TABLE strategy_activity_cycle IS '异动观察周期，每行对应一只股票的一轮观察';
COMMENT ON COLUMN strategy_activity_cycle.id IS '观察周期主键，供每日跟踪和周期复盘引用';
COMMENT ON COLUMN strategy_activity_cycle.stock_id IS '股票 ID，关联数据模块 stock.id';
COMMENT ON COLUMN strategy_activity_cycle.stock_code IS '入池时的股票代码，冗余展示并保留前导零';
COMMENT ON COLUMN strategy_activity_cycle.activity_date IS '首次命中异动规则的交易日 T0';
COMMENT ON COLUMN strategy_activity_cycle.observation_days IS '首次命中规则的最长观察天数 N，含 T0 共 N+1 个日期';
COMMENT ON COLUMN strategy_activity_cycle.end_date IS '本轮最后一个观察日 T+N，当天再次命中仍归本轮';
COMMENT ON COLUMN strategy_activity_cycle.observation_status IS '观察状态，1 观察中，2 观察结束';
COMMENT ON COLUMN strategy_activity_cycle.analysis_status IS '周期复盘状态，0 未分析，1 待分析，2 分析中，3 已分析，4 分析失败';
COMMENT ON COLUMN strategy_activity_cycle.rule_snapshot IS '入池时全部规则的 ID、编号、名称、类型、参数、观察天数及中文说明，供回查入池条件和分规则评价';
COMMENT ON COLUMN strategy_activity_cycle.matched_rules IS '首次实际命中的规则列表，含规则 ID、行情版本、基准量、实测值和门槛';
COMMENT ON COLUMN strategy_activity_cycle.gmt_create IS '本条记录的创建时间';
COMMENT ON COLUMN strategy_activity_cycle.gmt_modified IS '最后一次更新本条记录的时间，由应用维护';
CREATE INDEX idx_strategy_activity_cycle_queue ON strategy_activity_cycle
    (observation_status, analysis_status, end_date);

CREATE TABLE strategy_market_analysis (  -- 市场环境分析，每个交易日一条，供当日全部股票共享
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,  -- 每日市场分析主键
    trade_date date NOT NULL UNIQUE,  -- 市场交易日，按北京时间归属，每日一条，供个股跟踪按日期关联
    market_analysis jsonb NOT NULL,  -- 大盘指数、市场广度、风格、解读及来源和截止时间等元数据
    industry_analysis jsonb NOT NULL,  -- 按行业代码保存板块表现、排名、资金和解读，空对象表示无可用行业数据
    theme_analysis jsonb NOT NULL,  -- 按题材代码保存热度、持续天数、催化与解读，空对象表示无可用题材数据
    capital_analysis jsonb NOT NULL,  -- 市场成交额、资金流向、单位和统计口径，空对象表示无可用资金数据
    analysis_summary text,  -- AI 当日市场综合判断及风险，空表示尚未生成
    gmt_create timestamptz NOT NULL DEFAULT now(),  -- 当日记录首次写入时间
    gmt_modified timestamptz NOT NULL DEFAULT now()  -- 最近补齐或修正时间，由应用更新
);
COMMENT ON TABLE strategy_market_analysis IS '市场环境分析，每个交易日一条，供当日全部股票共享';
COMMENT ON COLUMN strategy_market_analysis.id IS '每日市场分析主键';
COMMENT ON COLUMN strategy_market_analysis.trade_date IS '市场交易日，按北京时间归属，每日一条，供个股跟踪按日期关联';
COMMENT ON COLUMN strategy_market_analysis.market_analysis IS '大盘指数、市场广度、风格、解读及来源和截止时间等元数据';
COMMENT ON COLUMN strategy_market_analysis.industry_analysis IS '按行业代码保存板块表现、排名、资金和解读，空对象表示无可用行业数据';
COMMENT ON COLUMN strategy_market_analysis.theme_analysis IS '按题材代码保存热度、持续天数、催化与解读，空对象表示无可用题材数据';
COMMENT ON COLUMN strategy_market_analysis.capital_analysis IS '市场成交额、资金流向、单位和统计口径，空对象表示无可用资金数据';
COMMENT ON COLUMN strategy_market_analysis.analysis_summary IS 'AI 当日市场综合判断及风险，空表示尚未生成';
COMMENT ON COLUMN strategy_market_analysis.gmt_create IS '当日记录首次写入时间';
COMMENT ON COLUMN strategy_market_analysis.gmt_modified IS '最近补齐或修正时间，由应用更新';

CREATE TABLE strategy_daily_track (  -- 每日跟踪，每个观察周期每个交易日一份分析快照
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,  -- 每日跟踪主键，供周期复盘引用
    stock_id bigint NOT NULL,  -- 股票 ID，关联 stock.id
    stock_code varchar(32) NOT NULL,  -- 从异动池复制的股票代码，保留前导零
    cycle_id bigint NOT NULL,  -- 所属观察周期，关联 strategy_activity_cycle.id
    trade_date date NOT NULL,  -- 快照所属交易日，按北京时间确定
    analysis_data jsonb NOT NULL,  -- 当日分析快照，含行情、技术、市场、行业、题材、资金、消息、判断及元数据
    analysis_summary text NOT NULL,  -- 当日中文综合结论，停牌时说明停牌及观察限制
    gmt_create timestamptz NOT NULL DEFAULT now(),  -- 本条快照首次写入时间
    gmt_modified timestamptz NOT NULL DEFAULT now(),  -- 最后一次写入时间，由应用维护
    UNIQUE (cycle_id, trade_date)
);
COMMENT ON TABLE strategy_daily_track IS '每日跟踪，每个观察周期每个交易日一份分析快照';
COMMENT ON COLUMN strategy_daily_track.id IS '每日跟踪主键，供周期复盘引用';
COMMENT ON COLUMN strategy_daily_track.stock_id IS '股票 ID，关联 stock.id';
COMMENT ON COLUMN strategy_daily_track.stock_code IS '从异动池复制的股票代码，保留前导零';
COMMENT ON COLUMN strategy_daily_track.cycle_id IS '所属观察周期，关联 strategy_activity_cycle.id';
COMMENT ON COLUMN strategy_daily_track.trade_date IS '快照所属交易日，按北京时间确定';
COMMENT ON COLUMN strategy_daily_track.analysis_data IS '当日分析快照，含行情、技术、市场、行业、题材、资金、消息、判断及元数据';
COMMENT ON COLUMN strategy_daily_track.analysis_summary IS '当日中文综合结论，停牌时说明停牌及观察限制';
COMMENT ON COLUMN strategy_daily_track.gmt_create IS '本条快照首次写入时间';
COMMENT ON COLUMN strategy_daily_track.gmt_modified IS '最后一次写入时间，由应用维护';
CREATE INDEX idx_strategy_daily_stock ON strategy_daily_track (stock_code, trade_date DESC);

CREATE TABLE strategy_activity_cycle_analysis (  -- 单周期分析，每个观察周期一条当前复盘结论
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,  -- 单周期复盘主键
    stock_id bigint NOT NULL,  -- 股票 ID，关联 stock.id
    stock_code varchar(32) NOT NULL,  -- 从观察周期复制的股票代码，保留前导零
    cycle_id bigint NOT NULL UNIQUE,  -- 所属观察周期，关联 strategy_activity_cycle.id，每个周期最多一条结论
    evaluation_result smallint NOT NULL,  -- 整轮评价，1 成功，2 失败，3 未达标，4 不可评价
    evaluation_data jsonb NOT NULL,  -- 评价目标、基准价、整轮收益与风险、首次达标时间及各命中规则的独立评价
    analysis_data jsonb NOT NULL,  -- 周期特征、关键转折、每日判断核验及快照依据
    analysis_summary text NOT NULL,  -- 本轮中文复盘总结，含支持证据、反证和局限
    strategy_findings jsonb NOT NULL DEFAULT '[]',  -- 本轮提炼的规律、最早可识别日、证据及失效条件，空数组表示无可验证规律
    gmt_create timestamptz NOT NULL DEFAULT now(),  -- 首次成功生成复盘结论的时间
    gmt_modified timestamptz NOT NULL DEFAULT now()  -- 最近一次成功保存结论的时间，由应用更新
);
COMMENT ON TABLE strategy_activity_cycle_analysis IS '单周期分析，每个观察周期一条当前复盘结论';
COMMENT ON COLUMN strategy_activity_cycle_analysis.id IS '单周期复盘主键';
COMMENT ON COLUMN strategy_activity_cycle_analysis.stock_id IS '股票 ID，关联 stock.id';
COMMENT ON COLUMN strategy_activity_cycle_analysis.stock_code IS '从观察周期复制的股票代码，保留前导零';
COMMENT ON COLUMN strategy_activity_cycle_analysis.cycle_id IS '所属观察周期，关联 strategy_activity_cycle.id，每个周期最多一条结论';
COMMENT ON COLUMN strategy_activity_cycle_analysis.evaluation_result IS '整轮评价，1 成功，2 失败，3 未达标，4 不可评价';
COMMENT ON COLUMN strategy_activity_cycle_analysis.evaluation_data IS '评价目标、基准价、整轮收益与风险、首次达标时间及各命中规则的独立评价';
COMMENT ON COLUMN strategy_activity_cycle_analysis.analysis_data IS '周期特征、关键转折、每日判断核验及快照依据';
COMMENT ON COLUMN strategy_activity_cycle_analysis.analysis_summary IS '本轮中文复盘总结，含支持证据、反证和局限';
COMMENT ON COLUMN strategy_activity_cycle_analysis.strategy_findings IS '本轮提炼的规律、最早可识别日、证据及失效条件，空数组表示无可验证规律';
COMMENT ON COLUMN strategy_activity_cycle_analysis.gmt_create IS '首次成功生成复盘结论的时间';
COMMENT ON COLUMN strategy_activity_cycle_analysis.gmt_modified IS '最近一次成功保存结论的时间，由应用更新';
COMMIT;
