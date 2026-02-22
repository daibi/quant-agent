# Agent驱动的竞价监控执行流程

## 架构设计

```
┌─────────────────────────────────────────────────────────────────────────┐
│                           Agent层（决策中心）                              │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐                  │
│  │ 调度决策     │  │ 结果分析     │  │ 文本生成     │                  │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘                  │
└─────────┼─────────────────┼─────────────────┼──────────────────────────┘
          │                 │                 │
          │ 1. 状态查询     │ 4. 获取结果    │ 5. 生成报告
          │                 │                │
┌─────────┼─────────────────┼─────────────────┼──────────────────────────┐
│         │                 │                 │                          │
│  ┌──────▼───────┐  ┌──────▼───────┐  ┌──────▼───────┐                  │
│  │              │  │              │  │              │                  │
│  │  check_      │  │  get_915_    │  │  get_925_    │                  │
│  │  auction_    │  │  report()    │  │  report()    │                  │
│  │  status()    │  │              │  │              │                  │
│  │              │  │              │  │              │                  │
│  └──────────────┘  └──────────────┘  └──────────────┘                  │
│                                                                         │
│                    Scheduler层（调度执行）                               │
│  ┌────────────────────────────────────────────────────────────────┐    │
│  │  AgentScheduler                                                │    │
│  │  ├─ 交易日检测                                                  │    │
│  │  ├─ 精准时间等待（9:15:00）                                     │    │
│  │  ├─ 启动AuctionMonitor                                          │    │
│  │  ├─ 轮询采集（可配置间隔）                                       │    │
│  │  └─ 结果导出（JSON文件）                                        │    │
│  └────────────────────────────────────────────────────────────────┘    │
│                                                                         │
│                    Data层（持久化存储）                                  │
│  ┌────────────────────────────────────────────────────────────────┐    │
│  │  SQLite Database                                               │    │
│  │  ├─ auction_snapshots (时间序列数据)                            │    │
│  │  ├─ sector_analysis   (板块分析结果)                            │    │
│  │  └─ yi_zi_stats       (一字板统计)                              │    │
│  └────────────────────────────────────────────────────────────────┘    │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

## 两种Agent调用模式

### 模式一：被动查询模式（推荐）

Agent不主动启动监控，而是查询已运行的监控状态。适用于Windows定时任务已启动监控的场景。

```python
# Agent执行流程

import sys
sys.path.insert(0, 'scenarios/auction-monitor/scripts')
from agent_scheduler import get_auction_status, get_915_report, get_925_report

# 1. 检查当前状态
status = get_auction_status()
print(f"当前时间: {status['current_time']}")
print(f"监控状态: {status['status']}")

# 2. 根据状态决定行动
if status['status'] == 'running':
    print(f"监控进行中，已采集 {status['poll_count']} 次")
    print(f"最新数据: {status['latest_data_time']}")
    print(f"下一个关键点: {status['next_key_time']}")
    
elif status['status'] == 'completed':
    # 3. 获取9:15分析结果
    report_915 = get_915_report()
    if report_915['has_data']:
        print(f"一字板数量: {report_915['yi_zi_count']}")
        print(f"亿级封单: {report_915['yi_zi_billion_count']}")
        for stock in report_915['top_yi_zi'][:5]:
            print(f"  {stock['ts_code']} {stock['name']} 封单:{stock['封单额']:.2f}亿")
    
    # 4. 获取9:25板块排名
    ranking = get_925_report(top_n=10)
    print("\n板块涨幅排名Top10:")
    for i, sector in enumerate(ranking, 1):
        print(f"{i}. {sector['sector_name']} ({sector['avg_change']:+.2f}%)")

# 5. 生成自然语言报告
report_text = generate_natural_language_report(status, report_915, ranking)
print(report_text)
```

### 模式二：主动调度模式

Agent直接启动监控并等待结果。适用于需要Agent完全控制执行流程的场景。

```python
from agent_scheduler import AgentAuctionScheduler
import time

# 1. 创建调度器
scheduler = AgentAuctionScheduler(poll_interval=5.0)

# 2. 检查今天是否已执行
status = scheduler.check_auction_status()
if status['status'] == 'completed':
    print("今天监控已完成，直接读取结果")
    report_915 = scheduler.get_915_analysis()
    ranking = scheduler.get_925_ranking()
    
elif status['status'] == 'running':
    print("监控进行中，等待完成...")
    while status['status'] == 'running':
        time.sleep(10)
        status = scheduler.check_auction_status()
    
else:  # not_started
    print("启动监控...")
    # 3. 在当前线程启动（阻塞直到9:25结束）
    scheduler.start_sync()  # 阻塞式启动
    
    # 4. 获取结果
    report_915 = scheduler.get_915_analysis()
    ranking = scheduler.get_925_ranking()

# 5. 生成报告
print(generate_report(report_915, ranking))
```

## 推荐的Agent执行时序

```
交易日 Timeline:

08:30  ─┬─ Agent首次查询（可选）
        │   get_auction_status() -> 'not_started'
        │   
09:00  ─┼─ Agent可预热（检查数据库连接、板块数据）
        │   
09:14  ─┼─ Windows定时任务启动 run_monitor.py
        │   （或Agent主动启动监控）
        │   
09:15  ─┼─ 监控开始第一轮采集
        │   
09:15~ ─┼─ Agent可随时查询状态
        │   get_auction_status() -> 'running'
        │   
09:20  ─┼─ 分水岭分析完成
        │   
09:25  ─┼─ 监控结束，结果导出
        │   
09:25~ ─┼─ Agent获取完整报告
        │   get_915_report() -> 隔夜单分析
        │   get_925_report() -> 板块排名
        │   
09:30  ─┴─ Agent生成最终文本报告，供决策使用
```

## Agent调用接口汇总

| 函数 | 用途 | 返回值 |
|------|------|--------|
| `get_auction_status()` | 获取监控状态 | `{'status': 'running', 'poll_count': 5, ...}` |
| `get_915_report()` | 获取9:15隔夜单分析 | `{'yi_zi_count': 12, 'top_yi_zi': [...]}` |
| `get_925_report(n)` | 获取9:25板块排名 | `[{'sector_name': '...', 'avg_change': 3.5}, ...]` |

## 总结

**Agent不需要在9:14手动启动脚本！**

推荐的工作模式：
1. **定时任务模式**：Windows每天9:14自动启动监控
2. **Agent查询模式**：Agent在需要时（如9:25后）查询结果
3. **文本生成**：Agent基于结构化数据生成自然语言报告

这样Agent可以专注于分析和决策，而无需关心底层的调度执行细节。
