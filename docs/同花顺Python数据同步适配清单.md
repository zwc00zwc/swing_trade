# 同花顺 Python 数据同步适配清单

2026-12-16 · [数据模块技术方案](数据模块技术方案.md) · [运行手册](运行手册.md) · [项目检索](../README.md)

## 接入边界

核查本机 Financial-API 仓库版本 `7ca5f59`。远端使用 `python/toolkit/fuyao/scripts/fuyao_client.py`，本地库读取使用 `python/marketdb/sdk.py`。下表的“可接入”表示字段足以设计同步，股票目录和交易日历已接入本项目的 PostgreSQL 写入流程。

| 项目表 | Python 入口 | 覆盖与处理 |
|---|---|---|
| `trade_calendar` | `calendar_trading_days` | 已接入，滚动保留最近一年 |
| `stock` | `tickers_list` | 已接入。按交易所和代码匹配，保留前导零。简称、币种、上市日期可取。上市板块按代码派生，上市日期缺失保留空值，当前目录不能证明退市日期 |
| `stock_daily_bar` | `prices_historical_batch`、`prices_snapshot` | [已接入前复权日线](../scripts/sync_daily_bars.py)，同步开高低收、成交股数和成交额。快照前收、换手率待核验。涨跌额、涨跌幅、振幅由 PostgreSQL 生成 |
| `stock_daily_status` | `special_data_limit_up_pool`、`special_data_limit_down_pool`、`special_data_limit_break_pool` | 仅能提供部分事件线索。未找到覆盖全市场逐日停牌、ST 和上下限价的完整接口。未入池不能推断状态为否 |
| `tag` | `index_catalog_ths_index_list` | 行业用 industry，题材用 cn_concept。按类型和规范名称匹配。地域和特色指数暂不映射 |
| `stock_tag` | `index_constituents_ths_stock_list` | 每个板块代码取一份当前名单，按成分股 thscode 关联 stock.id。完整核验后追加打标或撤标记录，第一次观测前归属未知 |
| `news_item` | `news_stock_timeline_list`、`news_notice_list`、`news_topic_hot_list` | 分别映射新闻、公告、专题。保留原始 ID、标题、摘要、来源、链接和时间。只有日期的记录不补造精确时刻 |
| `stock_news` | 个股新闻流和公告列表 | 通过查询代码建立候选关联。明确涉及股票后才参与热点聚合。重要性和关联原因需要业务判断 |
| `news_tag` | 专题、异动解读和新闻内容 | 需要本地提取事件和归一化，关联 tag_type=3。未发现可直接导入的完整新闻与热点标签对应表 |
| `stock_profile` | `tickers_list`、定期报告 | 有简称，未找到可直接完整提供公司全称、注册地区、公司简介的股票资料接口。当前表要求公司全称，不能仅靠简称插入 |
| `stock_business` | `news_notice_list`、`news_notice_detail` | 可定位定期报告。主营业务和主要产品需从披露原文提取并核验，或补充其他来源。利润表中的营业收入不代表主营业务描述 |

## 只读实测

数据由同花顺金融数据 API 提供。2026-12-16 06:04 北京时间，使用本项目 Python 虚拟环境测试。股票样本为移远通信和同花顺，个股资讯样本为移远通信。只检查返回字段和数量，未入库。此前股票目录同步于当日 05:41 完成，回读匹配 5,587 条。

| 入口 | 本次结果 | 适配注意点 |
|---|---|---|
| 交易日历 | 243 个日期，2025-12-16 至 2026-12-16 | 包含查询当天，不表示已收盘 |
| 不复权批量日线 | 2026-12-07 至 12-15 返回 2 组，首组 7 条 | 仅有日期、开高低收和量额 |
| 最新快照、估值 | 各返回 2 只 | 快照有前收及涨跌幅，估值有 PE、PB、PS、PCF 等 |
| 除权事件 | 移远通信返回 10 条 | 除权日期、每股分红和送转字段，仍需计算和校验复权因子 |
| 行业、概念 | 320 个行业、390 个概念，分别抽取首个板块返回 29 和 1,069 个成员 | 只抽查 2 个板块，未验证全部 710 个板块的成员覆盖 |
| 分时新闻、公告、热门专题 | 分别返回 20、3、6 条 | 均为单次取样。专题有重要和置顶标志，未直接给出股票关联 |
| 涨停池、热股榜 | 12 月 15 日涨停池抽取 3 条，热股榜抽取 5 条 | 仅限相应榜单 |
| 个股异动解读 | 两只股票合计返回空列表 | 本次没有样本，不推断缺权限或没有异动 |

## 首批开发顺序

1. **交易日历与前复权日线**。先用 `calendar_trading_days()` 获取固定一年响应，校验后滚动保留一年。长期回补另备完整交易日历。按 `stock.exchange_code + stock.stock_code` 构造完整代码，用 `prices_historical_batch(codes, start_ms, end_ms, interval="1d", adjust="forward")`。比较最近 3 个已有交易日的开高低收，价格变化时重拉该股近一年。每批最多 10 个代码、最长 10 个自然年。以 5,587 只计算，单窗口至少 559 批。逐批核对代码和日期，区分整组漏返、空组和日期缺口。按需重试失败范围。
2. **盘后核验**。`prices_snapshot(fetch_all_market=True)` 可分页取得最新快照。核实每只股票的交易日及收盘量价后再考虑使用 prev_price。Python 封装返回列表，未保留完整响应时间元数据，仅凭采集日期不能确认单股行情所属日。历史前收不明时留空。当前 ACTIVITY5 依赖 prev_close，需报告不可计算家数，避免把缺数据误读为无命中。
3. **行业与题材**。两份目录加每个板块一次成分查询。建议在发布清单保留来源板块代码和本地标签 ID 的映射，避免板块改名产生重复。板块请求失败不批量撤标。
4. **公告与新闻**。先按关注股票试跑。新闻流按 has_more 与 offset 翻页，公告按 next_ctime 原样翻页。来源内 ID 保留字符串。同一热点涉及多篇报道时先按股票去重，再关联当日行情。
5. **补足状态与复权依据**。`corp_actions_adjustment_factors` 可提供复权相关资料，需独立保存及核对口径。涨停池提供池内 is_st、涨停原因和连板信息。跌停池、炸板池可补部分个股换手率。独立记录这些事件，不能直接代替每日交易状态。S001 的历史 ST、停牌、涨停次数及复权口径核验依赖这些数据。

### 日线字段映射

| 源字段 | 项目字段 | 校验 |
|---|---|---|
| 分组 thscode | stock_id、stock_code、exchange_code | 按交易所和代码匹配主表，不能按返回位置关联 |
| date_ms | trade_date | 按 Asia/Shanghai 转自然日 |
| open_price、high_price、low_price、close_price | 同名字段 | 前复权，元，检查价格上下界 |
| volume、turnover | volume、amount | 股、元，turnover 表示成交额 |
| 快照 prev_price | prev_close | 只补已核验的对应交易日 |
| 本地维护 | revision、available_at、source_code | 按规范化内容变更追加修订，未确认历史可知时间时标注回补限制 |

## 其他能力和边界

- 如已有可用的 Financial-API 本地库，按日期分段使用 `MarketDB.get_panel(adjust="none")` 加快全市场初始化，或用 `get_daily` 查询少量标的。该库需要事先导入数据，和本项目发布的 Parquet 结构不同。
- `index_prices_historical_batch` 可取指数行情。与本地标签等权涨跌分开展示。财务三表、财务指标、估值、集合竞价、热股榜、龙虎榜、异动解读等后续可扩展分析，当前没有对应的完整业务表。
- 本地 Financial-API 的 `docs/api/a-share/capital-flow.md` 将主力资金历史、快照和分钟序列列为客户端专用。现有 Python 对外接口不能据此设计全市场净流入同步。成交额、热股排名和龙虎榜分别反映不同范围的信息。
- PostgreSQL 已有 11 张表。任务检查点、调整因子和数据发布清单还需确定存储位置。项目现有 `publish` 仅导出股票目录与日线，不含标签、新闻及交易状态。
