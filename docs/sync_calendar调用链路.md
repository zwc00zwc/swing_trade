# sync_calendar 交易日历同步调用链

[返回技术方案第 5.3 节](数据模块技术方案.md#53-交易日历同步) · [运行手册](运行手册.md#交易日历) · [离线测试](../scripts/tests/test_calendar.py)

**入口先查本地。** 今天已有记录时，即使是休市日也直接结束。只有今天缺失，才会加载同花顺客户端。预览同样执行本地检查。

## 调用流程图

```mermaid
flowchart TD
    A["main() 解析参数"] --> B["run() 调用 connection_factory() 和 connect()"]
    B --> C["table_exists() 检查表是否存在"]
    C -->|有表| D{"read_window() 查今天<br/>有记录？"}
    D -->|有| E["结束，不请求同花顺"]
    D -->|无| F["fetch_days() 调用 load_client()"]
    C -->|无表且指定初始化| F
    C -->|无表且未初始化| X["report_error() 报错退出"]
    F --> G["calendar_trading_days() 调用 _get() 取开市日"]
    G --> H["normalize() 调用 year_start() 和 parse_day()<br/>逐日生成 TradeCalendarDay"]
    H --> I{"启用 --apply？"}
    I -->|否| J["read_window() 和 differences()<br/>输出预计新增和更新数量后结束"]
    I -->|是| K["开启事务，按需 initialize() 建表"]
    K --> L["write() 核对区间，lock() 锁表<br/>read_window() 读取全年记录"]
    L --> M{"其他任务已写入今天？"}
    M -->|是| N["结束，不再写入或清理"]
    M -->|否| O["differences() 按日期比较状态"]
    O --> P["insert() 新增缺失日期<br/>update() 仅更新变化状态"]
    P --> Q{"read_window() 全年核验通过？"}
    Q -->|否| R["回滚本次事务并报错"]
    Q -->|是| S["prune() 清理过期记录，提交事务"]
    S --> T["重新 connect() 和 read_window()<br/>复核全年状态并输出结果"]
```

## 方法索引

| 方法 | 主要逻辑 |
|---|---|
| [main()](../scripts/sync_calendar.py) | 解析 `--root`、`--apply`、`--init`。初始化须同时启用写入。参数错误退出码为 2。 |
| [run()](../src/service/calendar_service.py) | 按北京时间执行当天检查。先读库，再按需请求。预览不建表、不写库。写入模式管理事务并在提交后重新连接复核。 |
| [connection_factory()、connect()](../src/repository/postgres/connection.py) | 调用 [database_url()](../src/common/config.py) 获取连接配置，缺失时交互获取密码。连接超时 8 秒，显式事务只包围本地写入与清理。 |
| [table_exists()、initialize()](../src/repository/postgres/calendar.py) | 前者用 `to_regclass` 检查表。后者仅在初始化模式下调用，表不存在才执行[建表脚本](../scripts/migrations/001_trade_calendar.sql)。 |
| [read_window()](../src/repository/postgres/calendar.py) | 按起止日期读取日期与状态。首次只查今天，后续按需用于预览比对、锁表后重读、事务内核验和提交后复核。 |
| [fetch_days()](../src/repository/hithink/calendar.py) | 调用 [load_client()](../src/repository/hithink/client.py) 加载 Financial-API。客户端 `calendar_trading_days()` 通过 `_get()` 请求开市日列表。请求跨午夜时中止。 |
| [year_start()](../src/service/calendar_service.py) | 去年对应日期加一天。执行日为 2 月 29 日时取去年 3 月 1 日。 |
| [parse_day()](../src/repository/hithink/calendar.py) | 将日期字符串与毫秒时间戳分别转为北京日期，两者不一致时拒绝。 |
| [normalize()](../src/service/calendar_service.py) | 拒绝越界、重复和周末开市。上游全年开市日数须为 210～263，含边界的相邻间隔不超过 16 天。以 [TradeCalendarDay](../src/domain/trade_calendar.py) 生成日期到开休市状态的字典。 |
| [write()、differences()](../src/service/calendar_service.py) | 核对全年范围，锁表后检查并发写入。按日期区分新增和变化，跳过状态相同的日期。核验完整字典后才清理。 |
| [lock()、insert()、update()、prune()](../src/repository/postgres/calendar.py) | 锁表，批量新增、更新。更新保留 ID 与创建时间，修改状态、来源和修改时间。仅删除早于起点的日期。 |
| [report_error()](../src/common/log.py) | 输出脱敏错误并由入口以 1 退出。事务中异常会回滚。提交后复核失败只能报告错误，不能撤销已提交事务。 |

## 核验边界

例如 2026-12-16 执行时，接口校验包含 2025-12-16，保留范围为 2025-12-17 至 2026-12-16。核验只确认库内日期与本次生成的开休市状态一致。若上游漏返单个开市日且数量、间隔检查仍通过，该日可能被误标为休市。当天记录已存在时不会自动检查历史缺口。
