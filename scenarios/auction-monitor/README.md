# A股竞价阶段监控方案

基于 `market_trading_docs/如何选题材.txt` 中的竞价监控方法论，实现9:15-9:25竞价阶段的完整数据跟踪方案。

## 功能特性

- ✅ **精准9:15启动** - 等待到准确的9:15:00开始第一轮采集
- ✅ **可调节轮询间隔** - 支持1秒-60秒间隔，默认5秒
- ✅ **时间序列持久化** - 所有快照数据按时间戳存储到SQLite
- ✅ **关键时间点分析** - 自动输出9:15/9:20/9:25分析报告
- ✅ **板块涨幅排名** - 实现"九四选股法"板块计算

## 目录结构

```
scenarios/auction-monitor/
├── README.md                      # 本文件
├── scripts/
│   ├── auction_db.py             # 数据库管理（时间序列存储）
│   ├── precise_scheduler.py      # 精准时间调度
│   ├── auction_monitor.py        # 核心监控逻辑
│   └── run_monitor.py            # 启动入口
└── data/
    └── auction_monitor.db        # SQLite数据库
```

## 使用方法

### 1. 启动监控（9:15前运行）

```bash
cd scenarios/auction-monitor/scripts

# 默认配置（5秒间隔，等待9:15精准启动）
python run_monitor.py

# 3秒间隔（更精细的数据）
python run_monitor.py --interval 3

# 立即启动（不等待9:15，用于测试）
python run_monitor.py --no-precise
```

### 2. 查看数据

```bash
# 查看数据库统计
python run_monitor.py --stats

# 查看今天采集的时间点
python run_monitor.py --history

# 查询9:15的快照数据
python run_monitor.py --query 9:15

# 查询9:25的快照数据
python run_monitor.py --query 9:25
```

## 数据模型

### 1. auction_snapshots - 原始快照数据

| 字段 | 说明 |
|------|------|
| ts_code | 股票代码 |
| query_time | 查询时间戳 '2025-02-22 09:15:00' |
| query_timestamp | Unix时间戳（毫秒精度）|
| bid_price1/bid_volume1 | 买一档盘口（封单价/量）|
| ... | 其他rt_k字段 |

### 2. sector_analysis - 板块分析结果

| 字段 | 说明 |
|------|------|
| sector_code | 板块代码 |
| analysis_time | 分析时间 |
| avg_change | 板块平均涨幅 |
| yi_zi_count | 一字板数量 |
| ... | 其他指标 |

### 3. yi_zi_stats - 一字板统计

| 字段 | 说明 |
|------|------|
| query_time | 时间戳 |
| ts_code | 股票代码 |
| 封单额 | 封单金额（亿元）|

## 监控流程

```
9:15:00 ─┬─ 开始第一轮采集
         ├─ 保存到数据库
         └─ 输出【9:15隔夜单分析】
            
9:15:05 ── 第二轮采集
9:15:10 ── 第三轮采集
...

9:20:00 ─┬─ 采集
         └─ 输出【9:20分水岭分析】（对比9:15数据）

...

9:25:00 ─┬─ 最后一轮采集
         └─ 输出【9:25板块涨幅排名】（九四选股法）

→ 结束
```

## 关键分析输出

### 9:15 隔夜单分析
- 一字板总数统计
- 亿级封单排行（三加一判定依据）
- 板块一字板分布

### 9:20 分水岭分析
- 对比9:15和9:20封单变化
- 识别假一字（撤单>50%）
- 识别真一字（封单稳定）

### 9:25 板块排名（九四选股法）
- 板块平均涨幅排名
- 板块内上涨家数占比
- 一字板数量统计

## 与上游Skill的依赖

本方案依赖以下Skill：

1. **ths-sector-manager** - 提供板块及成分股数据
2. **a-share-snapshot-poller** - 提供rt_k实时快照能力

使用前请确保：
```bash
# 更新板块数据（每日收盘后执行）
cd .agents/skills/ths-sector-manager/scripts
python update_ths_sectors.py
```

## Agent驱动执行流程

### 方案一：定时任务 + Agent查询（推荐）

1. **Windows定时任务** 每天9:14自动启动监控
2. **Agent** 在9:25后查询结果并生成报告

```powershell
# 创建定时任务
$action = New-ScheduledTaskAction -Execute "python" `
    -Argument "E:\quant-agent\scenarios\auction-monitor\scripts\run_monitor.py --interval 5"
$trigger = New-ScheduledTaskTrigger -Daily -At "9:14 AM"
Register-ScheduledTask -TaskName "AuctionMonitor" -Action $action -Trigger $trigger
```

```python
# Agent查询代码
from agent_scheduler import get_auction_status, get_915_report, get_925_report

# 检查状态
status = get_auction_status()
if status['status'] == 'completed':
    # 获取9:15隔夜单分析
    report_915 = get_915_report()
    print(f"一字板: {report_915['yi_zi_count']}")
    
    # 获取9:25板块排名
    ranking = get_925_report(top_n=10)
    for sector in ranking:
        print(f"{sector['sector_name']}: {sector['avg_change']:+.2f}%")
```

### 方案二：Agent直接启动

Agent主动启动监控并等待结果：

```python
from agent_scheduler import AgentAuctionScheduler

scheduler = AgentAuctionScheduler(poll_interval=5.0)
scheduler.start_sync()  # 阻塞直到9:25结束

# 获取结果
report = scheduler.get_915_analysis()
ranking = scheduler.get_925_ranking()
```

详见 [AGENT_WORKFLOW.md](AGENT_WORKFLOW.md)

## 注意事项

1. **网络稳定性** - 竞价时段网络延迟会影响数据准确性
2. **API频率限制** - Tushare rt_k接口有频率限制，建议间隔>=3秒
3. **系统时间** - 确保系统时间准确，或启用NTP同步
4. **数据存储** - 数据库文件会持续增长，建议定期清理历史数据

## 扩展开发

### 自定义分析逻辑

```python
from auction_monitor import AuctionMonitor

class MyMonitor(AuctionMonitor):
    def _analyze_925(self, query_time):
        super()._analyze_925(query_time)
        # 添加自定义分析...
        
monitor = MyMonitor(poll_interval=3.0)
monitor.run()
```

### 查询历史数据

```python
from auction_db import AuctionDatabase

db = AuctionDatabase()

# 获取9:15-9:25所有数据
df = db.get_snapshots_range('2025-02-22 09:15:00', '2025-02-22 09:25:00')

# 获取特定时间数据
df = db.get_snapshots_by_time('2025-02-22 09:20:00')
```
