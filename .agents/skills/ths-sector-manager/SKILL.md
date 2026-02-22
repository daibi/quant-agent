---
name: ths-sector-manager
description: 同花顺板块指数及其成分股本地化管理。支持更新、查询同花顺概念板块（885/886）、行业板块（881）、地区板块（882）及其成分股数据，用于竞价时段板块监控和龙头股筛选。Use when: (1) 需要获取同花顺板块列表, (2) 需要查询板块成分股, (3) 需要本地化更新板块数据, (4) 竞价时段板块分析。
---

# 同花顺板块指数管理器

本 Skill 用于管理同花顺板块指数及其成分股数据，支持本地存储和定期更新。

## 板块类型说明

本 Skill 专注于**选股用板块**，即用于判断题材方向、板块强弱的指数：

| 类型 | 代码前缀 | 数量 | 说明 |
|------|---------|------|------|
| **概念板块** | 885xxx, 886xxx | ~403个 | 市场热点概念，如ChatGPT、机器人等 |
| **行业板块** | 881xxx | 90个 | 申万行业标准分类 |
| **地区板块** | 882xxx | 33个 | 按地域划分，如上海、深圳等 |

> **注意**：type='S' 特色指数（如昨日涨停表现、打板情绪等）**不包含**在内，这类指数用于情绪监控而非选股。

## 目录结构

```
.agents/skills/ths-sector-manager/
├── SKILL.md                              # 本文件
├── scripts/
│   ├── ths_sector_manager.py            # 核心管理模块
│   ├── update_ths_sectors.py            # 数据更新脚本
│   └── show_sectors.py                  # 数据查看脚本
└── data/                                 # 数据目录
    └── ths_sectors.db                   # SQLite数据库
```

## 数据库结构

### 表1: ths_sector_indices
存储特色指数基本信息

| 字段 | 类型 | 说明 |
|------|------|------|
| ts_code | TEXT PRIMARY KEY | 指数代码 |
| name | TEXT | 指数名称 |
| count | INTEGER | 成分个数（官方数据）|
| exchange | TEXT | 交易所 A/HK/US |
| list_date | TEXT | 上市日期 |
| type | TEXT | 类型 S=特色指数 |
| update_time | TEXT | 更新时间 |

### 表2: ths_sector_members
存储指数成分股

| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PRIMARY KEY AUTOINCREMENT | 自增ID |
| sector_code | TEXT | 所属指数代码 |
| con_code | TEXT | 成分股代码 |
| con_name | TEXT | 成分股名称 |
| update_time | TEXT | 更新时间 |

## 使用方法

### 命令行更新数据

```bash
cd .agents/skills/ths-sector-manager/scripts

# 更新所有板块及其成分股
python update_ths_sectors.py

# 仅更新板块列表（不更新成分股）
python update_ths_sectors.py --indices-only

# 仅更新所有板块的成分股（基于现有板块列表）
python update_ths_sectors.py --members-only

# 查看已存储的板块列表
python update_ths_sectors.py --list

# 查看指定板块的成分股
python update_ths_sectors.py --members 881140.TI
```

### 查看本地数据

```bash
# 显示数据库统计信息
python show_sectors.py

# 列出所有板块
python show_sectors.py --list

# 只列出行业板块
python show_sectors.py --list --type I

# 搜索板块名称（模糊匹配）
python show_sectors.py --search 机器人

# 查看指定板块的成分股
python show_sectors.py --members 881140

# 查看成分股（非交互模式，一次性显示全部）
python show_sectors.py --members 881140 --no-wait

# 显示成分股最多的20个板块
python show_sectors.py --top 20
```

### Python代码导入

```python
import sys
from pathlib import Path

# 添加skill路径
skill_scripts = Path(__file__).parent / '.agents' / 'skills' / 'ths-sector-manager' / 'scripts'
sys.path.insert(0, str(skill_scripts))

from ths_sector_manager import ThsSectorManager

# 初始化管理器
manager = ThsSectorManager()

# 1. 更新所有数据
manager.update_all()

# 2. 获取特色指数列表
sectors = manager.get_sectors()
print(f"共有 {len(sectors)} 个特色指数")

# 3. 获取指定指数的成分股
members = manager.get_members('883401.TI')
print(f"昨日涨停表现指数有 {len(members)} 只成分股")

# 4. 获取成分股代码列表（用于rt_k查询）
codes = manager.get_member_codes('883401.TI')
print(f"成分股代码: {codes[:5]}...")
```

## 核心API

### ThsSectorManager 类

#### `__init__(db_path=None)`
初始化管理器
- `db_path`: 数据库路径，默认使用 `.agents/skills/ths-sector-manager/data/ths_sectors.db`

#### `update_all()`
更新所有特色指数及其成分股数据

#### `get_sectors(sector_type='S') -> pd.DataFrame`
获取指数列表
- `sector_type`: 类型筛选，'S'表示特色指数

#### `get_members(sector_code: str) -> pd.DataFrame`
获取指定指数的成分股

#### `get_member_codes(sector_code: str) -> List[str]`
获取成分股代码列表（去重）

#### `get_sectors_with_members() -> pd.DataFrame`
获取指数列表，包含实际成分股数量

## 数据更新策略

| 数据类型 | 更新频率 | 说明 |
|---------|---------|------|
| 板块列表 | 每周一次 | 板块列表变化较少 |
| 成分股 | 每日收盘后 | 成分股每日可能变化 |

建议每日收盘后执行：
```bash
cd .agents/skills/ths-sector-manager/scripts
python update_ths_sectors.py
```

## 数据规模

| 指标 | 数量 |
|------|------|
| 板块总数 | 526 个 |
| ├─ 概念板块 (885/886) | 403 个 |
| ├─ 行业板块 (881) | 90 个 |
| └─ 地区板块 (882) | 33 个 |
| 成分股记录 | ~80,000 条 |
| 去重后股票 | ~5,500 只 |

## 与特色指数的区别

| 功能 | 本 Skill (ths-sector-manager) | a-share-snapshot-poller |
|------|------------------------------|------------------------|
| **用途** | 选股、板块监控 | 情绪监控 |
| **数据** | 板块指数 (881/882/885/886) | 特色指数 (8834xx/864xxx) |
| **典型指数** | 化学制药(881140)、ChatGPT概念 | 昨日涨停表现(883401) |
| **使用场景** | 判断题材方向、板块强弱 | 判断市场情绪、打板成功率 |

## 依赖

- `tushare>=1.4.0`
- `pandas>=2.0.0`
- 项目根目录 `.env` 文件中需配置 `TUSHARE_TOKEN`

## 注意事项

1. **数据版权**: 同花顺数据版权归属同花顺，商业用途需联系同花顺授权
2. **API积分**: 需要6000积分才能调用 ths_index 和 ths_member 接口
3. **频率限制**: ths_member 接口每分钟限制200次
4. **成分股延迟**: 成分股数据可能有1天延迟
