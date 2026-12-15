# Python 工程与部署方案

2026-12-16 · v0.1 · 评审稿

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

### 3.1 模块架构

```mermaid
flowchart TD
    A[手工命令或系统定时任务] --> B[Python 命令行入口]
    C[前端] --> D[FastAPI]
    B --> E[应用服务]
    D -->|查询| E
    D -.提交任务.-> F[(PostgreSQL 任务表)]
    F -.领取任务.-> G[独立执行进程]
    G --> E
    E --> H[数据同步与发布]
    E --> I[股票和标签查询]
    E --> J[策略运行器]
    H --> K[(PostgreSQL 主库)]
    I --> K
    H --> L[版本化 Parquet]
    L --> M[DuckDB]
    M --> J
    J --> N[策略函数]
    J -->|保存结果| K
```

### 3.2 目录和职责

采用一个仓库、一个可安装的 Python 包和一份依赖锁文件。可执行脚本及测试统一放在 `scripts/`，可复用的库代码放在 `src/`。

```text
swing_trade/
├── pyproject.toml                   项目依赖、构建和测试配置
├── uv.lock                          锁定依赖版本
├── .python-version                  固定联调通过的 Python 版本
├── .env.example                     只列配置键和非敏感示例
├── src/
│   ├── api/
│   │   ├── main.py                  创建 FastAPI 应用，管理连接池
│   │   ├── routers/                 stocks、tags、news、screenings、jobs
│   │   └── schemas/                 请求、响应和错误结构
│   ├── services/                    sync、publish、market、screening
│   ├── domain/                      股票、行情、标签、策略输入输出
│   ├── strategies/                  策略注册表、S001 等独立策略
│   ├── adapters/                    外部数据源适配器
│   ├── storage/                     PostgreSQL 仓储、Parquet 发布、DuckDB 查询
│   └── core/                        配置、日志和时间处理
├── scripts/
│   ├── cli.py                       sync、publish、screen、daily 子命令
│   ├── worker.py                    后续异步任务执行入口
│   ├── stock_schema.sql             初始业务表
│   ├── migrations/                  后续增量迁移
│   └── tests/                       单元、接口和存储集成测试
├── data/                            raw、releases、results 分目录存储
├── Dockerfile                       API 与批处理共用镜像
└── compose.yaml                     PostgreSQL、API、批处理服务
```

路由只做参数校验、鉴权、调用和响应转换。脚本只解析命令行参数、调用服务并返回退出码。业务服务管理事务、数据版本及运行流程。策略只接收已准备好的历史数据和参数，返回命中股票、原因及指标，不直接访问网络或数据库。

### 3.3 技术选型

| 层次 | 首选方案 | 理由及约束 |
|---|---|---|
| 工程 | Python、uv、pytest | 本机已有 Python 3.14 和 uv。先验证数据库驱动、分析库和部署平台的兼容性，再锁定版本 |
| HTTP | FastAPI、Pydantic、Uvicorn | 通过 [APIRouter](https://fastapi.tiangolo.com/tutorial/bigger-applications/) 拆分业务路由，统一挂载到 `/api/v1` |
| 持久化 | PostgreSQL、SQLAlchemy 2、psycopg 3 | 首版使用同步数据库访问和普通 def 路由，每个请求或任务独立持有会话 |
| 分析 | DuckDB、Parquet | 每次运行绑定已发布版本，独立读取同一批文件 |
| 调度 | Windows 任务计划程序，服务器使用系统定时器 | 定时任务仅配置一处。全市场扫描由独立进程执行，避免占用 API 请求进程，参见 [FastAPI 后台任务说明](https://fastapi.tiangolo.com/tutorial/background-tasks/) |

## 4. 领域模型

股票、标签、新闻和日线直接复用[数据模块领域模型](数据模块技术方案.md#4-领域模型)。以下为后续任务管理需要的新增对象，现有 10 张业务表尚未覆盖。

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
2. `sync` 拉取增量，补齐缺口，校验后写入 PostgreSQL。扩展条件的缺失仅影响依赖它们的策略。
3. `publish` 导出到临时目录，校验文件、行数和摘要，通过后发布版本清单。
4. `screen` 接收本次发布的明确版本号。DuckDB 装载策略所需的预热区间，按可知时间过滤后调用策略函数。
5. 保存结果及运行摘要。发布失败时停止后续步骤并保留旧版本，不把旧数据标成今日结果。选股失败可直接用同一版本重跑。

### 5.2 共享的 Python 接口

| 应用服务 | 调用入口 | 返回内容 |
|---|---|---|
| `sync_market(scope, start, end)` | CLI、后续执行进程 | 覆盖范围、缺口、失败原因 |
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

本地调试访问 `http://127.0.0.1:8000/docs`。计划任务设置项目根目录为起始目录，直接调用虚拟环境中的 Python 和 `scripts/cli.py daily --postgres`。省略日期时按北京时间当天处理，当前无行情时返回非零退出码，后续接入日历再跳过休市日。确保计划任务账户有对应数据目录和数据源授权。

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

## 10. 待确认事项

| 问题 | 首版建议 | 切换条件 |
|---|---|---|
| 部署位置 | 先在当前 Windows 电脑运行 | 需要关机后仍能同步或多人访问时迁移服务器 |
| 网页触发任务 | 先提供查询与结果浏览 | 需要交互式选股时增加任务执行进程 |
| 运行结果保留 | 保留研究引用的版本和对应结果 | 按实际数据量制定归档周期 |
