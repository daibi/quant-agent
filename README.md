# Quant Agent - 量化交易 Agent 系统

基于 Tushare 和通达信 TDX 的量化交易分析工具集，提供情绪周期监控、竞价监控、龙头股筛选等功能。

## 📁 项目结构

```
quant-agent/
├── run_three_line_chart.py       # 情绪周期三线图（根目录入口）
├── setup_windows_scheduler.py    # Windows 定时任务设置
├── requirements.txt              # Python 依赖
├── .env                          # 环境变量配置（需自行创建）
│
├── data/                         # 数据库存储
│   ├── daily_data.db            # 日线数据
│   ├── trade_calendar.db        # 交易日历
│   ├── auction_tdx_data.db      # 竞价监控数据
│   └── ...
│
├── output/                       # 输出目录（图表、Excel等）
│
├── src/                          # 核心源码
│   ├── api/
│   │   └── tushare_client.py    # Tushare API 客户端
│   └── data/
│       ├── daily_data_manager.py     # 日线数据管理
│       ├── trade_calendar.py         # 交易日历管理
│       ├── three_line_sentiment.py   # 情绪周期计算
│       └── dragon_head_selector.py   # 龙头股筛选器
│
└── skills/                       # 功能模块
    ├── sentiment-monitor/        # 情绪周期监控
    │   └── scripts/
    │       └── run_sentiment_monitor.py
    ├── auction-monitor-tdx/      # 通达信竞价监控
    │   └── scripts/
    │       ├── auction_collector_tdx_v2.py   # 主监控脚本
    │       ├── dragon_auction_auto.py        # 龙抬头竞价监控
    │       └── ...
    └── auction-monitor/          # 基础竞价监控
        └── scripts/
```

## 🚀 快速开始

### 1. 环境要求

- **Python**: 3.9 或更高版本
- **操作系统**: Windows 10/11 (推荐) / macOS / Linux
- **通达信**: 如需使用竞价监控功能，需安装通达信客户端并开通 TQ 策略权限

### 2. 安装依赖

```bash
# 克隆项目
cd quant-agent

# 创建虚拟环境（推荐）
python -m venv venv

# 激活虚拟环境
# Windows:
venv\Scripts\activate
# macOS/Linux:
source venv/bin/activate

# 一键安装所有依赖
pip install -r requirements.txt
```

#### 依赖清单

| 依赖包 | 版本 | 用途 |
|--------|------|------|
| `pandas` | >=2.0.0 | 数据处理和分析 |
| `numpy` | >=1.24.0 | 数值计算 |
| `matplotlib` | >=3.7.0 | 图表绘制 |
| `seaborn` | >=0.12.0 | 高级可视化 |
| `tushare` | >=1.4.0 | 股票数据接口 |
| `openpyxl` | >=3.1.0 | Excel 文件导出 |
| `python-dotenv` | >=1.0.0 | 环境变量管理 |
| `requests` | >=2.31.0 | 网络请求 |

### 3. 配置环境变量

```bash
# 复制示例文件
cp .env.example .env

# 编辑 .env 文件，填入你的 Tushare Token
# Windows:
notepad .env
# macOS/Linux:
vim .env
```

在 `.env` 文件中配置：

```bash
TUSHARE_TOKEN=your_tushare_token_here
```

### 4. 验证安装

```bash
# 测试基础功能
python -c "from src.api.tushare_client import TushareClient; print('OK: Dependencies installed successfully')"

# 生成测试图表（需要配置 Tushare Token）
python run_three_line_chart.py --no-update
```

## 📊 功能模块

### 一、情绪周期监控 (Sentiment Monitor)

监控市场情绪的三个核心指标：

| 指标 | 颜色 | 计算公式 |
|------|------|----------|
| **大盘系数** | 🔴 红线 | 上涨家数 / 20 |
| **超短情绪** | 🟣 紫线 | 涨停数 + 新增百日新高/2 + 昨日涨停表现×10 |
| **亏钱效应** | 🟢 绿线 | 炸板率 + 2×(跌停数 + 大幅回撤) |

#### 使用方法

**方式1: 使用 Skill 脚本（推荐）**

```bash
cd skills/sentiment-monitor/scripts
python run_sentiment_monitor.py
```

**方式2: 使用根目录脚本**

```bash
python run_three_line_chart.py
```

#### 命令行参数

```bash
# 分析最近30个交易日
python run_sentiment_monitor.py --days 30

# 不更新数据，使用现有数据（快速模式）
python run_sentiment_monitor.py --no-update

# 指定日期范围
python run_sentiment_monitor.py --start 20260113 --end 20260130
```

#### 输出文件

所有输出保存在 `output/` 目录：

- `three_line_auto_YYYYMMDD_HHMM.png` - 三线分开图
- `three_line_combined_auto_YYYYMMDD_HHMM.png` - 三线合并图
- `three_line_auto_YYYYMMDD_HHMM.xlsx` - Excel数据

---

### 二、竞价监控 (Auction Monitor TDX)

基于通达信 TDX 的实时竞价监控系统，支持 5 档盘口数据监控。

#### 前置要求

1. **安装通达信客户端**并登录
2. **开通 TQ 策略权限**
3. **配置通达信路径**（在脚本中修改 `TDX_PATH`）

#### 使用方法

**启动竞价监控（通用版）**

```bash
cd skills/auction-monitor-tdx/scripts

# 使用通达信监控（推荐）
python auction_collector_tdx_v2.py --pool dragon --interval 5 --duration 15
```

**启动龙抬头竞价监控**

```bash
# 自动获取当日龙头股池并监控
python dragon_auction_auto.py
```

#### 命令行参数

```bash
# --pool: 股票池类型 (dragon/self)
# --interval: 采集间隔（秒）
# --duration: 监控时长（分钟）

python auction_collector_tdx_v2.py --pool dragon --interval 5 --duration 15
```

#### 输出数据

- **实时监控**: 控制台显示 TOP10 涨跌幅股票、5 档盘口
- **数据存储**: `data/auction_tdx_data.db`
- **数据库表**: `auction_snapshot`（包含 5 档买卖盘数据）

---

### 三、龙头股筛选 (Dragon Head Selector)

基于多维度因子的龙头股筛选系统。

#### 使用方式

在其他脚本中导入使用：

```python
from src.data.dragon_head_selector import DragonHeadSelector
from src.api.tushare_client import TushareClient

client = TushareClient()
selector = DragonHeadSelector(client)

# 生成股池
df_pool = selector.select_dragon_pool(trade_date='20260206')
print(df_pool)
```

#### 股池分级

1. **连板龙头** - 连续涨停的强势股
2. **首板补涨** - 首个涨停的潜力股
3. **热榜龙头** - 热度排名前列的股票
4. **趋势龙头** - 技术面趋势向上的股票

---

### 四、数据管理

#### 日线数据更新

自动更新或手动更新日线数据：

```python
from src.data.daily_data_manager import DailyDataManager
from src.api.tushare_client import TushareClient

client = TushareClient()
manager = DailyDataManager(tushare_pro=client.pro)

# 快速更新（按日期批量获取）
manager.update_daily_data_fast(
    start_date='20260101',
    end_date='20260206',
    trade_calendar_manager=cal_manager
)
```

#### 交易日历管理

```python
from src.data.trade_calendar import TradeCalendarManager

# 获取最近N个交易日
recent_days = cal_manager.get_last_n_trading_days(20)

# 获取下一个交易日
next_day = cal_manager.get_next_trading_day('20260206')

# 获取上一个交易日
prev_day = cal_manager.get_previous_trading_day('20260206')
```

---

## 📈 典型工作流

### 盘前准备（08:45 - 09:15）

```bash
# 1. 启动通达信客户端并登录

# 2. 更新情绪周期数据
python skills/sentiment-monitor/scripts/run_sentiment_monitor.py --no-update

# 3. 查看昨日情绪数据（决策参考）
ls output/three_line_*.png
```

### 竞价监控（09:15 - 09:25）

```bash
# 启动竞价监控
cd skills/auction-monitor-tdx/scripts
python auction_collector_tdx_v2.py --pool dragon --interval 5 --duration 15
```

### 盘后分析（15:00 后）

```bash
# 更新日线数据并生成最新情绪图
python skills/sentiment-monitor/scripts/run_sentiment_monitor.py
```

---

## 🔧 高级配置

### Windows 定时任务

使用 `setup_windows_scheduler.py` 设置定时任务：

```bash
python setup_windows_scheduler.py
```

### 自定义股票池

在竞价监控中使用自定义股票池：

```bash
# 创建 self 文件夹并添加股票代码
# skills/auction-monitor-tdx/scripts/self/my_pool.txt

# 每行一个股票代码
000001.SZ
600000.SH
...

# 运行监控
python auction_collector_tdx_v2.py --pool self
```

---

## 🗄️ 数据库说明

| 数据库文件 | 说明 | 主要表 |
|-----------|------|--------|
| `daily_data.db` | 日线数据 | `daily_data` |
| `trade_calendar.db` | 交易日历 | `trade_cal` |
| `auction_tdx_data.db` | 竞价数据 | `auction_snapshot` |
| `ths_members.db` | 同花顺板块 | `ths_members` |

---

## ⚠️ 注意事项

1. **Tushare Token**: 必须在 `.env` 文件中配置有效的 Tushare Token
2. **通达信权限**: 竞价监控需要通达信 TQ 策略权限
3. **数据更新**: 首次使用需要运行数据更新，耗时较长
4. **网络连接**: 确保网络稳定，避免因断网导致数据获取失败

---

## 📄 依赖清单

完整依赖列表见 [`requirements.txt`](requirements.txt)。

### 核心依赖

| 依赖包 | 版本 | 用途 | 必需 |
|--------|------|------|------|
| `pandas` | >=2.0.0 | 数据处理和分析 | ✅ |
| `numpy` | >=1.24.0 | 数值计算 | ✅ |
| `matplotlib` | >=3.7.0 | 图表绘制 | ✅ |
| `seaborn` | >=0.12.0 | 高级可视化 | ✅ |
| `tushare` | >=1.4.0 | 股票数据接口 | ✅ |
| `openpyxl` | >=3.1.0 | Excel 文件导出 | ✅ |
| `python-dotenv` | >=1.0.0 | 环境变量管理 | ✅ |
| `requests` | >=2.31.0 | 网络请求 | ✅ |
| `python-dateutil` | >=2.8.0 | 日期时间处理 | ✅ |

### 可选依赖

| 依赖包 | 用途 | 说明 |
|--------|------|------|
| `schedule` | 定时任务 | `setup_windows_scheduler.py` 需要 |
| `pywin32` | Windows 接口 | 仅 Windows 平台使用 |

### 安装命令

```bash
# 安装全部依赖
pip install -r requirements.txt

# 安装核心依赖（最小化安装）
pip install pandas numpy matplotlib seaborn tushare openpyxl python-dotenv requests

# 开发模式安装（包含可选依赖）
pip install -r requirements.txt
pip install schedule pywin32
```

---

## 🤝 贡献指南

欢迎提交 Issue 和 PR！

---

## 📜 许可证

MIT License

---

## 📞 联系方式

如有问题，请在 GitHub 上提交 Issue。
