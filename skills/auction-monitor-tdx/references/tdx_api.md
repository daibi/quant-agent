# 通达信 TdxQuant API 参考

## 前置准备

### 1. 环境要求

- 通达信金融终端/专业研究版（支持TQ策略）
- Python 3.7-3.13
- 通达信账号（需开通TQ策略权限）

### 2. 路径配置

```python
import sys
sys.path.insert(0, r'E:\tdx_test\PYPlugins\user')
from tqcenter import tq
```

## 核心API函数

### 初始化

```python
tq.initialize(__file__)
```

**注意**: 必须在通达信客户端启动并登录后调用

---

### 行情数据

#### get_market_snapshot - 市场快照

获取股票实时行情快照。

```python
snapshot = tq.get_market_snapshot(stock_code='000001.SZ')
```

**参数**:
- `stock_code`: 股票代码（如 '000001.SZ'）

**返回**: 字典格式快照数据

#### get_market_data - K线数据

获取历史或实时K线数据。

```python
df = tq.get_market_data(
    field_list=['Open', 'High', 'Low', 'Close', 'Volume'],
    stock_list=['000001.SZ'],
    start_time='20260204',
    end_time='20260204',
    period='1m',           # 1d=日线, 1m=1分钟, 5m=5分钟
    dividend_type='none',  # none=不复权, front=前复权, back=后复权
    fill_data=False
)
```

**参数**:
- `field_list`: 字段列表，可选 ['Open','High','Low','Close','Volume','Amount',...]
- `stock_list`: 股票代码列表
- `start_time`: 开始日期 'YYYYMMDD'
- `end_time`: 结束日期 'YYYYMMDD'
- `period`: 周期 '1d'/'1w'/'1m'/'5m'/'15m'/'30m'/'60m'
- `dividend_type`: 复权类型
- `fill_data`: 是否填充缺失数据

**注意**: 获取K线数据会触发客户端刷新，可能耗时较长

#### subscribe_hq - 订阅行情

订阅股票实时行情更新（推送模式）。

```python
def callback(data_str):
    import json
    data = json.loads(data_str)
    print(f"更新: {data.get('Code')}")

tq.subscribe_hq(
    stock_list=['000001.SZ', '600000.SH'],
    callback=callback
)
```

**限制**: 最多订阅100只股票

#### unsubscribe_hq - 取消订阅

```python
tq.unsubscribe_hq(stock_list=['000001.SZ'])
```

---

### 股票列表

#### get_stock_list - 获取股票列表

```python
# 全部A股
stocks = tq.get_stock_list('5')

# 上证指数成份股
stocks = tq.get_stock_list('6')

# 创业板
stocks = tq.get_stock_list('51')

# 科创板
stocks = tq.get_stock_list('52')
```

**类型代码**:
- `0`: 自选股
- `1`: 持仓股
- `5`: 所有A股
- `6`: 上证指数成份股
- `7`: 上证主板
- `8`: 深证主板
- `9`: 重点指数
- `10`: 所有板块指数
- `11`: 缺省行业板块
- `12`: 概念板块
- `13`: 风格板块
- `14`: 地区板块
- `21`: 含H股
- `22`: 含可转债
- `23`: 沪深300
- `24`: 中证500
- `25`: 中证1000
- `51`: 创业板
- `52`: 科创板
- `53`: 北交所

#### get_stock_list_in_sector - 板块成分股

```python
# 通过板块名称
stocks = tq.get_stock_list_in_sector('通达信88')

# 通过板块代码
stocks = tq.get_stock_list_in_sector('880880.SH')
```

#### get_sector_list - 获取板块列表

```python
sectors = tq.get_sector_list()
```

#### get_user_sector - 获取用户自定义板块

```python
user_sectors = tq.get_user_sector()
```

---

### 数据工具

#### price_df - 价格数据转宽表

```python
df_wide = tq.price_df(df, 'Close', column_names=stock_list)
```

#### refresh_cache - 刷新行情缓存

```python
tq.refresh_cache()
```

刷新后5分钟内获取最新数据不会触发客户端刷新。

#### refresh_kline - 缓存历史K线

```python
tq.refresh_kline(stock_list=['000001.SZ'], period='1d')
```

---

### 财务数据

#### get_stock_info - 基础财务数据

```python
info = tq.get_stock_info(stock_code='000001.SZ', field_list=[])
```

#### get_financial_data - 专业财务数据

```python
fd = tq.get_financial_data(
    stock_list=['000001.SZ'],
    field_list=['Fn193', 'Fn194'],
    start_time='20250101',
    end_time='',
    report_type='announce_time'  # report_time/announce_time
)
```

---

### 交互功能

#### send_message - 发送消息到客户端

```python
tq.send_message("策略启动成功 | 当前时间: 09:30")
```

#### send_user_block - 添加到自选股

```python
# 添加到临时条件股
tq.send_user_block(
    block_code='',
    stocks=["600000.SH", "000001.SZ"],
    show=True
)

# 添加到自定义板块
tq.send_user_block(
    block_code='CSBK',
    stocks=["600000.SH"]
)
```

#### create_sector - 创建自定义板块

```python
tq.create_sector(block_code='TEST', block_name='测试板块')
```

#### delete_sector - 删除自定义板块

```python
tq.delete_sector(block_code='TEST')
```

---

### 连接管理

#### close - 关闭连接

```python
tq.close()
```

在策略退出前调用，确保资源释放。

---

## 数据单位说明

| 数据类型 | 单位 |
|---------|------|
| 开高低收 | 元 |
| 成交量 | 手（1手=100股）|
| 成交额 | 万元 |
| 股本 | 万股 |
| 市值 | 万元 |

---

## 股票代码格式

必须使用标准格式：`6位代码.后缀`

| 市场 | 示例 |
|-----|------|
| 上海 | 600000.SH |
| 深圳主板 | 000001.SZ |
| 创业板 | 300001.SZ |
| 科创板 | 688001.SH |
| 北交所 | 430001.BJ |

---

## 竞价时段数据获取策略

### 9:15-9:25 竞价时段

```python
# 方法1：轮询模式（推荐）
while True:
    for stock in stock_list:
        snapshot = tq.get_market_snapshot(stock)
        # 处理数据
    time.sleep(10)  # 10秒间隔

# 方法2：订阅模式（实时推送）
def on_update(data_str):
    data = json.loads(data_str)
    snapshot = tq.get_market_snapshot(data['Code'])
    # 处理数据

tq.subscribe_hq(stock_list, callback=on_update)
```

### 9:25 竞价结束

```python
# 获取最终竞价K线
df = tq.get_market_data(
    stock_list=['000001.SZ'],
    start_time='20260204',
    end_time='20260204',
    period='1m'
)
# 9:25的1分钟K线即为竞价结果
```

---

## 常见问题

### Q: 初始化失败
A: 检查：
1. 通达信客户端是否已启动
2. 是否已登录账号
3. 账号是否有TQ策略权限

### Q: 获取数据为空
A: 检查：
1. 股票代码格式是否正确
2. 对于历史K线，是否已下载盘后数据

### Q: 客户端卡顿
A: 建议：
1. 减少单次请求股票数量
2. 使用refresh_cache缓存数据
3. 使用订阅模式代替轮询

### Q: 订阅不触发回调
A: 检查：
1. 订阅数量是否超过100只
2. 回调函数是否正确处理异常
