---
name: a-share-trade-calendar
description: A 股交易日历查询与管理。用于查询 A 股过去及未来的交易日信息，判断日期是否为交易日，获取最近交易日、前/后 N 个交易日等。当查询日期接近数据库最大交易日期时，会自动从 Tushare 获取未来的交易日历并更新本地数据库。Use when: (1) 需要查询某日是否为交易日, (2) 需要获取最近N个交易日, (3) 需要获取两个日期之间的交易日列表, (4) 需要获取前一个或后一个交易日, (5) 任何与 A 股交易日历相关的查询。
---

# A 股交易日历查询

本 Skill 是一个完全独立的 A 股交易日历查询模块，数据存储在本地 SQLite 数据库中，支持自动从 Tushare 获取最新数据。

## 核心功能

1. **判断是否为交易日** - 查询指定日期是否为 A 股交易日
2. **获取最近交易日** - 获取距离指定日期最近的前 N 个交易日
3. **获取交易日范围** - 获取两个日期之间的所有交易日列表
4. **获取前/后交易日** - 获取指定日期的前一个或后一个交易日
5. **自动数据更新** - 当查询日期距离数据库最大交易日期不足 30 天时，自动从 Tushare 获取未来数据

## 目录结构

```
.agents/skills/a-share-trade-calendar/
├── SKILL.md                           # 本文件
├── data/                              # 数据库目录（自动创建）
│   └── trade_calendar.db              # SQLite 数据库
└── scripts/
    ├── tushare_client.py              # Tushare 客户端
    ├── trade_calendar_manager.py      # 交易日历管理器
    └── trade_calendar_query.py        # 命令行查询工具
```

## 数据表结构

表 `trade_cal`:
- `exchange`: 交易所代码 (SSE=上交所, SZSE=深交所)
- `cal_date`: 日历日期 (YYYYMMDD)
- `is_open`: 是否开市 (1=交易日, 0=非交易日)
- `pretrade_date`: 上一个交易日

## 使用方法

### 方式一：命令行工具

```bash
cd .agents/skills/a-share-trade-calendar/scripts

# 查询某日是否为交易日
python trade_calendar_query.py is-trading-day 20250214

# 获取最近 N 个交易日
python trade_calendar_query.py last-n 5

# 获取日期范围内的交易日
python trade_calendar_query.py range 20250101 20250214

# 获取前一个交易日
python trade_calendar_query.py prev 20250214

# 获取后一个交易日
python trade_calendar_query.py next 20250214

# 获取交易日对 (today, yesterday)
python trade_calendar_query.py pair 20250214

# 查看数据库信息
python trade_calendar_query.py info
```

### 方式二：Python 代码导入

```python
import sys
from pathlib import Path

# 添加 skill 脚本路径
skill_scripts = Path(__file__).parent / '.agents' / 'skills' / 'a-share-trade-calendar' / 'scripts'
sys.path.insert(0, str(skill_scripts))

from tushare_client import TushareClient
from trade_calendar_manager import TradeCalendarManager

# 初始化（自动加载 .env 中的 TUSHARE_TOKEN）
client = TushareClient()
cal = TradeCalendarManager(tushare_pro=client.pro)

# 1. 判断是否为交易日
is_trading = cal.is_trading_day('20250214')  # True/False

# 2. 获取最近 N 个交易日 (从新到旧)
last_5_days = cal.get_last_n_trading_days(5, reference_date='20250214')

# 3. 获取日期范围内的交易日
trading_days = cal.get_trading_days_between('20250101', '20250214')

# 4. 获取前一个交易日
prev_day = cal.get_previous_trading_day('20250214')

# 5. 获取后一个交易日
next_day = cal.get_next_trading_day('20250214')

# 6. 获取最近的交易日对 (today, yesterday)
today, yesterday = cal.get_recent_trading_days_pair('20250214')

# 7. 查看数据库信息
info = cal.get_database_info()
```

## 自动更新机制

当执行查询时，系统会自动检查数据覆盖情况：

1. **数据不存在**：如果目标日期不在数据库中，自动从 Tushare 获取该日期前后 60/90 天的数据
2. **数据即将过期**：如果查询日期距离数据库最大交易日期不足 30 天，自动获取未来 180 天的数据

更新流程：
```
查询请求 → 检查数据覆盖 → 需要更新？ → 调用 Tushare API → 更新本地数据库 → 返回结果
```

## 环境要求

1. **环境变量**：项目根目录的 `.env` 文件中需配置 `TUSHARE_TOKEN`
   ```
   TUSHARE_TOKEN=your_token_here
   ```

2. **Python 依赖**：
   - `tushare>=1.4.0`
   - `pandas>=2.0.0`
   - `python-dotenv>=1.0.0`

## Tushare 接口参考

交易日历接口: `pro.trade_cal()`

**输入参数：**
| 名称 | 类型 | 必选 | 描述 |
|------|------|------|------|
| exchange | str | N | 交易所代码，SSE=上交所，SZSE=深交所 |
| start_date | str | N | 开始日期 (YYYYMMDD) |
| end_date | str | N | 结束日期 (YYYYMMDD) |
| is_open | int | N | 是否交易，0=休市，1=交易 |

**输出参数：**
| 名称 | 类型 | 描述 |
|------|------|------|
| exchange | str | 交易所 |
| cal_date | str | 日历日期 |
| is_open | int | 是否开市：0-休市，1-交易 |
| pretrade_date | str | 上一个交易日 |

官方文档: https://tushare.pro/document/2?doc_id=26

## API 参考

### TradeCalendarManager 类

#### `__init__(db_path=None, tushare_pro=None)`
初始化管理器
- `db_path`: 数据库路径，默认 skill/data/trade_calendar.db
- `tushare_pro`: Tushare Pro API 实例

#### `is_trading_day(date, exchange="SSE") -> bool`
判断指定日期是否为交易日

#### `get_previous_trading_day(date, exchange="SSE") -> str`
获取前一个交易日

#### `get_next_trading_day(date, exchange="SSE") -> str`
获取后一个交易日

#### `get_recent_trading_days_pair(reference_date=None, exchange="SSE") -> Tuple[str, str]`
获取最近的交易日对 (today, yesterday)

#### `get_trading_days_between(start_date, end_date, exchange="SSE") -> List[str]`
获取两个日期之间的所有交易日

#### `get_last_n_trading_days(n, reference_date=None, exchange="SSE") -> List[str]`
获取参考日期前 N 个交易日

#### `get_database_info() -> dict`
获取数据库信息统计

#### `update_database(start_date=None, end_date=None, exchange="SSE", force_update=False) -> int`
手动更新数据库
