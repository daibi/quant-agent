#!/usr/bin/env python3
"""
龙头股池生成器 - Skill 入口
盘后运行，生成下一交易日的竞价监控股池

功能：
1. 使用当日实际数据（盘后）
2. 4级筛选体系：连板龙头 > 首板潜力 > 人气龙头 > 趋势龙头
3. 自动保存到数据库
4. 供下一交易日竞价监控使用

使用方法：
- 盘后生成: python run_pool_generator.py
- 指定日期: python run_pool_generator.py --date 20260206
- 查看股池: python run_pool_generator.py --show 20260206

输出：
- 数据库: data/auction_monitor.db (dragon_pool 表)
"""

import sys
from pathlib import Path

# 获取项目根目录
SKILL_DIR = Path(__file__).parent
POOL_GENERATOR_DIR = SKILL_DIR.parent
SKILLS_DIR = POOL_GENERATOR_DIR.parent
PROJECT_ROOT = SKILLS_DIR.parent

# 添加 src 到路径
sys.path.insert(0, str(PROJECT_ROOT / 'src'))

from dotenv import load_dotenv
load_dotenv()

import argparse
import sqlite3
from datetime import datetime
from data.dragon_head_selector import DragonHeadSelector
from data.trade_calendar import TradeCalendarManager
from api.tushare_client import TushareClient


def generate_pool(trade_date: str = None):
    """
    生成龙头股池（盘后模式 - 使用当日数据）
    
    Args:
        trade_date: 交易日期，默认自动获取最近交易日
    """
    print("=" * 70)
    print("龙头股池生成器")
    print(f"运行时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)
    
    # 初始化
    client = TushareClient()
    selector = DragonHeadSelector()
    cal = TradeCalendarManager(tushare_pro=client.pro)
    
    # 获取日期
    if trade_date is None:
        trade_date = cal.get_last_n_trading_days(1)[0]
    
    next_trading_day = cal.get_next_trading_day(trade_date)
    
    print(f"\n数据日期: {trade_date}")
    print(f"下一交易日: {next_trading_day}")
    print(f"数据来源: 当日实际数据（盘后模式）")
    print()
    
    # 生成股池 - 关键：使用当日数据（use_previous_day=False）
    pool = selector.select_dragon_pool(
        trade_date=trade_date,
        max_pool_size=200,
        use_previous_day=False  # 盘后使用当日实际数据
    )
    
    print(f"\n股池已生成并保存到数据库")
    print(f"供 {next_trading_day} 竞价监控使用")
    
    return trade_date, pool


def show_pool(trade_date: str):
    """显示指定日期的股池详情"""
    print("=" * 70)
    print(f"股池详情 - {trade_date}")
    print("=" * 70)
    
    db_path = PROJECT_ROOT / "data" / "auction_monitor.db"
    
    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()
        
        # 查询总数
        cursor.execute(
            'SELECT COUNT(*) FROM dragon_pool WHERE pool_date = ?', 
            (trade_date,)
        )
        count = cursor.fetchone()[0]
        
        if count == 0:
            print(f"\n{trade_date} 无股池数据")
            return
        
        print(f"\n股池总数: {count} 只")
        
        # 按类型统计
        cursor.execute('''
            SELECT dragon_type, COUNT(*), AVG(priority) 
            FROM dragon_pool 
            WHERE pool_date = ? 
            GROUP BY dragon_type 
            ORDER BY AVG(priority)
        ''', (trade_date,))
        
        print("\n【分类统计】")
        for row in cursor.fetchall():
            print(f"  {row[0]}: {row[1]}只 (优先级{row[2]:.0f})")
        
        # 最高连板
        cursor.execute('''
            SELECT MAX(limit_times) 
            FROM dragon_pool 
            WHERE pool_date = ? AND dragon_type = '连板龙头'
        ''', (trade_date,))
        max_limit = cursor.fetchone()[0]
        
        if max_limit:
            print(f"\n【最高连板】{max_limit} 板")
            cursor.execute('''
                SELECT ts_code, ts_name 
                FROM dragon_pool 
                WHERE pool_date = ? AND limit_times = ?
            ''', (trade_date, max_limit))
            for row in cursor.fetchall():
                print(f"  {row[0]} {row[1]}")
        
        # 优先级前20
        print("\n【优先级前20】")
        cursor.execute('''
            SELECT priority, dragon_type, ts_code, ts_name, limit_times, select_reason
            FROM dragon_pool 
            WHERE pool_date = ?
            ORDER BY priority, limit_times DESC
            LIMIT 20
        ''', (trade_date,))
        
        print(f"{'优先级':<8} {'类型':<12} {'代码':<12} {'名称':<10} {'板数':<6} {'理由'}")
        print("-" * 70)
        for row in cursor.fetchall():
            print(f"{row[0]:<8} {row[1]:<12} {row[2]:<12} {row[3]:<10} {row[4]:<6} {row[5]}")


def main():
    parser = argparse.ArgumentParser(
        description='龙头股池生成器 - 盘后生成下一交易日监控股池',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  %(prog)s                           # 盘后自动生成（推荐）
  %(prog)s --date 20260206           # 指定日期生成
  %(prog)s --show 20260206           # 查看指定日期的股池
  %(prog)s --show-latest             # 查看最新股池
        """
    )
    
    parser.add_argument('--date', type=str, help='指定交易日期 (YYYYMMDD)')
    parser.add_argument('--show', type=str, help='显示指定日期的股池详情')
    parser.add_argument('--show-latest', action='store_true', help='显示最新股池')
    
    args = parser.parse_args()
    
    if args.show:
        show_pool(args.show)
    elif args.show_latest:
        # 获取最新日期
        client = TushareClient()
        cal = TradeCalendarManager(tushare_pro=client.pro)
        latest = cal.get_last_n_trading_days(1)[0]
        show_pool(latest)
    else:
        # 生成股池
        trade_date, pool = generate_pool(args.date)
        
        # 显示摘要
        print("\n" + "=" * 70)
        print("生成摘要")
        print("=" * 70)
        
        db_path = PROJECT_ROOT / "data" / "auction_monitor.db"
        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            
            # 统计信息
            cursor.execute('''
                SELECT dragon_type, COUNT(*) 
                FROM dragon_pool 
                WHERE pool_date = ? 
                GROUP BY dragon_type 
                ORDER BY MIN(priority)
            ''', (trade_date,))
            
            print(f"\n{trade_date} 股池分类:")
            for row in cursor.fetchall():
                print(f"  {row[0]}: {row[1]}只")
            
            cursor.execute(
                'SELECT COUNT(*) FROM dragon_pool WHERE pool_date = ?',
                (trade_date,)
            )
            total = cursor.fetchone()[0]
            print(f"\n总计: {total} 只")
        
        print("\n" + "=" * 70)
        print("提示:")
        print(f"  股池已保存，供下一交易日竞价监控使用")
        print(f"  查看详情: python run_pool_generator.py --show {trade_date}")
        print("=" * 70)


if __name__ == '__main__':
    main()
