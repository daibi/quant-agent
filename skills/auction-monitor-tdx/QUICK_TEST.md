# 通达信竞价监控快速测试指南

## 当前时间: 2026-02-05 09:24

---

## 快速开始

### 1. 测试单股数据获取 (30秒)

```bash
cd E:\quant-agent\skills\auction-monitor-tdx\scripts
python auction_debug_suite.py --stock 002830.SZ --mode single
```

预期输出:
```
[测试1] 单股快照获取 - 002830.SZ
  状态: ✓ 成功
  延迟: 120.5ms
  当前: 32.50
  
[测试2] 全量Tick获取 - 002830.SZ
  状态: ✓ 成功
  数据源: L1_snapshot
```

### 2. 批量测试198只龙头股 (1分钟)

```bash
python auction_debug_suite.py --mode batch --pool dragon
```

预期输出:
```
[测试3] 批量竞价数据获取
  股票数: 198
  状态: ✓ 成功
  耗时: 5.92s
  成功获取: 198/198 只股票
```

### 3. 性能基准测试 (2分钟)

```bash
python auction_monitor_benchmark.py --stock 002830.SZ --duration 60
```

对比三种方式的延迟:
- Snapshot: ~120ms
- Full Tick: ~120ms  
- Subscription: <10ms

### 4. 实时竞价监控 (直到09:25)

```bash
python auction_monitor_simple.py --pool --duration 1
```

5秒采集一次，显示买一卖一。

---

## 关键指标说明

| 指标 | 说明 | 正常范围 |
|------|------|----------|
| 延迟 | 请求到返回的时间 | <200ms |
| 买/卖比 | 买盘量/卖盘量 | >2 强势 |
| 高开幅度 | (现价-昨收)/昨收 | 3-9% 关注 |

---

## 如果测试失败

### 检查1: 通达信是否运行

```python
from tqcenter import tq
tq.initialize(__file__)
```

如果报错，启动通达信客户端。

### 检查2: 股票代码格式

正确: `002830.SZ`
错误: `002830` 或 `sz002830`

### 检查3: 网络连接

确保通达信能正常获取行情。

---

## 测试下一步

1. ✓ 单股测试通过 → 批量测试
2. ✓ 批量测试通过 → 实时监控
3. ✓ 实时监控正常 → 启动完整监控

启动完整监控:
```bash
python auction_collector_tdx_v2.py --pool dragon --interval 5
```
