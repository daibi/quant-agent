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
└── skills/                       # 功能模块（Skill）
    ├── sector-analyzer/          # 板块分析模块（纯本地数据）⭐ 推荐
    │   ├── README.md
    │   └── scripts/
    │       ├── sector_analyzer.py      # 板块分析主脚本
    │       └── tdx_local_sector_manager.py  # 通达信板块数据管理
    ├── sentiment-monitor/        # 情绪周期监控（盘后/盘前）
    │   ├── README.md
    │   └── scripts/
    │       └── run_sentiment_monitor.py      # 生成情绪三线图
    ├── dragon-pool-generator/    # 龙头股池生成器（盘后必做）
    │   ├── README.md
    │   └── scripts/
    │       └── run_pool_generator.py         # 生成次日监控股池
    ├── auction-monitor-tdx/      # 通达信竞价监控（盘前）
    │   ├── README.md
    │   └── scripts/
    │       ├── auction_collector_tdx_v2.py   # 核心采集器
    │       ├── dragon_auction_auto.py        # 自动监控入口（推荐）
    │       └── quick_dragon_monitor.py       # 快速监控
    └── auction-monitor/          # 基础竞价监控（备用）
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

# Windows:
notepad .env
# macOS/Linux:
vim .env
```

在 `.env` 文件中配置：

```bash
TUSHARE_TOKEN=your_tushare_token_here
```

### 4. 初始化数据 (新服务器必需)

在新服务器上首次运行时，需要初始化基础数据：

```bash
# 运行初始化脚本 (推荐标准模式，获取30天历史数据)
python init_server.py

# 或快速模式 (仅基础数据，不获取历史日线)
python init_server.py --quick

# 或完整模式 (获取90天历史数据)
python init_server.py --full
```

初始化内容：
- 创建数据库表结构
- 获取交易日历数据
- 获取同花顺板块列表
- 获取历史日线数据 (可选)
- 预计算三线数据缓存 (可选)

详细部署指南见：[DEPLOYMENT.md](DEPLOYMENT.md)

### 5. 验证安装

```bash
# 测试基础功能
python -c "from src.api.tushare_client import TushareClient; print('OK: Dependencies installed successfully')"

# 生成测试图表（需要配置 Tushare Token）
python run_three_line_chart.py --no-update
```

---

## 🎯 首次使用快速指南

如果你是第一次使用，按照以下步骤操作：

### 第1步：盘后生成股池（必须！）

```bash
# 每天收盘后（15:00后）运行
cd skills/dragon-pool-generator/scripts
python run_pool_generator.py

# 确认生成成功
python run_pool_generator.py --show-latest
```

### 第2步：次日竞价监控

```bash
# 次日开盘前（09:15前）
cd skills/auction-monitor-tdx/scripts

# 确保通达信已登录，然后启动监控
python dragon_auction_auto.py
```

### 第3步：查看情绪（可选）

```bash
# 生成情绪周期图表
cd skills/sentiment-monitor/scripts
python run_sentiment_monitor.py
```

### 关键提示

| 时间点 | 必须执行 | 说明 |
|--------|---------|------|
| **每日15:00后** | ✅ `dragon-pool-generator` | 生成次日股池，**必须先执行** |
| **次日09:15** | ✅ `auction-monitor-tdx` | 竞价监控，依赖前一步的股池 |
| **任意时间** | ⚪ `sentiment-monitor` | 情绪分析，不影响监控 |

## 📊 功能模块

### 一、板块分析 (Sector Analyzer) ⭐ 推荐

基于本地日线数据的板块分析模块，**纯本地运行，无需 Tushare API**。

#### 特点
- ✅ 从 `data/daily_data.db` 读取日线数据，不调用 Tushare API
- ✅ 自动检查数据完整性，数据不存在时提醒
- ✅ 自动判断最近交易日（今天或前序交易日）
- ✅ 识别上涨队列板块和断板板块
- ✅ 速度更快（约1-2分钟分析512个板块）

#### 使用方法

```bash
cd debug

# 分析最近交易日（自动判断）
python sector_analyzer.py

# 分析指定日期
python sector_analyzer.py --date 20260206

# 只检查数据是否存在
python sector_analyzer.py --check-only
```

#### 输出
- `data/featured_sectors.db` - 精选板块数据
- `output/featured_sectors_YYYYMMDD.csv` - CSV报告

#### 数据要求
- 需要 `data/daily_data.db` 包含目标日期的日线数据
- 如果数据不存在，模块会提醒并提供解决方案

---

### 二、情绪周期监控 (Sentiment Monitor)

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

### 三、竞价监控 (Auction Monitor TDX)

基于通达信 TDX 的实时竞价监控系统，支持 5 档盘口数据监控。

#### 前置要求

1. **安装通达信客户端**并登录
2. **开通 TQ 策略权限**
3. **先生成股池**: 必须先运行 `dragon-pool-generator` 生成股池

#### 核心脚本

| 脚本 | 功能 | 推荐使用场景 |
|------|------|-------------|
| `auction_collector_tdx_v2.py` | **核心采集器**，支持手动参数 | 自定义监控参数 |
| `dragon_auction_auto.py` | 自动监控入口，调用V2 | **日常使用推荐** |

#### 使用方法

**方式1: 自动监控（推荐）**

非交互式，自动加载股池并监控到09:25：

```bash
cd skills/auction-monitor-tdx/scripts

# 自动加载dragon股池，监控15分钟，每5秒采集
python dragon_auction_auto.py
```

**方式2: 手动控制**

```bash
cd skills/auction-monitor-tdx/scripts

# 使用dragon股池（需先生成）
python auction_collector_tdx_v2.py --pool dragon --interval 5 --duration 15

# 使用自定义股池
python auction_collector_tdx_v2.py --pool self --interval 5 --duration 15
```

#### 命令行参数

```bash
# --pool: 股票池类型
#   - dragon: 使用 dragon-pool-generator 生成的股池（推荐）
#   - self:   使用自定义股票池
#
# --interval: 采集间隔（秒）
# --duration: 监控时长（分钟）

python auction_collector_tdx_v2.py --pool dragon --interval 5 --duration 15
```

#### 输出数据

| 输出类型 | 说明 | 位置 |
|---------|------|------|
| 实时监控 | 控制台显示 TOP10、5档盘口 | 控制台 |
| 数据存储 | 竞价完整数据 | `data/auction_tdx_data.db` |
| 数据表 | 5档买卖盘、涨跌幅等 | `auction_snapshot` |

#### 故障排查

**问题**: "无法加载龙头股池"

**解决**: 
```bash
# 先运行股池生成器
python skills/dragon-pool-generator/scripts/run_pool_generator.py

# 再启动监控
python skills/auction-monitor-tdx/scripts/dragon_auction_auto.py
```

---

### 四、龙头股池生成器 (Dragon Pool Generator)

**⏰ 每日必做**：盘后自动生成下一交易日的竞价监控股池。

> ⚠️ **重要**: 这是 `auction-monitor-tdx` 的前置步骤，必须先运行！

#### 为什么需要这个步骤？

竞价监控需要知道**明天要监控哪些股票**。这个技能在每日收盘后：
1. 拉取当日实际涨停数据
2. 按4级筛选体系生成股池
3. 保存到数据库供次日使用

#### 使用方法

**每日收盘后执行（15:00后）**:

```bash
cd skills/dragon-pool-generator/scripts

# 自动生成当日股池
python run_pool_generator.py

# 查看生成的股池详情
python run_pool_generator.py --show-latest
```

#### 4级筛选逻辑

| 优先级 | 类型 | 数量占比 | 筛选条件 |
|-------|------|---------|---------|
| 1 | **连板龙头** | ~5% | 当日涨停 + 连板天数 > 1 |
| 2 | **首板潜力** | ~25% | 当日涨停 + 连板天数 = 1 |
| 3 | **人气龙头** | ~45% | 同花顺热榜 TOP100 |
| 4 | **趋势龙头** | ~25% | 近5日涨幅 TOP50 |

#### 输出数据

- **数据库**: `data/auction_monitor.db`
- **表**: `dragon_pool`
- **用途**: 供次日 `auction-monitor-tdx` 竞价监控使用

---

### 五、龙头股筛选器 (Dragon Head Selector - 核心库)

**🔧 开发者使用**：核心选股逻辑库，被 `dragon-pool-generator` 调用。

#### 适用场景

- 在其他Python脚本中集成选股功能
- 自定义选股逻辑
- 批量生成历史股池数据

#### 使用方式

```python
from src.data.dragon_head_selector import DragonHeadSelector
from src.api.tushare_client import TushareClient

client = TushareClient()
selector = DragonHeadSelector()

# 生成股池（盘后使用当日数据）
pool = selector.select_dragon_pool(
    trade_date='20260206',
    use_previous_day=False  # False=当日数据，True=前日数据
)

# 查看结果
for stock in pool[:10]:
    print(f"{stock['ts_code']} {stock['ts_name']}: {stock['dragon_type']}")
```

> 💡 **普通用户**: 直接使用 `dragon-pool-generator` 即可，无需手动调用此库。

---

### 六、数据管理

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

### 技能协作关系

```
┌─────────────────────────────────────────────────────────────────┐
│                         盘后 (15:00 后)                          │
├─────────────────────────────────────────────────────────────────┤
│  ┌─────────────────────┐         ┌──────────────────────────┐  │
│  │ sentiment-monitor   │         │ dragon-pool-generator    │  │
│  │ run_sentiment_      │         │ run_pool_generator.py    │  │
│  │   _monitor.py       │         │                          │  │
│  └──────────┬──────────┘         └────────────┬─────────────┘  │
│             ↓ 生成图表                        ↓ 生成股池        │
│        output/three_line_*.png          auction_monitor.db      │
└─────────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────────┐
│                       次日盘前 (08:45-09:15)                     │
├─────────────────────────────────────────────────────────────────┤
│  查看情绪图表，确认当日市场氛围                                   │
│  python skills/sentiment-monitor/scripts/run_sentiment_monitor.py │
│           --no-update                                           │
└─────────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────────┐
│                      竞价时段 (09:15-09:25)                      │
├─────────────────────────────────────────────────────────────────┤
│  ┌───────────────────────────────────────────────────────────┐  │
│  │              auction-monitor-tdx                           │  │
│  │  ┌─────────────────┐         ┌───────────────────────┐   │  │
│  │  │ dragon_auction  │   OR    │ auction_collector_    │   │  │
│  │  │ _auto.py        │         │   tdx_v2.py           │   │  │
│  │  └────────┬────────┘         └───────────┬───────────┘   │  │
│  │           ↓ 读取 dragon_pool             ↓ 5秒间隔采集   │  │
│  │           └───────────────────────────────────────┐        │  │
│  │                                                   ↓        │  │
│  │                             data/auction_tdx_data.db       │  │
│  └───────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
```

### 详细操作步骤

#### 1. 盘后工作（每日 15:00 后）

**必须执行（生成次日股池）**:
```bash
# 生成下一交易日竞价监控股池
cd skills/dragon-pool-generator/scripts
python run_pool_generator.py

# 验证股池生成成功
python run_pool_generator.py --show-latest
```

**可选（情绪分析）**:
```bash
# 生成情绪周期图表
cd skills/sentiment-monitor/scripts
python run_sentiment_monitor.py
```

#### 2. 盘前准备（08:45 - 09:15）

```bash
# 1. 启动通达信客户端并登录（确保TQ策略权限可用）

# 2. 查看昨日情绪数据（快速决策参考）
ls output/three_line_*.png
```

#### 3. 竞价监控（09:15 - 09:25）

**方式1: 自动监控（推荐）**
```bash
cd skills/auction-monitor-tdx/scripts
python dragon_auction_auto.py
```

**方式2: 手动控制**
```bash
cd skills/auction-monitor-tdx/scripts
python auction_collector_tdx_v2.py --pool dragon --interval 5 --duration 15
```

#### 4. 连续交易日工作流

```bash
# 每天收盘后执行（15:00后）
python skills/dragon-pool-generator/scripts/run_pool_generator.py

# 次日开盘前（09:15前）
python skills/auction-monitor-tdx/scripts/dragon_auction_auto.py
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
| `auction_monitor.db` | 股池数据 | `dragon_pool` |
| `auction_tdx_data.db` | 竞价数据 | `auction_snapshot` |
| `ths_members.db` | 同花顺板块 | `ths_members` |

### 数据库关系图

```
dragon-pool-generator/run_pool_generator.py
                ↓ 生成并保存
        data/auction_monitor.db (dragon_pool表)
                ↓ 读取股池
auction-monitor-tdx/auction_collector_tdx_v2.py
                ↓ 采集竞价数据并保存
        data/auction_tdx_data.db (auction_snapshot表)
```

---

## ⚠️ 注意事项

### 关键依赖

1. **Tushare Token**: 必须在 `.env` 文件中配置有效的 Tushare Token
2. **通达信权限**: 竞价监控需要通达信 TQ 策略权限
3. **股池生成顺序**: **必须先运行 `dragon-pool-generator`，再运行 `auction-monitor-tdx`**

### 常见问题

**Q: 竞价监控报错 "无法加载龙头股池"**

A: 你必须先运行股池生成器：
```bash
# 先执行这个
python skills/dragon-pool-generator/scripts/run_pool_generator.py

# 然后再启动监控
python skills/auction-monitor-tdx/scripts/dragon_auction_auto.py
```

**Q: 股池数据过时了怎么办？**

A: 股池必须每日收盘后重新生成，使用昨日数据会导致监控错误的股票。务必在 **15:00后** 重新运行：
```bash
python skills/dragon-pool-generator/scripts/run_pool_generator.py
```

**Q: 首次使用需要准备什么？**

A: 首次使用只需：
1. 配置 `.env` 文件（Tushare Token）
2. 安装依赖 `pip install -r requirements.txt`
3. 收盘后运行一次 `run_pool_generator.py` 生成首个股池

### 其他

- **网络连接**: 确保网络稳定，避免因断网导致数据获取失败
- **数据更新**: 情绪监控首次使用可能需要更新历史数据，耗时较长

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
