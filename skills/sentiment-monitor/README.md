# 情绪周期监控 (Sentiment Monitor)

情绪周期三线图分析工具，用于监控市场情绪变化。

## 功能

- **大盘系数** (红线): 上涨家数 / 20
- **超短情绪** (紫线): 涨停数 + 新增百日新高/2 + 昨日涨停表现×10
- **亏钱效应** (绿线): 炸板率 + 2×(跌停数 + 大幅回撤)

## 输出文件

所有输出都保存在项目根目录的 `output/` 文件夹下：

- `three_line_*.png` - 三线分开图
- `three_line_combined_*.png` - 三线合并图
- `three_line_*.xlsx` - Excel数据文件

## 使用方法

### 方式1: 使用 Skill 脚本 (推荐)

```bash
cd skills/sentiment-monitor/scripts
python run_sentiment_monitor.py
```

### 方式2: 使用根目录脚本

```bash
cd quant-agent
python run_three_line_chart.py
```

## 命令行参数

```bash
python run_sentiment_monitor.py --days 30                 # 分析最近30个交易日
python run_sentiment_monitor.py --no-update               # 不更新数据，使用现有数据
python run_sentiment_monitor.py --start 20260113 --end 20260130  # 指定日期范围
```

## 依赖

- Tushare API Token (配置在 .env 文件中)
- daily_data.db (日线数据)
- trade_calendar.db (交易日历)
