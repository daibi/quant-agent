# 业务场景层 (Scenarios)

本目录用于存放业务场景实现，可调用 `.agents/skills/` 中的基础能力。

## 目录结构

```
scenarios/
├── README.md           # 本文件
├── {scenario_name}/    # 具体场景文件夹
│   ├── README.md       # 场景说明文档
│   ├── scripts/        # 场景脚本
│   ├── config/         # 场景配置
│   └── data/           # 场景数据（可选）
```

## 使用方式

场景层脚本可通过以下方式调用基础能力：

```python
import sys
from pathlib import Path

# 添加基础层到路径
skill_path = Path(__file__).parent / '.agents' / 'skills' / '{skill_name}' / 'scripts'
sys.path.insert(0, str(skill_path))

from stock_snapshot_poller import StockSnapshotPoller
from tushare_client import TushareClient

# 使用基础能力
client = TushareClient()
poller = StockSnapshotPoller(tushare_pro=client.pro)
```

## 场景示例

- `morning_auction/` - 早盘竞价监控场景
- `limit_up_monitor/` - 涨停监控场景
- `sector_rotation/` - 板块轮动跟踪场景
- `after_market_analysis/` - 盘后分析场景
