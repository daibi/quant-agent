# 服务器初始化清单

## 前置条件

- [ ] Python 3.10+ 已安装
- [ ] pip 可用
- [ ] Tushare Pro Token 已获取
- [ ] 足够的磁盘空间 (建议 5GB+)

## 初始化步骤

### 1. 代码克隆

```bash
git clone <repository-url> quant-agent
cd quant-agent
```

### 2. 环境配置

```bash
# 复制环境变量模板
cp .env.example .env

# 编辑 .env 填入Token
# TUSHARE_TOKEN=你的Token
```

- [ ] `.env` 文件已创建
- [ ] `TUSHARE_TOKEN` 已配置

### 3. 依赖安装

```bash
pip install -r requirements.txt
```

- [ ] pandas
- [ ] numpy
- [ ] tushare
- [ ] matplotlib
- [ ] seaborn
- [ ] openpyxl
- [ ] requests

### 4. 运行初始化脚本

```bash
# 标准初始化 (推荐)
python init_server.py
```

- [ ] 数据库表结构已创建
- [ ] 交易日历已更新
- [ ] 同花顺板块数据已获取
- [ ] 历史日线数据已获取 (30天)
- [ ] 三线数据缓存已预热

### 5. 验证测试

```bash
# 测试API连接
python -c "from src.api.tushare_client import TushareClient; c=TushareClient(); print('API OK')"

# 测试数据库
python -c "import sqlite3; conn=sqlite3.connect('data/daily_data.db'); print('DB OK')"

# 测试完整流程
python run_three_line_chart.py --days 5
```

- [ ] API 连接正常
- [ ] 数据库连接正常
- [ ] 图表生成成功

## 数据表结构

初始化后会创建以下表：

| 表名 | 用途 | 数据来源 |
|------|------|----------|
| `daily_data` | 股票日线数据 | Tushare API |
| `trade_cal` | 交易日历 | Tushare API |
| `limit_list_cache` | 涨跌停列表缓存 | Tushare API |
| `ths_sector_indices` | 同花顺板块列表 | Tushare API |
| `ths_sector_members` | 板块成分股 | Tushare API |
| `three_line_cache` | 三线数据缓存 | 计算生成 |
| `daily_data_meta` | 数据元信息 | 自动生成 |
| `three_line_cache_meta` | 缓存元信息 | 自动生成 |

## 故障排查

### 问题1: Token无效

**现象**: `init_server.py` 报错，提示Tushare API错误

**解决**: 
1. 检查 `.env` 文件中的 Token 是否正确
2. 访问 Tushare 官网确认 Token 状态
3. 测试: `python -c "import tushare as ts; ts.pro_api('你的Token').trade_cal()"`

### 问题2: 数据库权限错误

**现象**: `sqlite3.OperationalError: unable to open database file`

**解决**:
1. 检查 `data/` 目录是否存在: `mkdir -p data`
2. 检查磁盘空间: `df -h`
3. 检查文件权限: `chmod 755 data/`

### 问题3: 内存不足

**现象**: 获取历史数据时进程被杀死

**解决**:
1. 使用快速模式: `python init_server.py --quick`
2. 减少历史天数: `python init_server.py --days 10`
3. 增加服务器内存或交换空间

### 问题4: 中文乱码

**现象**: 终端显示乱码

**解决**:
1. Windows: 使用 PowerShell 而非 CMD
2. Linux/macOS: 设置 UTF-8 编码 `export LANG=en_US.UTF-8`

## 初始化后维护

### 定期更新 (建议每周)

```bash
# 更新交易日历
python -c "from src.data.trade_calendar import TradeCalendarManager; TradeCalendarManager().update_database()"

# 更新日线数据 (会自动增量更新)
python run_three_line_chart.py --days 60
```

### 清理缓存 (如需要)

```bash
# 清理三线缓存重新计算
python scenarios/sentiment-three-line/scripts/run.py --clear-cache

# 或直接删除缓存表
sqlite3 data/daily_data.db "DELETE FROM three_line_cache;"
```

---

**完成时间**: _______________

**操作人**: _______________
