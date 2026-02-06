# 通达信竞价监控调试指南

## 概述

本文档介绍 `auction-monitor-tdx` 的调试工具和使用方法，帮助排查竞价数据监控中的实时性问题。

## 问题诊断

### 常见问题

1. **数据延迟高** - 轮询间隔过长或网络延迟
2. **数据缺失** - 某些股票无返回数据
3. **实时性不够** -  snapshot 方式本质是拉取，非推送

## 调试工具

### 1. 调试套件 (auction_debug_suite.py)

综合测试工具，可测试所有数据获取方式。

```bash
# 单股测试
python auction_debug_suite.py --stock 002830.SZ --mode single

# 批量测试（198只龙头股）
python auction_debug_suite.py --mode batch --pool dragon

# 全量测试
python auction_debug_suite.py --mode all
```

### 2. 性能基准测试 (auction_monitor_benchmark.py)

对比三种数据获取方式的性能。

```bash
# 对比 snapshot vs subscription vs full_tick
python auction_monitor_benchmark.py --stock 002830.SZ --duration 60
```

### 3. 简化监控器 (auction_monitor_simple.py)

5秒间隔、纯数据收集、无信号计算。

```bash
python auction_monitor_simple.py --pool --duration 10
```

## 数据获取方式对比

| 方式 | 方法 | 延迟 | 实时性 | 适用场景 |
|------|------|------|--------|----------|
| **Snapshot** | `get_market_snapshot` | 50-200ms | 一般 | 批量轮询 |
| **Batch** | `get_auction_data` | 5-10s(198只) | 一般 | 批量采集 |
| **Tick** | `get_full_tick` | 50-200ms | 较好 | 单股深度 |
| **Subscribe** | `subscribe_hq` | <10ms | 最好 | 实时监控(限100只) |

## 实时性优化建议

### 方案1: 订阅推送模式（推荐，限100只）

```python
# 对重点股票使用订阅模式
tq.subscribe_hq(['002830.SZ', '603618.SH'], callback=on_tick)
```

优点：
- 延迟 < 10ms
- 数据实时推送

缺点：
- 最多100只股票
- 需要保持连接

### 方案2: 混合模式

```python
# 重点股票：订阅推送（优先级1-2的连板股）
# 其他股票：5秒轮询
```

### 方案3: 缓存刷新 + 快照

```python
# 先刷新缓存
tq.refresh_cache()
# 再批量获取快照
```

## tqcenter 新增方法

### get_full_tick(stock_code, count=1)

获取全量Tick数据。

```python
result = tq.get_full_tick('002830.SZ')
# Returns: {
#     'ticks': [...],
#     'ErrorId': '0',
#     'source': 'L1_snapshot'
# }
```

### get_report_data(stock_code)

`get_market_snapshot` 的别名，符合官方文档命名。

### get_batch_market_snapshots(stock_list, max_workers=10)

批量获取快照（已添加）。

### get_auction_data(stock_list, max_workers=10)

获取解析后的竞价DataFrame（已添加）。

## 数据库表结构

### benchmark_results

性能测试数据存储。

```sql
CREATE TABLE benchmark_results (
    id INTEGER PRIMARY KEY,
    stock_code TEXT,
    method TEXT,           -- snapshot/subscription/full_tick
    timestamp TEXT,
    latency_ms REAL,       -- 延迟(毫秒)
    open REAL,
    now REAL,
    bid1 REAL, ask1 REAL,
    bid_vol1 INTEGER, ask_vol1 INTEGER,
    data_quality TEXT      -- full/partial/empty
);
```

## 调试流程

### Step 1: 连接测试

```bash
python auction_debug_suite.py --mode single --stock 002830.SZ
```

确认：
- 通达信连接成功
- 单股数据能正常获取

### Step 2: 批量测试

```bash
python auction_debug_suite.py --mode batch --pool dragon
```

确认：
- 198只股票能在10秒内完成采集
- 数据完整性

### Step 3: 性能基准

```bash
python auction_monitor_benchmark.py --stock 002830.SZ --duration 60
```

对比：
- snapshot 平均延迟
- tick 获取延迟
- 订阅推送延迟

### Step 4: 实时监控

```bash
python auction_monitor_simple.py --pool --duration 10
```

观察：
- 数据更新频率
- 买卖盘变化
- 高开幅度变化

## 故障排查

### 问题: 数据延迟过高 (>500ms)

**可能原因：**
1. 网络延迟
2. 通达信客户端负载高
3. 请求过于频繁

**解决方案：**
1. 使用订阅模式代替轮询
2. 减少同时监控的股票数量
3. 增加轮询间隔

### 问题: 数据缺失/为空

**可能原因：**
1. 股票代码格式错误
2. 该股票无交易
3. 通达信未下载盘后数据

**解决方案：**
1. 检查代码格式 (6位.后缀)
2. 确认股票在交易时间
3. 在通达信中下载数据

### 问题: 订阅模式无回调

**可能原因：**
1. 订阅数量超过100只
2. 回调函数格式错误
3. 通达信版本不支持

**解决方案：**
1. 减少订阅数量
2. 检查回调函数格式 `def callback(data_str)`
3. 确认TQ策略权限

## 通达信官方接口参考

文档：https://help.tdx.com.cn/quant/docs/markdown/mindoc-1h1525ci3mnkc/mindoc-1h1526nmnk5n4.html

关键方法：
- `get_market_snapshot` - 市场快照
- `get_full_tick` - 全量tick（新增）
- `subscribe_hq` - 订阅行情
- `refresh_cache` - 刷新缓存

## 后续优化方向

1. **WebSocket推送** - 如果通达信支持
2. **多线程采集** - 进一步优化批量采集
3. **数据缓存** - 本地缓存减少请求
4. **智能降频** - 非重点时段降低采集频率
