#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
情绪周期三线图 - 场景入口 (支持缓存)

整合基础能力，生成情绪周期三线图（数据 + 图表）。
支持缓存机制，只计算缺失的日期，大幅提升重跑速度。

使用方法:
    python run.py --days 20
    python run.py --start 20260101 --end 20260220
    python run.py --days 60 --no-update  # 不更新数据，使用缓存快速绘图
    python run.py --clear-cache          # 清除缓存，重新计算

输出文件:
    - output/three_line_*.xlsx        # Excel数据
    - output/three_line_separate_*.png # 三线分开图
    - output/three_line_combined_*.png # 三线合并图
"""

import sys
import argparse
from pathlib import Path
from datetime import datetime, timedelta

# 添加基础层到路径
_skills_path = Path(__file__).parent.parent.parent.parent / '.agents' / 'skills'
sys.path.insert(0, str(_skills_path / '_shared'))
sys.path.insert(0, str(_skills_path / 'a-share-trade-calendar' / 'scripts'))
sys.path.insert(0, str(_skills_path / 'a-share-daily-data' / 'scripts'))

# 添加当前目录到路径
sys.path.insert(0, str(Path(__file__).parent))

from tushare_client import TushareClient
from trade_calendar_manager import TradeCalendarManager
from daily_data_manager import DailyDataManager
from three_line_calculator_cached import ThreeLineCalculatorCached, calculate_with_cache
from three_line_plotter import ThreeLinePlotter
from three_line_cache import ThreeLineCacheManager

import pandas as pd


def parse_args():
    """解析命令行参数"""
    parser = argparse.ArgumentParser(
        description='情绪周期三线图 - 场景版本（支持缓存）',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  python run.py                    # 自动模式：分析最近20个交易日
  python run.py --days 30          # 分析最近30个交易日
  python run.py --start 20260113 --end 20260130  # 指定日期范围
  python run.py --days 60 --no-update  # 不更新数据，使用缓存快速绘图
  python run.py --clear-cache      # 清除缓存，重新计算
        """
    )
    
    parser.add_argument('--start', type=str, help='开始日期 (YYYYMMDD)')
    parser.add_argument('--end', type=str, help='结束日期 (YYYYMMDD)')
    parser.add_argument('--days', type=int, default=20, help='分析最近N个交易日 (默认: 20)')
    parser.add_argument('--no-update', action='store_true', help='不更新数据，使用现有数据')
    parser.add_argument('--clear-cache', action='store_true', help='清除三线数据缓存')
    parser.add_argument('--force-recalc', action='store_true', help='强制重新计算（忽略缓存）')
    
    return parser.parse_args()


def update_data_if_needed(start_date: str, end_date: str, no_update: bool = False):
    """按需更新日线数据"""
    if no_update:
        print("\n[数据更新] 跳过（--no-update）")
        return
    
    print("\n[数据更新] 检查并更新必要数据...")
    
    client = TushareClient()
    
    # 更新交易日历
    print("\n1. 更新交易日历...")
    cal = TradeCalendarManager(tushare_pro=client.pro)
    today = datetime.now()
    cal_start = (today - timedelta(days=180)).strftime('%Y%m%d')
    cal_end = (today + timedelta(days=90)).strftime('%Y%m%d')
    cal.update_database(start_date=cal_start, end_date=cal_end, exchange="SSE")
    
    # 更新日线数据（增量更新）
    print("\n2. 更新日线数据...")
    dm = DailyDataManager(tushare_pro=client.pro)
    result = dm.update_daily_data_fast(
        start_date=start_date, 
        end_date=end_date, 
        trade_calendar_manager=cal,
        incremental=True  # 启用增量更新
    )
    
    print(f"\n[数据更新] 完成: 新增 {result['success_days']} 天, 跳过 {result['skipped_days']} 天")


def calculate_three_lines_with_cache(
    start_date: str, 
    end_date: str, 
    force_recalc: bool = False
) -> pd.DataFrame:
    """
    计算三线数据（智能缓存版本）
    
    使用 ThreeLineCalculatorCached，只获取缺失日期的原始数据点，
    避免重复调用 API 获取已缓存的历史数据。
    
    Args:
        start_date: 开始日期
        end_date: 结束日期
        force_recalc: 强制重新计算
        
    Returns:
        DataFrame with three line data
    """
    client = TushareClient()
    calc = ThreeLineCalculatorCached(tushare_pro=client.pro)
    return calc.calculate_three_lines(start_date, end_date, force_refresh=force_recalc)


def main():
    """主函数"""
    args = parse_args()
    
    print("=" * 70)
    print("情绪周期三线图 - 场景版本（支持缓存）")
    print("=" * 70)
    print(f"运行时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    # 初始化客户端
    client = TushareClient()
    cal = TradeCalendarManager(tushare_pro=client.pro)
    
    # 处理清除缓存
    if args.clear_cache:
        cache = ThreeLineCacheManager()
        print("\n[缓存] 清除所有缓存数据...")
        cache.clear_cache()
        print("[缓存] 清除完成")
    
    # 确定日期范围
    if args.start and args.end:
        start_date = args.start
        end_date = args.end
        auto_mode = False
        print(f"\n[配置] 指定日期范围: {start_date} ~ {end_date}")
    else:
        # 自动模式：最近N个交易日
        auto_mode = True
        latest = cal.get_last_n_trading_days(1)[0]
        dates = cal.get_last_n_trading_days(args.days, latest)
        start_date = min(dates)
        end_date = latest
        print(f"\n[配置] 自动模式: 最近 {args.days} 个交易日")
        print(f"       {start_date} ~ {end_date}")
    
    # 更新日线数据
    update_data_if_needed(start_date, end_date, args.no_update)
    
    # 计算三线（带缓存）
    print("\n" + "=" * 70)
    print("开始计算三线指标")
    print("=" * 70)
    
    df = calculate_three_lines_with_cache(
        start_date, 
        end_date, 
        force_recalc=args.force_recalc
    )
    
    if df.empty:
        print("\n[错误] 没有获取到任何数据")
        return
    
    # 显示结果
    print("\n" + "=" * 70)
    print("计算结果预览")
    print("=" * 70)
    
    preview_df = df[['trade_date', 'major_coefficient', 'short_term_sentiment', 'loss_effect']].copy()
    preview_df.columns = ['日期', '大盘系数(红)', '超短情绪(紫)', '亏钱效应(绿)']
    print(preview_df.to_string(index=False))
    
    # 准备输出目录
    output_dir = Path(__file__).parent.parent / 'output'
    output_dir.mkdir(exist_ok=True)
    
    timestamp = datetime.now().strftime('%Y%m%d_%H%M')
    
    # ========== 导出Excel数据 ==========
    print("\n" + "-" * 70)
    print("导出Excel数据...")
    print("-" * 70)
    
    output_file = output_dir / f"three_line_{timestamp}.xlsx"
    
    # 中文列名导出
    df_export = df.copy()
    column_mapping = {
        'trade_date': '交易日期',
        'date': '日期',
        'major_coefficient': '大盘系数',
        'up_count': '上涨家数',
        'short_term_sentiment': '超短情绪',
        'limit_up': '涨停数',
        'new_highs': '百日新高数',
        'yest_limit_perf': '昨日涨停表现',
        'loss_effect': '亏钱效应',
        'limit_down': '跌停数',
        'broken_rate': '炸板率',
        'big_pullback': '大幅回撤'
    }
    df_export.rename(columns={k: v for k, v in column_mapping.items() if k in df_export.columns}, inplace=True)
    
    with pd.ExcelWriter(output_file, engine='openpyxl') as writer:
        df_export.to_excel(writer, sheet_name='三线数据', index=False)
    
    print(f"Excel已导出: {output_file}")
    
    # ========== 绘制图表 ==========
    print("\n" + "-" * 70)
    print("绘制三线图...")
    print("-" * 70)
    
    try:
        plotter = ThreeLinePlotter(output_dir=str(output_dir))
        
        # 设置标题
        title_prefix = "自动分析" if auto_mode else "指定区间"
        
        # 绘制所有图表
        plot_paths = plotter.plot_all(df, title_prefix=title_prefix)
        
        print(f"分开图: {plot_paths['separate']}")
        print(f"合并图: {plot_paths['combined']}")
        
    except Exception as e:
        print(f"[警告] 绘图失败: {e}")
        import traceback
        traceback.print_exc()
    
    # 完成
    print("\n" + "=" * 70)
    print("分析完成!")
    print("=" * 70)
    print(f"\n输出文件:")
    print(f"  - Excel数据: {output_file}")
    if 'plot_paths' in dir() and plot_paths:
        print(f"  - 分开图表: {plot_paths['separate']}")
        print(f"  - 合并图表: {plot_paths['combined']}")
    print(f"\n输出目录: {output_dir}")
    
    # 显示缓存状态
    cache = ThreeLineCacheManager()
    stats = cache.get_cache_stats()
    print(f"\n缓存状态: {stats['total_count']} 条 ({stats['date_range']['start']} ~ {stats['date_range']['end']})")
    print("=" * 70)


if __name__ == "__main__":
    main()
