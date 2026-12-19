# Python 工程与部署方案

2026-12-16 · v0.2 · 工程目录与调用关系评审稿

[项目检索](../README.md) · [系统技术设计](股票分析系统技术设计.md) · [数据模块技术方案](数据模块技术方案.md)

## 1. 背景

盘后任务要同步行情并运行策略，后续页面要查询同一批股票、标签和选股结果。三种入口如果分别编写查询和计算逻辑，可能产生不同的涨跌幅口径、历史版本和股票范围。

当前仓库已有[建表脚本](../scripts/stock_schema.sql)和[行情快照示例](../scripts/snapshot.ps1)。首版工程见 [swing-trade 运行手册](./运行手册.md)。目录、领域对象和接口清单描述目标设计，已实现范围以运行手册为准。

## 2. 实现目的

| 目标 | 交付能力 | 验收 |
|---|---|---|
| G1 | 不启动 API 也能同步数据、发布版本和运行选股 | A1、A2 |
| G2 | FastAPI 与本地命令复用业务逻辑，长任务可追踪 | A3、A4 |
| G3 | 同一版本可在 Windows 本机和服务器运行 | A5 |

首期先跑通本地批处理，按需启动只读 API。需要网页触发任务时再增加任务表和独立执行进程。

## 3. 总体设计

### 3.1 调用关系图

`src/` 下保留五个目录。FastAPI 和命令行脚本共用 `service`，由 `repository` 访问数据。脚本可独立运行，无需启动 FastAPI。

实线表示调用方向，虚线表示对领域对象或公共能力的引用。数据沿调用路径返回。

```mermaid
flowchart TD
    A["api · FastAPI 应用"] --> S["service · 业务逻辑"]
    B["scripts · 命令行入口"] --> S
    S --> R["repository · 仓储层"]
    R --> P[("PostgreSQL")]
    R --> D["DuckDB 与本地文件"]
    R --> H["同花顺等外部数据源"]
    S -.-> M["domain · 领域对象"]
    R -.-> M
    A -.-> C["common · 配置、日志与时间工具"]
    S -.-> C
    R -.-> C
```

参考[阿里巴巴《Java 开发手册》应用分层章节](https://techforum-img.cn-hangzhou.oss-pub.aliyun-inc.com/1528269849853/Java_manual.pdf#page=34)划分请求处理、业务逻辑、数据访问与第三方接口封装职责。目录命名和合并方式采用本项目的 Python 约定。

### 3.2 目录和职责

#### 3.2.1 工程目录

以下为分层后的主要目录。示例省略 Python 包的 `__init__.py`。统一命令行入口为 [scripts/cli.py](../scripts/cli.py)，安装后的 `swing-trade` 命令直接调用 `scripts.cli:main`。

```text
swing_trade/
├── src/
│   ├── api/                         FastAPI 应用
│   │   ├── main.py                  创建应用、注册路由与异常处理
│   │   ├── routers/                 股票、行情、选股结果等 HTTP 路由
│   │   └── schemas/                 请求参数和响应结构
│   ├── service/                     业务逻辑
│   │   ├── stock_service.py         股票目录同步、上市板块分类与股票查询
│   │   ├── calendar_service.py      交易日历比对、更新与保留规则
│   │   ├── daily_bar_service.py     日线同步、前复权比较与缺口判断
│   │   ├── publish_service.py       数据版本校验与发布流程
│   │   ├── screening_service.py     组织策略执行和保存结果
│   │   └── strategies/              策略实现与注册
│   ├── domain/                      领域对象与业务约束
│   │   ├── stock.py                 Stock 股票、StockCode 完整股票代码
│   │   ├── trade_calendar.py        TradeCalendarDay 交易日历记录
│   │   └── daily_bar.py             DailyBar 日 K 线及量价校验
│   ├── repository/                  仓储与外部数据访问
│   │   ├── boards.py                股票上市板块分类表达式
│   │   ├── postgres/                连接、事务及股票、日历、日线的 SQL
│   │   ├── hithink/                 同花顺客户端、分页、字段转换与错误处理
│   │   └── local/                   DuckDB 查询、CSV、Parquet 和结果文件读写
│   └── common/                      公共基础能力
│       ├── config.py                环境变量、连接配置和数据目录
│       ├── errors.py                共享异常类型
│       ├── log.py                   日志格式与敏感信息脱敏
│       └── clock.py                 时区和日期转换
├── scripts/                         可执行脚本、建表与测试
│   ├── cli.py                       统一命令行入口
│   ├── sync_stocks.py               股票同步入口
│   ├── sync_calendar.py             交易日历同步入口
│   ├── sync_daily_bars.py           K 线同步入口
│   ├── stock_schema.sql             初始业务表
│   ├── migrations/                  增量迁移
│   └── tests/                       服务、仓储和接口测试
├── docs/                            技术方案与运行手册
├── strategies/                      策略说明文档
├── report/                          个股分析报告与复盘
├── data/                            本地数据与分析结果
├── .python-version                  Python 版本
├── Dockerfile                       API 和批处理共用镜像
├── compose.yaml                     本地及服务器容器编排
├── pyproject.toml                   包、命令入口与依赖配置
└── uv.lock                          依赖锁文件
```

#### 3.2.2 调用规则

| 目录 | 负责 | 职责边界 |
|---|---|---|
| `api` | HTTP 参数校验、调用服务、转换响应和错误码 | 不直接写 SQL、调用同花顺或判断是否重拉日线 |
| `service` | 业务校验、条件判断、执行顺序、事务范围和结果统计 | 通过仓储访问数据，不依赖 FastAPI 的请求对象或具体数据库驱动 |
| `domain` | 定义领域对象、值对象及其自身约束，如股票代码格式、日线价格上下界 | 不调用其他业务层，不访问数据库、网络或文件，不依赖 FastAPI 请求模型 |
| `repository` | 执行查询和写入、封装外部接口、转换字段和访问异常 | 提供取数与读写能力，不决定同步范围、重拉条件或保留期限 |
| `common` | 配置、日志、时区等无业务含义的公共能力 | 不依赖其他业务目录，不存放股票分类、交易日判断或策略规则 |

`scripts/` 负责解析参数、调用 `service`、展示结果并返回退出码。服务与仓储之间通过 `domain` 定义的对象传递业务数据，不向上层暴露数据库游标或供应商原始响应。HTTP 请求与响应模型留在 `api/schemas/`。

以日线同步为例，`repository/hithink/` 将同花顺响应转换为 `domain/daily_bar.py` 中的 `DailyBar`。对象校验开盘价和收盘价是否在最低价与最高价之间。`service/daily_bar_service.py` 比较历史价格并决定同步范围，`repository/postgres/` 负责将选定的日线写入数据库。领域字段见[数据模块领域模型](数据模块技术方案.md#4-领域模型)。

服务先通过仓储读取本地状态，按需请求外部数据，再按业务批次使用仓储提供的事务上下文。仓储写入方法共用该事务，避免单个方法提前提交。外部请求失败时不开始写入，事务中发生异常则回滚当前批次。仓储保留原始异常原因，入口统一记录脱敏后的错误。

#### 3.2.3 三个同步功能的分工

同步判断遵循[数据模块技术方案第 5 章](数据模块技术方案.md#5-逻辑实现)。下表描述目标职责，具体同步规则仍以该方案为准。

| 功能 | service 作出的判断 | repository 提供的操作 |
|---|---|---|
| 股票同步 | 两端数量一致时结束，否则按完整代码决定新增、更新或跳过，并确定上市板块 | 查询本地股票数量，按偏移检查远端目录末尾，分页读取目录，按代码查询和写入股票 |
| 交易日历同步 | 当天有记录时结束，否则生成近一年自然日，比较开休市状态，确定清理起点 | 查询当天记录，获取同花顺开市日，批量读写日历，按指定日期删除旧记录 |
| K 线同步 | 跳过已有目标日日线的股票，比较最近 3 日开高低收，一致时只新增目标日 K 线，变化时重拉该股近一年 | 批量查目标日及历史日线，读取交易状态，请求指定区间的前复权行情，按股票和日期原位更新日线并按条件清理 |

#### 3.2.4 现有文件迁移对照

| 现有位置 | 目标归属 |
|---|---|
| `src/api/main.py` | 应用初始化留在原文件，路由和参数结构拆入 `api` 子目录，业务判断与查询分别移入服务和仓储 |
| `src/services.py`、`src/strategies.py` | 发布与选股流程拆入对应服务，策略规则放在 `service/strategies/`，数据库执行和文件读写交给仓储 |
| `src/boards.py` | 股票服务控制补齐时机，`src/repository/boards.py` 为 PostgreSQL 和 DuckDB 提供相同的分类表达式 |
| `src/postgres.py`、`src/storage.py` | 按数据源拆入 `repository/postgres/` 和 `repository/local/`，路径配置移入 `common/config.py` |
| 三个 `scripts/sync_*.py` | 保留原命令入口，股票、日历、日线对象及其自身约束归入 `domain`，业务分支移入对应服务，供应商请求和 SQL 移入仓储 |
| 命令行入口 | 命令解析统一放在 `scripts/cli.py`，三个同花顺同步脚本保留独立入口 |

### 3.3 技术选型

| 层次 | 首选方案 | 理由及约束 |
|---|---|---|
| 工程 | Python、uv、pytest | 本机已有 Python 3.14 和 uv。先验证数据库驱动、分析库和部署平台的兼容性，再锁定版本 |
| HTTP | FastAPI、Pydantic、Uvicorn | 通过 [APIRouter](https://fastapi.tiangolo.com/tutorial/bigger-applications/) 拆分业务路由，统一挂载到 `/api/v1` |
| 持久化 | PostgreSQL、SQLAlchemy 2、psycopg 3 | 首版使用同步数据库访问和普通 def 路由，每个请求或任务独立持有会话 |
| 分析 | DuckDB、Parquet | 每次运行绑定已发布版本，独立读取同一批文件 |
| 调度 | Windows 任务计划程序，服务器使用系统定时器 | 定时任务仅配置一处。全市场扫描由独立进程执行，避免占用 API 请求进程，参见 [FastAPI 后台任务说明](https://fastapi.tiangolo.com/tutorial/background-tasks/) |

## 4. 领域模型

股票、标签、新闻和日线直接复用[数据模块领域模型](数据模块技术方案.md#4-领域模型)。以下为后续任务管理需要的新增对象，现有 11 张业务表尚未覆盖。

```mermaid
erDiagram
    DATASET_VERSION ||--o{ SCREENING_RUN : "提供固定输入"
    SCREENING_RUN ||--o{ SCREENING_RESULT : "产出候选"
    STOCK ||--o{ SCREENING_RESULT : "对应股票"
```

| 模型 | 关键属性 | 业务约束 |
|---|---|---|
| 数据版本 DatasetVersion | version_id、截止时间、清单路径、摘要、状态 | 只有完整发布的版本才能用于正式选股 |
| 选股运行 ScreeningRun | run_id、策略编码与版本、代码版本、参数、股票范围、as_of、version_id、状态 | 固化输入和参数，重试同一请求不重复发布结果 |
| 选股结果 ScreeningResult | run_id、stock_id、stock_code、命中原因、指标 | 同一运行每只股票一条结果，多个原因合并 |

## 5. 逻辑实现

### 5.1 盘后任务

1. `daily` 先按市场日历判断交易日，检查同日任务是否已在运行。日历未知时报告待核查。
2. 先准备股票目录和交易日历，再由 K 线服务筛选待同步股票，按第 3.2.3 节的规则增量写入或重拉全年。
3. `publish` 导出到临时目录，校验文件、行数和摘要，通过后发布版本清单。
4. `screen` 接收本次发布的明确版本号。DuckDB 装载策略所需的预热区间，按可知时间过滤后调用策略函数。
5. 保存结果及运行摘要。发布失败时停止后续步骤并保留旧版本，不把旧数据标成今日结果。选股失败可直接用同一版本重跑。

### 5.2 共享的 Python 接口

| 应用服务 | 调用入口 | 返回内容 |
|---|---|---|
| `sync_stocks()` | 股票同步脚本 | 数量对比、跳过原因和变更数量 |
| `sync_calendar()` | 交易日历同步脚本 | 同步区间、新增、更新和清理数量 |
| `sync_daily_bars(scope)` | K 线同步脚本 | 跳过、增量和全年重拉的股票数及缺口 |
| `publish_dataset(scope, as_of)` | CLI、后续执行进程 | 版本号与文件摘要 |
| `read_stock_detail(stock_id, as_of, version_id)` | API、研究脚本 | 股票资料、标签、热点与覆盖情况 |
| `run_screening(strategy, params, universe, as_of, version_id)` | CLI、后续执行进程 | 运行 ID、命中数、跳过原因 |
| `get_screening_results(run_id, page, size)` | API、CLI | 分页候选股及指标依据 |

### 5.3 异常与重试

API 提交长任务时先记录任务，返回 HTTP 202 和任务 ID。执行进程在短事务中领取任务，事务提交后计算。状态依次为 queued、running、succeeded 或 failed。用心跳识别进程中断，按幂等键核对已保存结果后再重试。任务失败时保留错误类型和运行 ID，日志不包含连接串和授权凭据。

## 6. 接口设计

| 阶段 | HTTP 接口 | 主要参数或用途 |
|---|---|---|
| 只读 | `GET /health/live`、`GET /health/ready` | 分开检查进程存活与数据库、必要表可用性 |
| 只读 | `GET /api/v1/stocks` | keyword、exchange_code、page、size |
| 只读 | `GET /api/v1/stocks/{stock_id}` | as_of、version_id |
| 只读 | `GET /api/v1/stocks/{stock_id}/bars` | start、end、as_of、version_id |
| 只读 | `GET /api/v1/tags/{tag_id}/performance` | 按交易日查询行业或题材表现 |
| 只读 | `GET /api/v1/hotspots` | 查询新闻热点及关联股票表现 |
| 结果查询 | `GET /api/v1/screenings/{run_id}/results` | 分页读取一次运行的结果 |
| 异步执行 | `POST /api/v1/screenings` | 已注册策略、版本、范围、参数和截止时间，返回 job_id |
| 异步执行 | `GET /api/v1/jobs/{job_id}` | 状态、进度、错误或成功后的 run_id |

查询结果返回实际数据日期、版本和覆盖说明。不存在的资源返回 404，参数错误返回 422，依赖不可用返回 503。有效查询无命中时返回空列表。执行接口仅允许注册过的策略和经过校验的参数。

## 7. 数据存储设计

主库保存业务记录、任务状态和结果摘要。原始响应放在 `data/raw/`，版本清单与只读文件放在 `data/releases/<version_id>/`，导出结果放在 `data/results/<run_id>/`。统一通过配置指定数据根目录，避免依赖进程当前目录。

现有 SQL 用于空库初始化。后续引入版本化迁移，发布时只执行一次，避免 API 和任务进程同时建表。已初始化的库先核对表结构并登记基线。代码回滚前检查数据库兼容性，保留可恢复的数据库备份和对应版本文件。

## 8. 非功能性设计与部署

### 8.1 Windows 本地运行

工程文件和依赖锁生成后，在项目根目录执行以下命令。首次搭建先配置可安装的 `src` 包，使用 `uv lock` 生成并提交锁文件。后续环境使用 [uv 锁定同步](https://docs.astral.sh/uv/concepts/projects/sync/)。

```powershell
Set-Location D:\swing_trade
uv sync --locked
uv run --locked pytest scripts/tests
uv run --locked swing-trade sync  # 首次导入代码表
uv run --locked uvicorn src.api.main:app --host 127.0.0.1 --port 8000 --reload
```

配置 PostgreSQL 连接、数据目录和来源授权后，在另一个终端执行盘后任务。以下示例需先准备完整日线文件，日期按文件内容调整。

```powershell
uv run --locked python scripts/cli.py daily --bars data/bars.csv --date 2026-12-15 --strategy ACTIVITY5
uv run --locked python scripts/cli.py screen --strategy ACTIVITY5 --date 2026-12-15
```

本地调试访问 `http://127.0.0.1:8000/docs`。计划任务设置项目根目录为起始目录，直接调用虚拟环境中的 Python 和 `scripts/cli.py daily --postgres`。省略日期时按北京时间当天处理，PostgreSQL 模式会跳过休市日，日历未知时返回非零退出码。确保计划任务账户有对应数据目录和数据源授权。

### 8.2 单台服务器部署

建议采用 Linux 和 Docker Compose，参考 [FastAPI 容器部署指南](https://fastapi.tiangolo.com/deployment/docker/)。API 和批处理使用同一份带版本标识的应用镜像，入口命令不同。

| 服务 | 启动方式 | 存储与访问 |
|---|---|---|
| db | 常驻 PostgreSQL，或连接已有数据库 | 持久化数据库卷，仅内网访问 |
| api | Uvicorn 常驻，先用单进程，不启用 reload | 只读挂载发布目录，首阶段使用数据库只读账号 |
| batch | 系统定时器执行一次性容器，结束即退出 | 读写主库和数据目录，持有数据源授权 |
| worker | 开通网页触发任务后再常驻 | 领取任务并调用相同的应用服务 |

部署顺序为备份、构建镜像、启动数据库并等待就绪、运行迁移、启动 API、检查就绪接口、手工验证一次批处理，最后启用定时任务。主机与容器共用持久化数据目录。若采集依赖仅在 Windows 可用的授权，先保留本机采集，验证服务器授权及文件传输后再切换。

建议先限制本机访问。对外开放前配置 HTTPS、身份认证和写操作权限。配置通过环境变量或部署平台注入，仓库只保存示例配置。首版不引入 Redis、Celery 或 Kubernetes。

## 9. 验收标准

| 编号 | 验收场景 | 预期结果 |
|---|---|---|
| A1 | 不启动 API，执行 daily | 同步、发布和选股可独立完成 |
| A2 | 模拟导出失败 | 上一版本仍可读，当天不生成错误选股结果 |
| A3 | CLI 与 API 使用同一运行 ID | 命中股票和指标一致 |
| A4 | 网页重复提交同一幂等请求 | 返回同一任务，结果不重复写入 |
| A5 | 同一代码版本、参数和数据版本跨环境重跑 | 股票集合和指定精度下的指标一致，重启后结果仍可查 |
| A6 | 检查源码目录和导入关系 | `src/` 仅设 `api`、`service`、`domain`、`repository`、`common` 五个目录，API 和脚本通过服务访问仓储，领域对象可独立测试 |
| A7 | 用模拟仓储验证三类同步判断 | 无网络和数据库连接也能验证提前结束、增量和全年重拉分支 |

## 10. 待确认事项

| 问题 | 首版建议 | 切换条件 |
|---|---|---|
| 部署位置 | 先在当前 Windows 电脑运行 | 需要关机后仍能同步或多人访问时迁移服务器 |
| 网页触发任务 | 先提供查询与结果浏览 | 需要交互式选股时增加任务执行进程 |
| 运行结果保留 | 保留研究引用的版本和对应结果 | 按实际数据量制定归档周期 |
