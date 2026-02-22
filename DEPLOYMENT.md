# 服务器部署指南

本文档说明如何在新服务器上部署和初始化 `quant-agent` 项目。

## 快速开始

```bash
# 1. 克隆代码
git clone <repository-url> quant-agent
cd quant-agent

# 2. 配置环境变量
cp .env.example .env
# 编辑 .env 文件，填入你的 Tushare Token

# 3. 安装依赖
pip install -r requirements.txt

# 4. 运行初始化脚本
python init_server.py

# 5. 测试运行
python run_three_line_chart.py --days 20
```

## 详细步骤

### 1. 环境要求

- Python 3.10+
- SQLite3 (通常已内置于Python)
- Tushare Pro API Token

### 2. 配置文件

复制 `.env.example` 为 `.env`，并填入你的 Tushare Token：

```bash
cp .env.example .env
```

编辑 `.env` 文件：
```
TUSHARE_TOKEN=你的TushareToken
```

> 💡 获取 Token：访问 [Tushare官网](https://tushare.pro) 注册并获取 API Token

### 3. Python依赖

安装项目依赖：

```bash
pip install -r requirements.txt
```

主要依赖包：
- pandas - 数据处理
- numpy - 数值计算
- tushare - 股票数据API
- matplotlib/seaborn - 图表绘制
- openpyxl - Excel导出

### 4. 数据初始化

运行初始化脚本：

```bash
# 标准初始化 (推荐，获取30天历史数据)
python init_server.py

# 快速初始化 (仅基础数据，不获取历史日线)
python init_server.py --quick

# 完整初始化 (获取90天历史数据)
python init_server.py --full

# 自定义天数
python init_server.py --days 180
```

初始化内容包括：

| 项目 | 说明 | 时间 |
|------|------|------|
| 数据库表结构 | 创建所有必需的SQLite表 | 秒级 |
| 交易日历 | 最近1年 + 未来3个月 | 秒级 |
| 同花顺板块 | 概念/行业/地区板块列表 | ~10秒 |
| 历史日线数据 | 所有A股日线数据 | ~5-15分钟 |
| 三线数据缓存 | 预计算情绪指标 | ~3-5分钟 |

## 初始化项目清单

### 必需项目

- [x] **`.env` 文件** - 包含 Tushare API Token
- [x] **`data/daily_data.db`** - SQLite数据库文件 (自动创建)
- [x] **`trade_cal` 表** - 交易日历数据
- [x] **`daily_data` 表** - 股票日线数据

### 缓存表 (首次运行时自动创建)

- [x] **`limit_list_cache` 表** - 涨跌停列表缓存
- [x] **`three_line_cache` 表** - 三线数据缓存
- [x] **`ths_sector_indices` 表** - 同花顺板块列表
- [x] **`ths_sector_members` 表** - 板块成分股

### 数据目录

```
data/
├── daily_data.db          # 主数据库 (SQLite)
└── cache/                 # 缓存目录
```

## 常见问题

### Q: 初始化脚本运行失败？

检查以下几点：

1. **Tushare Token 是否有效**
   ```python
   python -c "import tushare as ts; pro = ts.pro_api('你的Token'); print(pro.trade_cal(exchange='SSE', start_date='20260101', end_date='20260110'))"
   ```

2. **Python版本是否符合要求**
   ```bash
   python --version  # 需要 3.10+
   ```

3. **依赖包是否完整安装**
   ```bash
   pip install -r requirements.txt --upgrade
   ```

### Q: 如何更新数据？

**交易日历更新** (建议每月一次)：
```bash
python -c "from src.data.trade_calendar import TradeCalendarManager; TradeCalendarManager().update_database()"
```

**日线数据更新** (自动增量更新)：
```bash
python run_three_line_chart.py --days 30
```

**清空缓存重新计算**：
```bash
python scenarios/sentiment-three-line/scripts/run.py --clear-cache
```

### Q: 数据库文件可以迁移吗？

可以。`data/daily_data.db` 是独立的 SQLite 文件，可以直接：
- 复制到新服务器
- 备份到云存储
- 使用 SQLite 工具查看

### Q: 如何验证部署成功？

运行测试命令：
```bash
# 测试基础功能
python -c "from src.api.tushare_client import TushareClient; print('✓ API连接正常')"

# 测试数据库
python -c "import sqlite3; conn = sqlite3.connect('data/daily_data.db'); print('✓ 数据库连接正常')"

# 测试完整流程
python run_three_line_chart.py --days 5 --no-update
```

## 目录结构

```
quant-agent/
├── .env                      # 环境变量 (需手动配置)
├── .env.example              # 环境变量模板
├── init_server.py            # 初始化脚本 ⭐
├── requirements.txt          # Python依赖
├── DEPLOYMENT.md             # 本文档
│
├── data/                     # 数据目录
│   └── daily_data.db         # SQLite数据库
│
├── src/                      # 源代码
│   ├── api/                  # API接口
│   └── data/                 # 数据管理
│
├── .agents/skills/           # 基础能力
│   ├── a-share-trade-calendar/   # 交易日历
│   ├── a-share-daily-data/       # 日线数据
│   ├── a-share-limit-up-down/    # 涨跌停
│   └── ...
│
└── scenarios/                # 业务场景
    └── sentiment-three-line/     # 情绪三线
```

## 支持与反馈

如有问题，请：
1. 检查本文档的常见问题部分
2. 查看脚本运行日志
3. 联系开发团队

---

**版本**: 1.0  
**更新日期**: 2026-02-21
