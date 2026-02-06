# Auction Monitor 数据库表结构

数据库文件: `data/auction_data.db`

---

## 表结构概览

| 表名 | 用途 | 数据量预估 |
|-----|------|-----------|
| `auction_tick` | 原始tick数据 | ~1000条/分钟 |
| `auction_summary` | 每分钟汇总 | ~1000条/分钟 |
| `auction_alerts` | 异常提醒 | ~50条/天 |
| `stock_pool` | 监控股票池 | ~1000条 |

---

## 1. auction_tick - 原始Tick数据表

存储从 Tushare realtime_quote 接口获取的原始盘口数据。

### 字段说明

| 字段名 | 类型 | 说明 |
|-------|------|------|
| `id` | INTEGER | 主键，自增 |
| `ts_code` | TEXT | 股票代码（如 000001.SZ） |
| `name` | TEXT | 股票名称 |
| `trade_date` | TEXT | 交易日期（YYYYMMDD） |
| `trade_time` | TEXT | 采集时间（HH:MM:SS） |
| `open` | REAL | 开盘价 |
| `pre_close` | REAL | 昨收价 |
| `price` | REAL | 当前价 |
| `high` | REAL | 当日最高价 |
| `low` | REAL | 当日最低价 |
| `bid` | REAL | 竞买价（买一价） |
| `ask` | REAL | 竞卖价（卖一价） |
| `volume` | INTEGER | 成交量（股） |
| `amount` | REAL | 成交金额（元） |
| `b1_v` ~ `b5_v` | INTEGER | 买一至买五量（手） |
| `b1_p` ~ `b5_p` | REAL | 买一至买五价（元） |
| `a1_v` ~ `a5_v` | INTEGER | 卖一至卖五量（手） |
| `a1_p` ~ `a5_p` | REAL | 卖一至卖五价（元） |
| `created_at` | TIMESTAMP | 入库时间 |

### 建表SQL

```sql
CREATE TABLE auction_tick (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_code TEXT NOT NULL,
    name TEXT,
    trade_date TEXT NOT NULL,
    trade_time TEXT NOT NULL,
    open REAL,
    pre_close REAL,
    price REAL,
    high REAL,
    low REAL,
    bid REAL,
    ask REAL,
    volume INTEGER,
    amount REAL,
    b1_v INTEGER, b1_p REAL,
    b2_v INTEGER, b2_p REAL,
    b3_v INTEGER, b3_p REAL,
    b4_v INTEGER, b4_p REAL,
    b5_v INTEGER, b5_p REAL,
    a1_v INTEGER, a1_p REAL,
    a2_v INTEGER, a2_p REAL,
    a3_v INTEGER, a3_p REAL,
    a4_v INTEGER, a4_p REAL,
    a5_v INTEGER, a5_p REAL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_auction_tick_ts_date ON auction_tick(ts_code, trade_date);
```

---

## 2. auction_summary - 竞价汇总表

存储每分钟计算的核心竞价指标。

### 字段说明

| 字段名 | 类型 | 说明 | 计算公式 |
|-------|------|------|---------|
| `id` | INTEGER | 主键，自增 | - |
| `ts_code` | TEXT | 股票代码 | - |
| `name` | TEXT | 股票名称 | - |
| `trade_date` | TEXT | 交易日期 | - |
| `trade_time` | TEXT | 时间戳 | - |
| `open` | REAL | 开盘价 | - |
| `pre_close` | REAL | 昨收价 | - |
| `current_price` | REAL | 当前价格 | - |
| `auction_amount` | REAL | 竞价金额 | `amount` |
| `bid_volume` | INTEGER | 买盘总量 | `b1_v + b2_v + b3_v + b4_v + b5_v` |
| `ask_volume` | INTEGER | 卖盘总量 | `a1_v + a2_v + a3_v + a4_v + a5_v` |
| `bid_ask_ratio` | REAL | 买/卖比 | `bid_volume / ask_volume` |
| `price_drift` | REAL | 价格漂移% | `(current_price - open) / open * 100` |
| `volume_ratio` | REAL | 量比 | `当前量 / 前5日均量` |
| `created_at` | TIMESTAMP | 入库时间 | - |

### 建表SQL

```sql
CREATE TABLE auction_summary (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_code TEXT NOT NULL,
    name TEXT,
    trade_date TEXT NOT NULL,
    trade_time TEXT NOT NULL,
    open REAL,
    pre_close REAL,
    current_price REAL,
    auction_amount REAL,
    bid_volume INTEGER,
    ask_volume INTEGER,
    bid_ask_ratio REAL,
    price_drift REAL,
    volume_ratio REAL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_auction_summary_ts_date ON auction_summary(ts_code, trade_date);
```

---

## 3. auction_alerts - 异常提醒表

存储竞价期间触发的异常提醒。

### 字段说明

| 字段名 | 类型 | 说明 |
|-------|------|------|
| `id` | INTEGER | 主键，自增 |
| `ts_code` | TEXT | 股票代码 |
| `name` | TEXT | 股票名称 |
| `trade_date` | TEXT | 交易日期 |
| `alert_time` | TEXT | 提醒时间 |
| `alert_type` | TEXT | 提醒类型 |
| `alert_msg` | TEXT | 提醒内容 |
| `metrics` | TEXT | 相关指标（JSON格式） |
| `created_at` | TIMESTAMP | 入库时间 |

### 提醒类型

| 类型 | 说明 | 触发条件 |
|-----|------|---------|
| `price_surge` | 价格异动 | 价格漂移 > 5% 且 金额 > 3000万 |
| `strong_bid` | 强势竞价 | 买/卖比 > 3 且 金额 > 1000万 |
| `price_drop` | 竞价下跌 | 价格漂移 < -5% 且 金额 > 1000万 |

### 建表SQL

```sql
CREATE TABLE auction_alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_code TEXT NOT NULL,
    name TEXT,
    trade_date TEXT NOT NULL,
    alert_time TEXT NOT NULL,
    alert_type TEXT NOT NULL,
    alert_msg TEXT,
    metrics TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

---

## 4. stock_pool - 监控股票池表

存储要监控的股票列表。

### 字段说明

| 字段名 | 类型 | 说明 |
|-------|------|------|
| `id` | INTEGER | 主键，自增 |
| `ts_code` | TEXT | 股票代码（唯一） |
| `name` | TEXT | 股票名称 |
| `pool_type` | TEXT | 池子类型 |
| `add_date` | TEXT | 添加日期 |
| `reason` | TEXT | 添加原因 |
| `created_at` | TIMESTAMP | 入库时间 |

### 池子类型

| 类型 | 说明 |
|-----|------|
| `limit_up` | 昨日涨停股 |
| `hot` | 热门股 |
| `custom` | 自定义 |
| `file` | 从文件加载 |

### 建表SQL

```sql
CREATE TABLE stock_pool (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_code TEXT NOT NULL UNIQUE,
    name TEXT,
    pool_type TEXT,
    add_date TEXT,
    reason TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

---

## 常用查询示例

### 查询某日的竞价金额TOP10

```sql
SELECT ts_code, name, auction_amount, bid_ask_ratio, price_drift
FROM auction_summary
WHERE trade_date = '20260204'
AND trade_time = (
    SELECT MAX(trade_time) FROM auction_summary 
    WHERE trade_date = '20260204'
)
ORDER BY auction_amount DESC
LIMIT 10;
```

### 查询某股票的竞价走势

```sql
SELECT trade_time, current_price, auction_amount, bid_ask_ratio, price_drift
FROM auction_summary
WHERE trade_date = '20260204' AND ts_code = '000001.SZ'
ORDER BY trade_time;
```

### 查询强势竞价股票

```sql
SELECT ts_code, name, auction_amount, bid_ask_ratio, price_drift
FROM auction_summary
WHERE trade_date = '20260204'
AND auction_amount > 10000000
AND bid_ask_ratio > 2
AND price_drift > 2
ORDER BY bid_ask_ratio DESC;
```

### 统计某日提醒类型

```sql
SELECT alert_type, COUNT(*) as count
FROM auction_alerts
WHERE trade_date = '20260204'
GROUP BY alert_type;
```

---

## 数据保留策略

| 表名 | 建议保留 | 清理策略 |
|-----|---------|---------|
| `auction_tick` | 7天 | 按日期清理 |
| `auction_summary` | 30天 | 按日期清理 |
| `auction_alerts` | 90天 | 按日期清理 |
| `stock_pool` | 永久 | 手动维护 |

### 清理脚本

```sql
-- 清理7天前的tick数据
DELETE FROM auction_tick 
WHERE trade_date < DATE('now', '-7 days');

-- 清理30天前的汇总数据
DELETE FROM auction_summary 
WHERE trade_date < DATE('now', '-30 days');

-- 清理90天前的提醒
DELETE FROM auction_alerts 
WHERE trade_date < DATE('now', '-90 days');
```
