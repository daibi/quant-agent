---
name: auction-monitor-tdx
description: 基于通达信本地客户端的A股开盘竞价实时监控系统。通过调用通达信PYPlugins API，在通达信软件运行时获取实时行情、市场快照、K线数据，实现竞价时段的数据采集、指标计算和异常检测。Use when user needs to monitor pre-market auction data through 通达信(TDX) terminal, analyze bidding trends using local TDX data, or build auction-based trading signals with real-time data from TDX client.
---

# Auction Monitor TDX - 通达信竞价监控

基于通达信金融终端本地API的竞价监控系统，提供更稳定、更低延迟的数据获取能力。

## 前置要求

1. **通达信客户端**: 必须安装并启动支持TQ策略的通达信金融终端或专业研究版
2. **Python环境**: 3.7-3.13（建议使用与通达信PYPlugins相同版本）
3. **TQ权限**: 通达信账号需要开通TQ策略功能

## 核心优势

| 特性 | Tushare方案 | 通达信方案 |
|-----|------------|-----------|
| 数据源 | 新浪爬虫 | 交易所直连 |
| 延迟 | 1-3秒 | 毫秒级 |
| 稳定性 | 可能限流 | 官方API稳定 |
| 数据精度 | 基础五档 | 可能支持Level2 |
| 实时订阅 | 轮询 | 推送 |

## 快速开始

### 1. 环境配置

```python
# 确保通达信路径在系统PATH中，或在脚本中指定
import sys
sys.path.insert(0, r'E:\tdx_test\PYPlugins\user')

from tqcenter import tq
```

### 2. 启动监控

```python
# 方法1：使用昨日涨停股作为股票池
python scripts/auction_collector_tdx.py --pool limit_up

# 方法2：使用自定义股票列表
python scripts/auction_collector_tdx.py --stocks "000001.SZ,000002.SZ,600000.SH"

# 方法3：指定通达信板块
python scripts/auction_collector_tdx.py --sector "通达信88"
```

### 3. 实时监控面板

```python
python scripts/auction_dashboard_tdx.py --refresh 5
```

## 核心API功能

### 初始化连接

```python
from tqcenter import tq

# 初始化（必须在通达信客户端运行后调用）
tq.initialize(__file__)
```

### 获取市场快照（实时数据）

```python
# 获取单只股票实时快照
snapshot = tq.get_market_snapshot(stock_code='000001.SZ')
print(snapshot)
```

### 获取K线数据

```python
# 获取1分钟K线（包含竞价时段）
df = tq.get_market_data(
    field_list=['Open', 'High', 'Low', 'Close', 'Volume'],
    stock_list=['000001.SZ'],
    start_time='20260204',
    end_time='20260204',
    period='1m',  # 1分钟线
    dividend_type='none'
)
```

### 订阅实时更新

```python
def on_data_update(data_str):
    import json
    data = json.loads(data_str)
    print(f"股票更新: {data.get('Code')}")
    # 获取最新快照
    snapshot = tq.get_market_snapshot(data.get('Code'))
    print(snapshot)

# 订阅股票更新（最多100只）
tq.subscribe_hq(stock_list=['000001.SZ', '600000.SH'], callback=on_data_update)
```

### 获取股票列表

```python
# 获取全部A股
all_stocks = tq.get_stock_list('5')

# 获取板块成分股
sector_stocks = tq.get_stock_list_in_sector('通达信88')

# 获取用户自定义板块
user_sectors = tq.get_user_sector()
```

## 竞价时段策略

| 时段 | 频率 | 操作建议 |
|-----|------|---------|
| 9:15-9:20 | 30秒/次 | 使用 get_market_snapshot 采集 |
| 9:20-9:25 | 10秒/次 | 使用 subscribe_hq 实时订阅 |
| 9:25:00 | 快照 | 保存最终竞价结果 |

## 文件说明

| 文件 | 用途 |
|-----|------|
| `scripts/auction_collector_tdx.py` | 数据采集主程序 |
| `scripts/auction_analyzer_tdx.py` | 数据分析模块 |
| `scripts/auction_dashboard_tdx.py` | 实时监控面板 |
| `references/tdx_api.md` | 通达信API完整文档 |
| `references/schema.md` | 数据库表结构 |

## 依赖安装

```bash
pip install pandas numpy colorama tabulate
```

注意：`tqcenter` 模块由通达信提供，位于 `PYPlugins/user` 目录下，不需要pip安装。

## 使用示例

### 示例1：基础监控

```python
from scripts.auction_collector_tdx import AuctionCollectorTdx

collector = AuctionCollectorTdx(tdx_path=r'E:\tdx_test\PYPlugins\user')
collector.set_stock_pool_source('limit_up')
collector.start_monitoring(duration_minutes=10)
```

### 示例2：使用通达信板块

```python
from scripts.auction_collector_tdx import AuctionCollectorTdx

collector = AuctionCollectorTdx()
# 使用通达信"通达信88"板块作为股票池
stocks = collector.get_tdx_sector_stocks('通达信88')
collector.set_stock_pool(stocks, '通达信88')
collector.start_monitoring()
```

### 示例3：实时订阅模式

```python
from scripts.auction_collector_tdx import AuctionCollectorTdx

def on_auction_update(stock_data):
    if stock_data['bid_ask_ratio'] > 3:
        print(f"强势竞价: {stock_data['name']}")

collector = AuctionCollectorTdx()
collector.set_stock_pool(['000001.SZ', '600000.SH'])
collector.start_subscription_mode(on_auction_update)
```

## 注意事项

1. **必须先启动通达信客户端**: 调用 `tq.initialize()` 前确保通达信已登录
2. **客户端会触发刷新**: 部分API（如get_market_data）会触发客户端刷新数据，耗时较长
3. **订阅限制**: 最多订阅100只股票实时更新
4. **数据单位**: 
   - 开高低收：元
   - 成交量：手
   - 成交额：万元

## 故障排查

### 问题1：导入tqcenter失败
```python
import sys
sys.path.insert(0, r'E:\tdx_test\PYPlugins\user')
from tqcenter import tq
```

### 问题2：初始化失败
- 检查通达信客户端是否已启动
- 检查是否已登录账号
- 检查账号是否有TQ策略权限

### 问题3：获取数据为空
- 检查股票代码格式（必须是6位+后缀，如000001.SZ）
- 检查是否已下载盘后数据（对于历史K线）
- 检查网络连接

### 问题4：客户端卡顿
- 减少单次请求的股票数量
- 降低采集频率
- 使用订阅模式代替轮询

## 参考链接

- [通达信量化帮助文档](https://help.tdx.com.cn/quant/)
