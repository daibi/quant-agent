---
name: a-share-snapshot-poller
description: A股股票快照轮询（通配符并行查询优化版）。使用各市场通配符并行查询实时快照数据，相比分批查询性能提升2倍以上。支持上交所、深交所、北交所全市场覆盖，单次查询仅需0.4秒。Use when: (1) 需要快速轮询A股全市场快照数据, (2) 需要并行查询多市场盘口数据, (3) 需要获取股票实时行情和委托队列, (4) 需要低延迟监控全市场动态。
---

# A股股票快照轮询（通配符并行查询版）

本Skill使用**通配符并行查询**技术，大幅提升了A股全市场快照数据的轮询效率：

| 查询方式 | 耗时 | HTTP请求 | 性能对比 |
|---------|------|---------|---------|
| **通配符并行** | **~0.41s** | **3次** | **基准** |
| 分批查询 | ~0.93s | 19次 | 慢2.3x |

**核心优化**：使用市场通配符 `6*.SH,688*.SH`（上交所）、`0*.SZ,3*.SZ`（深交所）、`8*.BJ,9*.BJ`（北交所）并行查询，3个HTTP请求覆盖全市场约5,500只股票。

## 核心功能

1. **通配符并行查询** - 3个并行请求覆盖全市场，耗时仅0.4秒
2. **市场筛选** - 支持按交易所（SSE/SZSE/BJ）筛选查询
3. **实时数据** - 获取股票代码、名称、昨收价、当前价、买卖盘口
4. **回调机制** - 支持自定义回调函数处理实时数据
5. **持续轮询** - 后台线程持续轮询，支持优雅停止
6. **统计信息** - 自动统计轮询次数、股票数、平均耗时

## 目录结构

```
.agents/skills/a-share-snapshot-poller/
├── SKILL.md                              # 本文件
├── scripts/
│   ├── tushare_client.py                 # Tushare客户端
│   ├── stock_list_manager.py            # 股票列表管理器（daily_data.db版）
│   ├── stock_snapshot_poller.py         # 股票快照轮询管理器（通配符并行版）
│   └── stock_snapshot_query.py          # 命令行查询工具
└── data/                                 # 数据目录（可选，主要使用项目根目录data）
```

## 通配符查询原理

### 市场通配符配置

| 市场 | 通配符模式 | 股票数量 | 单请求耗时 |
|------|-----------|---------|-----------|
| 上交所 | `6*.SH,688*.SH` | ~2,900 | ~0.42s |
| 深交所 | `0*.SZ,3*.SZ` | ~2,900 | ~0.35s |
| 北交所 | `8*.BJ,9*.BJ` | ~300 | ~0.25s |

### 并行查询流程

```
┌─────────────────────────────────────────────────────────┐
│                  通配符并行查询架构                        │
├─────────────────────────────────────────────────────────┤
│                                                         │
│   ┌─────────────┐    ┌─────────────┐    ┌─────────────┐ │
│   │ 上交所查询   │    │ 深交所查询   │    │ 北交所查询   │ │
│   │ 6*.SH      │    │ 0*.SZ      │    │ 8*.BJ      │ │
│   │ 688*.SH    │    │ 3*.SZ      │    │ 9*.BJ      │ │
│   └──────┬──────┘    └──────┬──────┘    └──────┬──────┘ │
│          │                  │                  │        │
│          └──────────────────┼──────────────────┘        │
│                             │                           │
│                    ┌────────┴────────┐                  │
│                    │  数据合并去重    │                  │
│                    │  pd.concat()   │                  │
│                    └────────┬────────┘                  │
│                             │                           │
│                    ┌────────▼────────┐                  │
│                    │  返回结果 DataFrame│                │
│                    │  ~5,500只股票    │                  │
│                    └─────────────────┘                  │
│                                                         │
│  总耗时: ~0.41s (3请求并行)                              │
└─────────────────────────────────────────────────────────┘
```

## 数据字段

股票快照包含以下字段（基于 Tushare `rt_k` 接口）：

### 基础字段（始终返回）

| 字段名 | 类型 | 描述 | 用途说明 |
|--------|------|------|----------|
| `ts_code` | str | 股票代码（带交易所后缀）| 股票唯一标识 |
| `name` | str | 股票名称 | 识别题材属性 |
| `pre_close` | float | 昨收价 | 计算涨幅基准 |
| `high` | float | 最高价 | 日内高点 |
| `open` | float | 开盘价 | 竞价结果/开盘参考 |
| `low` | float | 最低价 | 日内低点 |
| `close` | float | 收盘价/最新价 | 当前价格 |
| `vol` | int | 成交量（股）| **竞价成交量** |
| `amount` | float | 成交金额（元）| **竞价金额 - 关键指标** |
| `num` | int | 开盘以来成交笔数 | 交易活跃度 |

### 盘口字段（必须显式指定 fields 参数）

| 字段名 | 类型 | 描述 | 说明 |
|--------|------|------|------|
| `ask_price1` | float | 委托卖盘价格（元）| 卖一档价格 |
| `ask_volume1` | int | 委托卖盘数量（股）| 卖一档量 |
| `bid_price1` | float | 委托买盘价格（元）| 买一档价格 |
| `bid_volume1` | int | 委托买盘数量（股）| **买一档量/封单量** |
| `trade_time` | str | 交易时间 | API 数据时间戳 |

### 本地字段

| 字段名 | 类型 | 描述 |
|--------|------|------|
| `query_time` | str | 本地查询时间（YYYY-MM-DD HH:MM:SS）|

> **重要说明**：`rt_k` 接口默认不返回盘口字段（`ask_price1`/`bid_price1` 等），必须显式指定 `fields` 参数才能获取。本 Skill 已自动处理，无需额外配置。

## 使用方法

### 方式一：命令行工具

```bash
cd .agents/skills/a-share-snapshot-poller/scripts

# 单次轮询全市场（推荐）
python stock_snapshot_query.py poll-once

# 单次轮询深交所
python stock_snapshot_query.py poll-once --exchange SZSE --output szse.csv

# 持续轮询，每30秒一次，最多100次
python stock_snapshot_query.py poll-continuous --interval 30 --max-polls 100

# 查看股票列表
python stock_snapshot_query.py list-stocks --show --limit 20

# 性能对比测试
python stock_snapshot_query.py compare-methods
```

#### 命令行参数说明

**单次轮询 (poll-once):**
- `--exchange` - 交易所筛选（SSE/SZSE/BJ），默认全市场
- `--output` - 输出CSV文件路径（默认: snapshot_result.csv）

**持续轮询 (poll-continuous):**
- `--interval` - 轮询间隔（秒，默认: 30）
- `--exchange` - 交易所筛选
- `--max-polls` - 最大轮询次数，None表示无限轮询

**列出股票 (list-stocks):**
- `--show` - 显示具体股票代码
- `--exchange` - 按交易所筛选
- `--market` - 按市场类型筛选（主板/创业板/科创板/北交所）
- `--limit` - 显示数量限制

### 方式二：Python代码导入

```python
import sys
from pathlib import Path

# 添加skill脚本路径
skill_scripts = Path(__file__).parent / '.agents' / 'skills' / 'a-share-snapshot-poller' / 'scripts'
sys.path.insert(0, str(skill_scripts))

from tushare_client import TushareClient
from stock_snapshot_poller import StockSnapshotPoller

# 初始化（自动加载.env中的TUSHARE_TOKEN）
client = TushareClient()
poller = StockSnapshotPoller(
    tushare_pro=client.pro,
    max_workers=3  # 3个市场并行
)

# 1. 单次查询全市场（最快，推荐）
df = poller.get_snapshot_all_markets()
print(f"获取 {len(df)} 只股票快照")

# 2. 单次查询指定交易所
df_szse = poller.get_snapshot_all_markets(exchange='SZSE')  # 仅深交所
df_sse = poller.get_snapshot_all_markets(exchange='SSE')    # 仅上交所

# 3. 带回调的单次轮询
def my_callback(df):
    print(f"收到 {len(df)} 只股票快照")
    # 处理数据...

stats = poller.poll_all_stocks(callback=my_callback)

# 4. 持续轮询
print("启动持续轮询...")
poller.start_polling(
    callback=my_callback,
    interval=30.0,  # 每30秒轮询一次
    max_polls=100   # 最多轮询100次
)

# 等待轮询完成
try:
    while poller.is_running():
        time.sleep(1)
except KeyboardInterrupt:
    print("停止轮询...")

poller.stop_polling()

# 5. 获取统计信息
stats = poller.get_stats()
print(f"总轮询次数: {stats['total_polls']}")
print(f"总处理股票数: {stats['total_stocks']}")
print(f"平均轮询耗时: {stats['avg_poll_time']:.2f}s")
```

### 使用股票列表管理器（基于 daily_data.db）

```python
from stock_list_manager import StockListManager

# 初始化（自动使用项目根目录的 daily_data.db）
manager = StockListManager()

# 获取所有股票代码
all_codes = manager.get_stock_codes()
print(f"总股票数: {len(all_codes)}")

# 按交易所筛选
sse_codes = manager.get_stock_codes(exchange='SSE')    # 上交所
szse_codes = manager.get_stock_codes(exchange='SZSE')  # 深交所

# 按市场类型筛选
gem_codes = manager.get_stock_codes(market='创业板')    # 创业板
star_codes = manager.get_stock_codes(market='科创板')   # 科创板

# 获取活跃股票（历史记录数>=10）
active_codes = manager.get_active_stocks(min_records=10)

# 检查股票是否存在
exists = manager.is_stock_exists('000001.SZ')
```

## 性能优化建议

### 1. 选择合适的查询方式

| 场景 | 推荐方式 | 理由 |
|------|---------|------|
| 全市场监控 | `get_snapshot_all_markets()` | 最快，0.41s |
| 单交易所监控 | `get_snapshot_all_markets(exchange='SZSE')` | 只需1个请求 |
| 自定义股票池 | 通配符查询后过滤 | 避免多次请求 |
| 高频轮询（<5s） | 减少批次或筛选市场 | 避免API限流 |

### 2. 轮询频率配置

| 频率需求 | 建议配置 | 适用场景 |
|---------|---------|---------|
| 实时监控 | interval=5-10s, max_workers=3 | 竞价时段、开盘时段 |
| 常规监控 | interval=30s, max_workers=3 | 盘中监控 |
| 低频采样 | interval=60s, max_workers=3 | 盘后分析、数据存档 |

### 3. 降低延迟的技巧

```python
# 1. 只查询需要的交易所（减少请求数）
df = poller.get_snapshot_all_markets(exchange='SZSE')  # 只查深交所，1个请求

# 2. 使用回调函数及时处理数据，避免阻塞
def process_callback(df):
    # 立即处理，不等待全部数据
    hot_stocks = df[df['close'] > df['pre_close'] * 1.05]  # 涨超5%的
    save_to_db(hot_stocks)

# 3. 复用 Poller 实例，避免重复初始化
poller = StockSnapshotPoller(pro)
for _ in range(100):
    df = poller.get_snapshot_all_markets()
    process(df)
```

## 环境要求

1. **环境变量**：项目根目录的`.env`文件中需配置`TUSHARE_TOKEN`
   ```
   TUSHARE_TOKEN=your_token_here
   ```

2. **数据源**：使用项目根目录的 `data/daily_data.db` 作为股票列表数据源
   - 股票列表从 `daily_data_meta` 表获取
   - 无需维护独立的 stock_list.db

3. **Python依赖**：
   - `tushare>=1.4.0`
   - `pandas>=2.0.0`
   - `python-dotenv>=1.0.0`

## Tushare接口参考

实时快照接口：`pro.rt_k()`

**接口文档**: https://tushare.pro/document/2?doc_id=372

**通配符查询示例：**
```python
# 上交所所有股票（默认只返回基础字段）
df = pro.rt_k(ts_code='6*.SH,688*.SH')

# 获取完整字段（含盘口数据）- 必须显式指定 fields
fields = 'ts_code,name,pre_close,high,open,low,close,vol,amount,num,ask_price1,ask_volume1,bid_price1,bid_volume1,trade_time'
df = pro.rt_k(ts_code='6*.SH,688*.SH', fields=fields)

# 深交所所有股票  
df = pro.rt_k(ts_code='0*.SZ,3*.SZ', fields=fields)
```

**输出参数（主要）：**
| 名称 | 类型 | 描述 |
|------|------|------|
| ts_code | str | 股票代码 |
| name | str | 股票名称 |
| pre_close | float | 昨收价 |
| high | float | 最高价 |
| open | float | 开盘价 |
| low | float | 最低价 |
| close | float | 收盘价/最新价 |
| vol | int | 成交量（股）|
| amount | float | 成交金额（元）|
| num | int | 成交笔数 |
| ask_price1 | float | 委托卖盘价格（元）|
| ask_volume1 | int | 委托卖盘数量（股）|
| bid_price1 | float | 委托买盘价格（元）|
| bid_volume1 | int | 委托买盘数量（股）|
| trade_time | str | 交易时间 |

**权限说明**：
- 本接口需要单独申请权限
- 单次最大可提取6000条数据
- 通配符查询等效于多次精确查询
- **重要**：盘口字段（ask_price1/bid_price1 等）必须显式指定 `fields` 参数才能获取

## API参考

### StockSnapshotPoller类

#### `__init__(tushare_pro=None, max_workers=3)`
初始化轮询管理器
- `tushare_pro`: Tushare Pro API实例
- `max_workers`: 最大并行工作线程数（默认3，对应3个市场）

#### `get_snapshot_all_markets(exchange=None, callback=None) -> pd.DataFrame`
获取快照数据（通配符并行查询）
- `exchange`: 交易所筛选（SSE/SZSE/BJ），None表示所有市场
- `callback`: 可选的回调函数，每个市场数据返回时调用
- 返回: DataFrame包含所有快照数据

#### `poll_all_stocks(callback, exchange=None) -> dict`
轮询所有股票的快照数据（单次轮询，兼容旧接口）
- `callback`: 回调函数，接收DataFrame参数
- `exchange`: 交易所筛选
- 返回: 统计信息字典

#### `start_polling(callback, interval=30.0, exchange=None, max_polls=None)`
启动持续轮询（后台线程）
- `interval`: 轮询间隔（秒）
- `max_polls`: 最大轮询次数，None表示无限轮询

#### `stop_polling()`
停止轮询

#### `is_running() -> bool`
检查轮询是否在运行

#### `get_stats() -> dict`
获取轮询统计信息
- `total_polls`: 总轮询次数
- `total_stocks`: 总处理股票数
- `total_requests`: 总HTTP请求数
- `avg_poll_time`: 平均轮询耗时

#### `get_market_summary(df) -> dict`
获取市场汇总统计
- 返回各市场（SSE/SZSE/BJ）的股票数量

### StockListManager类

提供基于 daily_data.db 的股票列表管理功能。

#### `__init__(db_path=None)`
初始化管理器
- `db_path`: 数据库路径，默认使用项目根目录的 data/daily_data.db

#### `get_stock_codes(exchange=None, market=None, min_records=1) -> List[str]`
获取股票代码列表
- `exchange`: 交易所筛选（SSE/SZSE/BJ）
- `market`: 市场类别（主板/创业板/科创板/北交所）
- `min_records`: 最小历史记录数

#### `get_active_stocks(min_records=10) -> List[str]`
获取活跃股票列表

## 注意事项

1. **Tushare权限**：确保已申请`rt_k`接口权限
2. **数据时效**：接口提供当日开盘以来的实时行情数据
3. **请求频率**：通配符查询虽然快，但仍需注意Tushare的API调用频率限制
4. **网络稳定性**：并行查询对网络稳定性要求较高，失败时会自动重试
5. **数据差异**：通配符查询可能包含新上市股票，而 daily_data.db 需要等数据更新后才包含

## 变更日志

### v2.0 (通配符并行查询版)
- **优化**: 使用通配符并行查询替代分批查询，性能提升2.3倍（0.93s -> 0.41s）
- **优化**: HTTP请求数从19次减少到3次
- **重构**: 股票列表管理器改为使用 daily_data.db，避免数据冗余
- **新增**: 支持按交易所筛选（SSE/SZSE/BJ）
- **新增**: 自动统计平均轮询耗时

### v1.0 (原始版本)
- 基于股票列表分批查询
- 独立维护 stock_list.db
