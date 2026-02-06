"""
情绪周期监控 - Skill 入口
调用 src/data/three_line_sentiment.py 生成三线图

功能:
1. 自动更新交易日历到最新
2. 自动获取最新交易日
3. 自动更新必要的K线数据
4. 生成情绪周期三线图（分开图 + 合并图）

使用方法:
- 直接运行: python run_sentiment_monitor.py (自动获取最新数据)
- 指定日期: python run_sentiment_monitor.py --start 20260113 --end 20260130
- 快速模式(不更新数据): python run_sentiment_monitor.py --no-update

输出:
- 三线分开图: output/three_line_*.png
- 三线合并图: output/three_line_combined_*.png
- Excel数据: output/three_line_*.xlsx
"""

import sys
import os
import argparse
from datetime import datetime, timedelta
from pathlib import Path

# 获取项目根目录 (从 skill 路径向上回溯)
SKILL_DIR = Path(__file__).parent
SENTIMENT_MONITOR_DIR = SKILL_DIR.parent
SKILLS_DIR = SENTIMENT_MONITOR_DIR.parent
PROJECT_ROOT = SKILLS_DIR.parent

# 添加 src 到路径
sys.path.insert(0, str(PROJECT_ROOT / 'src'))

from data.three_line_sentiment import (
    MajorCoefficientCalculator,
    ShortTermSentimentCalculator, 
    LossEffectCalculator,
    ThreeLineSentimentPlotter
)
from data.trade_calendar import TradeCalendarManager
from data.daily_data_manager import DailyDataManager
from api.tushare_client import TushareClient
import pandas as pd


# 统一的输出目录：根目录下的 output/
OUTPUT_DIR = PROJECT_ROOT / 'output'
OUTPUT_DIR.mkdir(exist_ok=True)


class AutoDataUpdater:
    """自动数据更新管理器"""
    
    def __init__(self, client: TushareClient):
        self.client = client
        self.cal_manager = TradeCalendarManager(tushare_pro=client.pro)
        self.data_manager = DailyDataManager(tushare_pro=client.pro)
    
    def update_trade_calendar(self, force: bool = False) -> str:
        """
        更新交易日历，确保包含最新数据
        
        Args:
            force: 是否强制更新
            
        Returns:
            最新的交易日日期
        """
        today = datetime.now()
        # 更新从今年年初到未来3个月的数据
        start_date = (today - timedelta(days=180)).strftime('%Y%m%d')
        end_date = (today + timedelta(days=90)).strftime('%Y%m%d')
        
        print(f"[Calendar] 更新交易日历: {start_date} ~ {end_date}")
        
        self.cal_manager.update_database(
            start_date=start_date,
            end_date=end_date,
            exchange="SSE",
            force_update=force
        )
        
        # 获取最新的交易日
        latest_trading_day = self.cal_manager.get_last_n_trading_days(1)[0]
        print(f"[Calendar] 最新交易日: {latest_trading_day}")
        
        return latest_trading_day
    
    def get_analysis_date_range(self, days_back: int = 20, latest: str = None) -> tuple:
        """
        获取分析日期范围
        
        Args:
            days_back: 回看天数（默认20个交易日）
            latest: 最新交易日，如果为None则自动获取
            
        Returns:
            (start_date, end_date) 格式YYYYMMDD
        """
        if latest is None:
            latest = self.cal_manager.get_last_n_trading_days(1)[0]
        
        # 获取前N个交易日（包括latest）
        recent_days = self.cal_manager.get_last_n_trading_days(days_back, latest)
        start_date = recent_days[-1]  # 最早的日期
        end_date = latest
        
        return start_date, end_date
    
    def update_daily_data(self, start_date: str, end_date: str):
        """
        更新日线数据到最新（使用快速模式）
        
        优化：按日期批量获取，每天只需1次API调用（原方案需要5000+次）
        
        Args:
            start_date: 开始日期
            end_date: 结束日期
        """
        print(f"\n[DailyData] 检查日线数据更新...")
        
        # 获取数据库当前状态
        db_info = self.data_manager.get_database_info()
        if db_info['date_range']:
            print(f"[DailyData] 当前数据区间: {db_info['date_range']['start']} ~ {db_info['date_range']['end']}")
        else:
            print(f"[DailyData] 当前数据库为空")
        
        # 检查是否需要更新
        if db_info['date_range'] and db_info['date_range']['end'] >= end_date:
            print(f"[DailyData] 数据已是最新，跳过更新")
            return
        
        # 确定更新区间：只更新缺失的日期（从已有数据的最后一天到目标日期）
        if db_info['date_range'] and db_info['date_range']['end']:
            update_start = db_info['date_range']['end']
            # 如果已有数据的最后一天已经>=目标日期，则无需更新
            if update_start >= end_date:
                print(f"[DailyData] 数据已是最新，跳过更新")
                return
        else:
            update_start = start_date
        
        print(f"[DailyData] 更新区间: {update_start} ~ {end_date}")
        
        # 使用快速更新模式（按日期批量获取）
        stats = self.data_manager.update_daily_data_fast(
            start_date=update_start,
            end_date=end_date,
            trade_calendar_manager=self.cal_manager
        )
        
        # 显示更新后状态
        db_info = self.data_manager.get_database_info()
        if db_info['date_range']:
            print(f"[DailyData] 更新后数据区间: {db_info['date_range']['start']} ~ {db_info['date_range']['end']}")


def parse_args():
    """解析命令行参数"""
    parser = argparse.ArgumentParser(
        description='情绪周期三线图 - Skill 版本',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  %(prog)s                           # 自动模式：更新数据并分析最近20个交易日
  %(prog)s --days 30                 # 分析最近30个交易日
  %(prog)s --no-update               # 不更新数据，使用现有数据
  %(prog)s --start 20260113 --end 20260130  # 指定日期范围（不自动更新）
        """
    )
    
    parser.add_argument('--start', type=str, help='开始日期 (YYYYMMDD)')
    parser.add_argument('--end', type=str, help='结束日期 (YYYYMMDD)')
    parser.add_argument('--days', type=int, default=20, help='分析最近N个交易日 (默认: 20)')
    parser.add_argument('--no-update', action='store_true', help='不更新数据，直接使用现有数据')
    parser.add_argument('--force-update-calendar', action='store_true', help='强制更新交易日历')
    
    return parser.parse_args()


def main():
    args = parse_args()
    
    print("=" * 70)
    print("情绪周期三线图 - Skill 版本 (实时计算百日新高)")
    print(f"项目根目录: {PROJECT_ROOT}")
    print(f"输出目录: {OUTPUT_DIR}")
    print(f"运行时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)
    
    # 初始化客户端
    client = TushareClient()
    
    # 确定日期范围
    if args.start and args.end:
        # 指定日期模式
        start_date = args.start
        end_date = args.end
        auto_mode = False
        print(f"\n[模式] 指定日期范围: {start_date} ~ {end_date}")
    else:
        # 自动模式
        auto_mode = True
        print(f"\n[模式] 自动模式：分析最近 {args.days} 个交易日")
        
        # 初始化更新器
        updater = AutoDataUpdater(client)
        
        # 更新交易日历
        if not args.no_update:
            latest = updater.update_trade_calendar(force=args.force_update_calendar)
        else:
            # 只获取最新交易日，不更新
            cal = TradeCalendarManager(tushare_pro=client.pro)
            latest = cal.get_last_n_trading_days(1)[0]
            print(f"[Calendar] 最新交易日: {latest} (跳过更新)")
        
        # 获取分析日期范围
        start_date, end_date = updater.get_analysis_date_range(days_back=args.days, latest=latest)
        
        # 更新日线数据（如果需要）
        if not args.no_update:
            updater.update_daily_data(start_date, end_date)
    
    print(f"\n[配置] 分析期间: {start_date} ~ {end_date}")
    print(f"[配置] 百日新高阈值: 92%")
    print(f"[公式] 超短情绪 = 涨停数 + 新增百日新高/2 + 昨日涨停表现×10")
    print(f"[公式] 亏钱效应 = 炸板率 + 2×(跌停数 + 大幅回撤)")
    
    # Step 1: 大盘系数
    print("\n" + "-" * 70)
    print("Step 1: 计算大盘系数 (红线)")
    print("-" * 70)
    major_calc = MajorCoefficientCalculator(client)
    df_major = major_calc.calculate_series(start_date, end_date)
    
    # Step 2: 超短情绪
    print("\n" + "-" * 70)
    print("Step 2: 计算超短情绪 (紫线)")
    print("-" * 70)
    short_calc = ShortTermSentimentCalculator(client)
    df_short = short_calc.calculate_series(start_date, end_date)
    
    # Step 3: 亏钱效应
    print("\n" + "-" * 70)
    print("Step 3: 计算亏钱效应 (绿线)")
    print("-" * 70)
    loss_calc = LossEffectCalculator(client)
    df_loss = loss_calc.calculate_series(start_date, end_date)
    
    # Step 4: 绘制
    print("\n" + "-" * 70)
    print("Step 4: 绘制三线图")
    print("-" * 70)
    
    # 使用根目录的 output/ 作为输出目录
    plotter = ThreeLineSentimentPlotter(output_dir=str(OUTPUT_DIR))
    df_combined = plotter.prepare_data(df_major, df_short, df_loss)
    
    print("\n数据预览:")
    # 创建中文列名预览
    df_preview = df_combined[['trade_date', 'major_coefficient', 'short_term_sentiment', 
                               'loss_effect', 'limit_up', 'new_highs', 'yest_limit_perf']].copy()
    df_preview.columns = ['交易日期', '大盘系数', '超短情绪', '亏钱效应', '涨停数', '百日新高数', '昨日涨停表现']
    print(df_preview.to_string(index=False))
    
    # 生成文件名
    timestamp = datetime.now().strftime('%Y%m%d_%H%M')
    if auto_mode:
        # 绘制分开的三线图
        plotter.plot_three_lines(
            df_combined,
            title=f"情绪周期三线图 (自动更新)\n({start_date} ~ {end_date})",
            save_path=f"three_line_auto_{timestamp}.png",
            show=False
        )
        # 绘制合并的三线图
        plotter.plot_combined_lines(
            df_combined,
            title=f"情绪周期三线合并图 (自动更新)\n({start_date} ~ {end_date})",
            save_path=f"three_line_combined_auto_{timestamp}.png",
            show=False
        )
        filename = f"three_line_auto_{timestamp}"
    else:
        # 绘制分开的三线图
        plotter.plot_three_lines(
            df_combined,
            title=f"情绪周期三线图\n({start_date} ~ {end_date})",
            save_path=f"three_line_v4_{timestamp}.png",
            show=False
        )
        # 绘制合并的三线图
        plotter.plot_combined_lines(
            df_combined,
            title=f"情绪周期三线合并图\n({start_date} ~ {end_date})",
            save_path=f"three_line_combined_v4_{timestamp}.png",
            show=False
        )
        filename = f"three_line_v4_{timestamp}"
    
    # 导出数据 - 列名改为中文
    output_path = OUTPUT_DIR / f"{filename}.xlsx"
    
    # 复制DataFrame并修改列名为中文
    df_export = df_combined.copy()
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
    df_export.rename(columns=column_mapping, inplace=True)
    
    with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
        df_export.to_excel(writer, sheet_name='数据', index=False)
    print(f"\n数据已导出: {output_path}")
    
    print("\n" + "=" * 70)
    print("分析完成!")
    print(f"输出文件:")
    print(f"  - {OUTPUT_DIR}/{filename}.png")
    print(f"  - {OUTPUT_DIR}/three_line_combined_{timestamp}.png")
    print(f"  - {output_path}")
    print("=" * 70)


if __name__ == "__main__":
    main()
