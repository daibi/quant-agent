---
name: auction-monitor
description: A股开盘竞价实时监控系统。用于在9:15-9:25竞价时段采集盘口数据、计算竞价指标、检测异常并输出分析报告。支持Tushare realtime_quote接口，可监控1000只股票池的竞价金额、竞价强度、价格漂移等指标。Use when user needs to monitor pre-market auction data, analyze bidding trends, detect unusual bidding activities, or build auction-based trading signals.
---

# Auction Monitor - A股开盘竞价监控

竞价监控系统用于在每日开盘前（9:15-9:25）采集和分析集合竞价数据。

## 核心功能

1. **数据采集**: 每分钟采集1000只股票的五档盘口数据
2. **指标计算**: 竞价金额、竞价强度、价格漂移、量比等
3. **异常检测**: 竞价异动、大单突袭、价格跳变
4. **实时监控**: 终端仪表盘展示TOP股票
5. **历史存档**: SQLite存储供盘后分析

## 快速开始

### 1. 配置股票池

```python
# 方法一：使用前一天涨停股（推荐）
python scripts/auction_collector.py --pool limit_up

# 方法二：使用自定义股票列表
python scripts/auction_collector.py --pool-file my_stocks.txt

# 方法三：指定具体股票
python scripts/auction_collector.py --stocks "000001.SZ,000002.SZ,600000.SH"
```

### 2. 启动监控

```python
# 完整模式：采集+分析+仪表盘
python scripts/auction_collector.py --mode full --visualize

# 仅采集模式（后台运行）
python scripts/auction_collector.py --mode collect

# 分析模式（读取已采集数据）
python scripts/auction_analyzer.py --date 20260204 --top 20
```

### 3. 查看实时仪表盘

```python
python scripts/auction_dashboard.py --refresh 5
```

## 竞价时段策略

| 时段 | 频率 | 重点监控 |
|-----|------|---------|
| 9:15-9:20 | 30秒/次 | 可撤单阶段，观察试盘 |
| 9:20-9:25 | 10秒/次 | 不可撤单，真实意图 |
| 9:25:00 | 快照 | 最终开盘定价 |

## 核心指标说明

### 竞价金额 (AuctionAmount)
计算公式：`成交量 × 最新价`
- 意义：反映竞价参与度
- 阈值：>1000万为活跃，>5000万为极度活跃

### 竞价强度 (BidAskRatio)
计算公式：`买盘总量 / 卖盘总量`
- >2.0：强势看多
- 0.5-2.0：平衡
- <0.5：弱势看空

### 价格漂移 (PriceDrift)
计算公式：`(最新价 - 开盘价) / 开盘价 × 100%`
- 正值：竞价推高
- 负值：竞价压低

### 量比 (VolumeRatio)
计算公式：`竞价成交量 / 前5日平均开盘量`
- >3：放量明显
- >5：异常放量

## 异常检测规则

```python
# 1. 竞价异动
价格漂移 > 5% 且 竞价金额 > 3000万

# 2. 大单突袭
最后一分钟 竞价金额增长 > 50%

# 3. 价格跳变
连续两次采集 价格变化 > 2%

# 4. 量比异常
量比 > 10 且 竞价强度 > 3
```

## 文件说明

| 文件 | 用途 |
|-----|------|
| `scripts/auction_collector.py` | 数据采集主程序 |
| `scripts/auction_analyzer.py` | 数据分析模块 |
| `scripts/auction_dashboard.py` | 实时监控面板 |
| `references/schema.md` | 数据库表结构 |
| `references/indicators.md` | 指标计算公式详解 |

## 数据存储

数据库：`data/auction_data.db`

主要表：
- `auction_tick`: 原始tick数据
- `auction_summary`: 每分钟汇总
- `auction_alerts`: 异常提醒记录
- `stock_pool`: 监控股票池

详见 [references/schema.md](references/schema.md)

## 依赖安装

```bash
pip install tushare pandas numpy sqlite3 colorama tabulate
```

## 使用示例

### 示例1：基础监控
```python
from scripts.auction_collector import AuctionCollector

collector = AuctionCollector()
collector.set_stock_pool_source('limit_up')  # 使用昨日涨停股
collector.start_monitoring(duration_minutes=10)
```

### 示例2：自定义提醒
```python
from scripts.auction_analyzer import AuctionAnalyzer

analyzer = AuctionAnalyzer()
analyzer.add_alert_rule(
    name='强势竞价',
    condition=lambda r: r['bid_ask_ratio'] > 3 and r['amount'] > 50000000,
    callback=lambda s: print(f"🚀 强势: {s['name']}")
)
analyzer.run_analysis('20260204')
```

### 示例3：实时仪表盘
```python
from scripts.auction_dashboard import AuctionDashboard

dash = AuctionDashboard(refresh_interval=5)
dash.show_metrics(['amount', 'bid_ask_ratio', 'price_drift'])
dash.run()
```

## 注意事项

1. **API限制**: Tushare realtime_quote 无积分要求，但为爬虫接口，可能不稳定
2. **频率控制**: 建议30秒以上间隔，避免触发限流
3. **数据延迟**: 新浪数据源有约1-3秒延迟
4. **容错处理**: 网络异常时会自动重试，最多3次

## 故障排查

### 问题1：获取数据为空
- 检查是否在交易时间（9:15-9:25）
- 检查股票代码格式（需带.SZ/.SH后缀）
- 检查Tushare token是否有效

### 问题2：频繁超时
- 增大请求间隔：`--interval 60`
- 减少股票数量：`--max-stocks 500`
- 检查网络连接

### 问题3：数据不更新
- 这是爬虫接口，竞价结束后会返回最后状态
- 9:25后数据不再变化，需等待次日开盘

## 扩展开发

### 添加自定义指标
```python
def calculate_my_indicator(df):
    df['my_indicator'] = df['amount'] / df['volume'] * 100
    return df

analyzer.register_indicator('my_indicator', calculate_my_indicator)
```

### 对接交易系统
```python
def on_strong_auction(stock):
    # 买入逻辑
    order.buy(stock['ts_code'], price=stock['price'])

collector.on_event('strong_signal', on_strong_auction)
```
