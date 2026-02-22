#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
服务器初始化脚本

在新服务器上克隆代码后，运行此脚本完成数据初始化。

初始化内容:
1. 环境检查 (.env文件、Python依赖)
2. 数据库表结构创建
3. 基础数据获取 (交易日历、股票列表、同花顺板块)
4. 历史日线数据预热 (最近N天)

使用方法:
    python init_server.py                    # 交互式初始化
    python init_server.py --quick            # 快速初始化 (仅基础数据)
    python init_server.py --full             # 完整初始化 (包含90天历史数据)
    python init_server.py --days 180         # 指定历史数据天数

作者: Kimi Code CLI
"""

import sys
import os
import argparse
import sqlite3
from pathlib import Path
from datetime import datetime, timedelta

# 项目根目录
PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT / 'src'))

# 添加agents skills到路径
SKILLS_PATH = PROJECT_ROOT / '.agents' / 'skills'
sys.path.insert(0, str(SKILLS_PATH / '_shared'))
sys.path.insert(0, str(SKILLS_PATH / 'a-share-trade-calendar' / 'scripts'))
sys.path.insert(0, str(SKILLS_PATH / 'a-share-daily-data' / 'scripts'))
sys.path.insert(0, str(SKILLS_PATH / 'a-share-limit-up-down' / 'scripts'))
sys.path.insert(0, str(SKILLS_PATH / 'ths-sector-manager' / 'scripts'))
sys.path.insert(0, str(PROJECT_ROOT / 'scenarios' / 'sentiment-three-line' / 'scripts'))


def print_header(title: str):
    """打印标题"""
    print("\n" + "=" * 70)
    print(f"  {title}")
    print("=" * 70)


def print_step(step: int, total: int, message: str):
    """打印步骤"""
    print(f"\n[{step}/{total}] {message}")


def check_env():
    """检查环境配置"""
    env_file = PROJECT_ROOT / '.env'
    env_example = PROJECT_ROOT / '.env.example'
    
    if not env_file.exists():
        print("  ⚠️  .env 文件不存在")
        if env_example.exists():
            print(f"  📄 已创建模板文件，请编辑 .env 填入你的 Tushare Token")
            with open(env_example, 'r', encoding='utf-8') as f:
                content = f.read()
            with open(env_file, 'w', encoding='utf-8') as f:
                f.write(content)
        return False
    
    # 检查是否配置了Token
    with open(env_file, 'r', encoding='utf-8') as f:
        content = f.read()
    
    if 'TUSHARE_TOKEN=' not in content or 'your_token' in content.lower() or '${YOUR' in content:
        print("  ⚠️  .env 文件中 TUSHARE_TOKEN 未配置")
        return False
    
    # 加载环境变量
    for line in content.split('\n'):
        line = line.strip()
        if line and not line.startswith('#') and '=' in line:
            key, value = line.split('=', 1)
            os.environ[key] = value
    
    print("  ✅ .env 文件已配置")
    return True


def check_python_deps():
    """检查Python依赖"""
    required_packages = [
        'pandas',
        'numpy', 
        'requests',
        'matplotlib',
        'seaborn',
        'openpyxl',
        'tushare'
    ]
    
    missing = []
    for package in required_packages:
        try:
            __import__(package)
        except ImportError:
            missing.append(package)
    
    if missing:
        print(f"  ⚠️  缺少依赖包: {', '.join(missing)}")
        print(f"  💡 请运行: pip install -r requirements.txt")
        return False
    
    print("  ✅ Python依赖包已安装")
    return True


def init_database_tables():
    """初始化数据库表结构"""
    db_path = PROJECT_ROOT / 'data' / 'daily_data.db'
    db_path.parent.mkdir(exist_ok=True)
    
    print(f"  📁 数据库路径: {db_path}")
    
    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()
        
        # 1. 日线数据表 (daily_data)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS daily_data (
                ts_code TEXT NOT NULL,
                trade_date TEXT NOT NULL,
                open REAL,
                high REAL,
                low REAL,
                close REAL,
                pre_close REAL,
                change REAL,
                pct_chg REAL,
                vol REAL,
                amount REAL,
                PRIMARY KEY (ts_code, trade_date)
            )
        """)
        
        # 2. 日线数据元信息表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS daily_data_meta (
                ts_code TEXT PRIMARY KEY,
                first_date TEXT,
                last_date TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # 3. 交易日历表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS trade_cal (
                exchange TEXT NOT NULL,
                cal_date TEXT NOT NULL,
                is_open INTEGER NOT NULL,
                pretrade_date TEXT,
                PRIMARY KEY (exchange, cal_date)
            )
        """)
        
        # 4. 涨跌停列表缓存表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS limit_list_cache (
                ts_code TEXT NOT NULL,
                trade_date TEXT NOT NULL,
                industry TEXT,
                name TEXT,
                close REAL,
                pct_chg REAL,
                amount REAL,
                limit_amount REAL,
                float_mv REAL,
                total_mv REAL,
                turnover_ratio REAL,
                fd_amount REAL,
                first_time TEXT,
                last_time TEXT,
                open_times INTEGER,
                up_stat TEXT,
                limit_times INTEGER,
                limit_type TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (ts_code, trade_date)
            )
        """)
        
        # 5. 同花顺板块指数表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS ths_sector_indices (
                ts_code TEXT PRIMARY KEY,
                name TEXT,
                count INTEGER,
                exchange TEXT,
                type TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # 6. 同花顺板块成分股表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS ths_sector_members (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sector_code TEXT,
                con_code TEXT,
                con_name TEXT,
                in_date TEXT,
                out_date TEXT,
                is_new INTEGER,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(sector_code, con_code)
            )
        """)
        
        # 7. 三线数据缓存表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS three_line_cache (
                trade_date TEXT PRIMARY KEY,
                major_coefficient REAL,
                short_term_sentiment REAL,
                loss_effect REAL,
                up_count INTEGER,
                limit_up INTEGER,
                new_highs INTEGER,
                yest_limit_perf REAL,
                broken_rate REAL,
                limit_down INTEGER,
                big_pullback REAL,
                sh_close REAL,
                sh_open REAL,
                sh_high REAL,
                sh_low REAL,
                sh_pct_change REAL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # 8. 三线缓存元信息表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS three_line_cache_meta (
                key TEXT PRIMARY KEY,
                value TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        conn.commit()
    
    print("  ✅ 数据库表结构已创建")
    return True


def init_trade_calendar():
    """初始化交易日历"""
    from tushare_client import TushareClient
    from trade_calendar_manager import TradeCalendarManager
    
    client = TushareClient()
    cal = TradeCalendarManager(tushare_pro=client.pro)
    
    # 获取最近1年到未来3个月的交易日历
    today = datetime.now()
    start = (today - timedelta(days=365)).strftime('%Y%m%d')
    end = (today + timedelta(days=90)).strftime('%Y%m%d')
    
    print(f"  📅 获取交易日历: {start} ~ {end}")
    count = cal.update_database(start_date=start, end_date=end, exchange="SSE")
    print(f"  ✅ 已更新 {count} 条交易日历记录")
    return True


def init_ths_sectors():
    """初始化同花顺板块数据"""
    from tushare_client import TushareClient
    from ths_sector_manager import ThsSectorManager
    
    client = TushareClient()
    manager = ThsSectorManager(tushare_pro=client.pro)
    
    print("  📊 更新同花顺板块列表...")
    count = manager.update_sectors()
    print(f"  ✅ 已更新 {count} 个板块")
    
    # 更新重要板块的成分股
    # 883900: 昨日涨停表现（情绪指标计算必需）
    # 883910: 昨日连板（情绪指标计算必需）
    important_sectors = ['883900', '883910']
    
    for sector_code in important_sectors:
        try:
            print(f"  📊 更新板块({sector_code})成分股...")
            member_count = manager.update_sector_members(sector_code)
            print(f"  ✅ 已更新 {member_count} 个成分股")
        except Exception as e:
            print(f"  ⚠️  板块({sector_code})更新失败: {e}")
    
    return True


def init_historical_data(days: int = 250):
    """初始化历史日线数据"""
    from tushare_client import TushareClient
    from trade_calendar_manager import TradeCalendarManager
    from daily_data_manager import DailyDataManager
    
    client = TushareClient()
    cal = TradeCalendarManager(tushare_pro=client.pro)
    dm = DailyDataManager(tushare_pro=client.pro)
    
    # 获取最近N个交易日
    end_date = datetime.now().strftime('%Y%m%d')
    trading_days = cal.get_last_n_trading_days(days + 5)  # 多取几天确保覆盖
    start_date = min(trading_days[-days:]) if len(trading_days) > days else min(trading_days)
    
    print(f"  📈 获取历史日线数据: {start_date} ~ {end_date} (约{days}天)")
    print("  ⏳ 这可能需要几分钟时间...")
    
    result = dm.update_daily_data_fast(
        start_date=start_date,
        end_date=end_date,
        trade_calendar_manager=cal,
        incremental=True
    )
    
    print(f"  ✅ 新增 {result['success_days']} 天数据，跳过 {result['skipped_days']} 天")
    return True


def init_three_line_cache(days: int = 250):
    """初始化三线数据缓存"""
    from tushare_client import TushareClient
    from trade_calendar_manager import TradeCalendarManager
    from three_line_calculator_cached import ThreeLineCalculatorCached
    
    client = TushareClient()
    cal = TradeCalendarManager(tushare_pro=client.pro)
    
    # 获取最近N个交易日
    trading_days = cal.get_last_n_trading_days(days)
    start_date = min(trading_days)
    end_date = max(trading_days)
    
    print(f"  📊 预计算三线数据: {start_date} ~ {end_date}")
    print("  ⏳ 这可能需要几分钟时间...")
    
    calc = ThreeLineCalculatorCached(tushare_pro=client.pro)
    df = calc.calculate_three_lines(start_date, end_date)
    
    print(f"  ✅ 已缓存 {len(df)} 天的三线数据")
    return True


def print_summary():
    """打印初始化完成摘要"""
    print_header("初始化完成")
    
    print("\n✅ 服务器初始化已完成！")
    print("\n已准备的数据:")
    print("  • 数据库表结构 (SQLite)")
    print("  • 交易日历 (最近1年+未来3个月)")
    print("  • 同花顺板块列表")
    print("  • 历史日线数据")
    print("  • 三线数据缓存")
    
    print("\n可用的脚本:")
    print("  • python run_three_line_chart.py          # 运行原三线图表")
    print("  • python scenarios/sentiment-three-line/scripts/run.py  # 运行场景版")
    
    print("\n注意事项:")
    print("  • 首次运行可能需要更长时间获取数据")
    print("  • 建议定期更新交易日历: python -c \"from src.data.trade_calendar import *; TradeCalendarManager().update_database()\"")
    print("  • 数据缓存会自动维护，无需手动清理")
    
    print("\n" + "=" * 70)


def main():
    parser = argparse.ArgumentParser(
        description='服务器初始化脚本 - 准备运行环境所需的基础数据',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  python init_server.py              # 标准初始化 (250天历史数据，推荐)
  python init_server.py --quick      # 快速初始化 (仅基础数据)
  python init_server.py --full       # 完整初始化 (365天历史数据)
  python init_server.py --days 180   # 自定义历史数据天数
        """
    )
    
    parser.add_argument('--quick', action='store_true', 
                        help='快速模式: 仅初始化基础数据，不获取历史日线')
    parser.add_argument('--full', action='store_true',
                        help='完整模式: 获取365天历史数据')
    parser.add_argument('--days', type=int, default=250,
                        help='指定历史数据天数 (默认: 250，满足百日新高计算)')
    
    args = parser.parse_args()
    
    # 确定模式
    if args.full:
        days = 365
        mode = "完整模式"
    elif args.quick:
        days = 0
        mode = "快速模式"
    else:
        days = args.days
        mode = "标准模式"
    
    print_header(f"服务器初始化 - {mode}")
    print(f"运行时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"项目路径: {PROJECT_ROOT}")
    
    total_steps = 4 if args.quick else 6
    current_step = 0
    
    # Step 1: 环境检查
    current_step += 1
    print_step(current_step, total_steps, "环境配置检查")
    if not check_env():
        print("\n❌ 环境检查失败，请先配置 .env 文件")
        print("   复制 .env.example 为 .env 并填入你的 Tushare Token")
        sys.exit(1)
    
    if not check_python_deps():
        print("\n❌ 依赖检查失败，请先安装依赖")
        sys.exit(1)
    
    # Step 2: 数据库初始化
    current_step += 1
    print_step(current_step, total_steps, "数据库表结构初始化")
    try:
        init_database_tables()
    except Exception as e:
        print(f"\n❌ 数据库初始化失败: {e}")
        sys.exit(1)
    
    # Step 3: 交易日历
    current_step += 1
    print_step(current_step, total_steps, "交易日历初始化")
    try:
        init_trade_calendar()
    except Exception as e:
        print(f"\n⚠️  交易日历初始化失败: {e}")
        print("   这不会影响基本功能，但建议稍后手动更新")
    
    # Step 4: 同花顺板块
    current_step += 1
    print_step(current_step, total_steps, "同花顺板块数据初始化")
    try:
        init_ths_sectors()
    except Exception as e:
        print(f"\n⚠️  同花顺板块初始化失败: {e}")
        print("   这不会影响基本功能")
    
    if not args.quick:
        # Step 5: 历史日线数据
        current_step += 1
        print_step(current_step, total_steps, f"历史日线数据初始化 ({days}天)")
        try:
            init_historical_data(days=days)
        except Exception as e:
            print(f"\n⚠️  历史数据初始化失败: {e}")
            print("   系统将在首次运行时自动获取")
        
        # Step 6: 三线数据缓存
        current_step += 1
        print_step(current_step, total_steps, "三线数据缓存预热")
        try:
            init_three_line_cache(days=min(days, 60))  # 最多预热60天
        except Exception as e:
            print(f"\n⚠️  三线缓存预热失败: {e}")
            print("   系统将在首次运行时自动计算")
    
    # 打印摘要
    print_summary()


if __name__ == "__main__":
    main()
