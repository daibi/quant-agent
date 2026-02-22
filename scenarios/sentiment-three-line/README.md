# 情绪周期三线图 (Sentiment Three-Line)

基于 `.agents/skills/` 基础能力构建的情绪周期分析场景。

## 三线指标说明

| 线条 | 名称 | 公式 | 意义 |
|------|------|------|------|
| 红线 | 大盘系数 | 上涨家数 / 20 | 市场整体强弱 |
| 紫线 | 超短情绪 | 涨停数 + 新增百日新高(92%)/2 + 昨日涨停表现×10 | 短线接力情绪 |
| 绿线 | 亏钱效应 | 炸板率 + 2×(跌停数 + 大幅回撤) | 市场亏钱效应 |
| 灰线 | 上证指数 | - | 大盘走势参考（副坐标系） |

## 依赖的基础能力

```
.agents/skills/
├── _shared/                    # TushareClient
├── a-share-trade-calendar/     # 交易日历
├── a-share-daily-data/         # 日线数据
├── a-share-limit-up-down/      # 涨跌停数据
├── a-share-new-high/           # 百日新高计算
└── a-share-market-stats/       # 市场宽度、板块指数
```

## 使用方法

### 快速开始

```bash
cd scenarios/sentiment-three-line/scripts

# 自动模式：分析最近20个交易日
python run.py

# 分析最近30个交易日
python run.py --days 30

# 指定日期范围
python run.py --start 20260113 --end 20260130

# 使用现有数据（不更新日线数据）
python run.py --no-update

# 清除缓存，重新计算
python run.py --clear-cache

# 强制重新计算（忽略缓存）
python run.py --days 30 --force-recalc
```

### 缓存机制（三层数据获取）

本场景支持**三层数据获取机制**，最大化利用本地缓存，减少 API 调用：

**数据获取优先级**：

```
1. 三线缓存 (three_line_cache)
   └─ 已计算的原始数据点（上涨家数、涨停数等）
   
2. 日线数据缓存 (daily_data 表)
   └─ 基于 pct_chg 计算：上涨家数、涨停数、跌停数、大盘系数
   
3. Tushare API
   └─ 必须从 API 获取：炸板率、昨日涨停表现、上证指数、大幅回撤
```

**工作流程示例**：
```
[数据获取] 20250218
  来源: 日线数据缓存              ← 优先使用本地缓存！
  上涨: 731, 涨停: 56, 跌停: 58, 炸板率: 35.6%, 上证: 3324 (API)
```

**不同场景的数据来源**：

| 数据点 | 三线缓存 | limit_list_d 缓存 | 日线缓存 | API | 说明 |
|--------|---------|------------------|---------|-----|------|
| 上涨家数 | ✅ | ❌ | ✅ | ✅ | daily_data 本地计算 |
| 涨停数 | ✅ | ✅ | ❌ | ✅ | limit_list_d (U) |
| 跌停数 | ✅ | ✅ | ❌ | ✅ | limit_list_d (D) |
| 炸板率 | ✅ | ✅ | ❌ | ✅ | limit_list_d (Z) |
| 大盘系数 | ✅ | ❌ | ✅ | ✅ | 上涨家数/20 |
| 上证指数 | ✅ | ❌ | ❌ | ✅ | 需 API 获取 |
| 昨日涨停表现 | ✅ | ❌ | ❌ | ✅ | 需 883900 指数 |
| 大幅回撤 | ✅ | ❌ | ❌ | ✅ | 需 limit_list_d 接口 |
| 百日新高 | ✅ | ❌ | ❌ | ✅ | 需序列计算 |

**缓存层级说明**：

```
第一层: 三线缓存 (three_line_cache)
       └─ 已计算的最终指标（最优先）
       
第二层: 涨跌停缓存 (limit_list_cache)
       └─ limit_list_d 接口原始数据（U/D/Z 准确分类）
       
第三层: 日线缓存 (daily_data)
       └─ daily 接口数据（用于上涨家数、大盘系数）
       
第四层: Tushare API
       └─ 实时获取（兜底）
```

### 作为模块调用

```python
from three_line_calculator import ThreeLineCalculator
from three_line_cache import ThreeLineCacheManager
from _shared import TushareClient

client = TushareClient()

# 方式1: 直接计算（无缓存）
calc = ThreeLineCalculator(tushare_pro=client.pro)
df = calc.calculate_three_lines('20260101', '20260220')

# 方式2: 使用缓存管理器
from run import calculate_three_lines_with_cache
df = calculate_three_lines_with_cache('20260101', '20260220')
```

## 输出文件

- `output/three_line_*.xlsx` - Excel数据文件
- `output/three_line_separate_*.png` - 三线分开图
- `output/three_line_combined_*.png` - 三线合并图

## 与原版本的差异

| 项目 | 原版本 (skills/sentiment-monitor) | 新版本 (scenarios/sentiment-three-line) |
|------|----------------------------------|----------------------------------------|
| 架构 | 直接调用 src/ 模块 | 调用 .agents/skills/ 基础能力 |
| 复用性 | 低 | 高（基础能力可复用） |
| 职责 | 混合（数据获取+计算+展示） | 专注（仅场景组合） |
| 依赖 | 复杂 | 清晰（只依赖 skills） |
| 缓存 | 无 | 有（智能增量更新） |
| 绘图 | 无 | 有（分开图+合并图） |

## 性能对比

| 场景 | 原版本 | 新版本（无缓存） | 新版本（有缓存） |
|------|--------|-----------------|-----------------|
| 20个交易日首次 | ~30s | ~30s | ~30s |
| 20个交易日重复 | ~30s | ~30s | **~2s** |
| 扩展5个交易日 | ~10s | ~10s | **~3s** |

## 迁移说明

原 `skills/sentiment-monitor/` 将逐步迁移到本场景，并添加可视化功能。

## 文件结构

```
scenarios/sentiment-three-line/
├── scripts/
│   ├── run.py                    # 主入口（支持缓存）
│   ├── three_line_calculator.py  # 三线计算器
│   ├── three_line_plotter.py     # 图表绘制
│   └── three_line_cache.py       # 缓存管理器
├── output/                       # 输出目录
└── README.md
```
