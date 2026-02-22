#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
情绪周期三线计算器 (场景层)

整合基础能力，计算情绪周期三线指标：
- 红线：大盘系数
- 紫线：超短情绪 = 涨停数 + 新增百日新高(92%)/2 + 昨日涨停表现×10
- 绿线：亏钱效应 = 炸板率 + 2×(跌停数 + 大幅回撤)

依赖基础能力：
- a-share-market-stats: 大盘系数、板块指数
- a-share-limit-up-down: 涨跌停数据、炸板率、大幅回撤
- a-share-new-high: 百日新高计算
- a-share-trade-calendar: 交易日历
"""

import sys
from pathlib import Path
from typing import Dict, Optional
from datetime import datetime

import pandas as pd

# 添加所有基础层到路径
_skills_path = Path(__file__).parent.parent.parent.parent / '.agents' / 'skills'
sys.path.insert(0, str(_skills_path / '_shared'))
sys.path.insert(0, str(_skills_path / 'a-share-trade-calendar' / 'scripts'))
sys.path.insert(0, str(_skills_path / 'a-share-limit-up-down' / 'scripts'))
sys.path.insert(0, str(_skills_path / 'a-share-new-high' / 'scripts'))
sys.path.insert(0, str(_skills_path / 'a-share-market-stats' / 'scripts'))

from tushare_client import TushareClient
from trade_calendar_manager import TradeCalendarManager
from limit_list_manager import LimitListManager, LimitUpAnalyzer
from new_high_calculator import NewHighCalculator
from market_breadth import MarketBreadthCalculator
from sector_index_querier import SectorIndexQuerier


class ThreeLineCalculator:
    """
    情绪周期三线计算器
    
    整合多个基础能力，计算情绪指标。
    """
    
    def __init__(self, tushare_pro=None):
        """
        初始化
        
        Args:
            tushare_pro: Tushare Pro API
        """
        self.pro = tushare_pro
        
        # 初始化各基础能力
        self.market_breadth = MarketBreadthCalculator(tushare_pro)
        self.limit_manager = LimitListManager(tushare_pro)
        self.limit_analyzer = LimitUpAnalyzer(tushare_pro)
        self.new_high_calc = NewHighCalculator(tushare_pro)
        self.sector_querier = SectorIndexQuerier(tushare_pro)
        self.calendar = TradeCalendarManager(tushare_pro=tushare_pro)
    
    def calculate_major_coefficient_line(
        self, 
        start_date: str, 
        end_date: str
    ) -> pd.DataFrame:
        """
        计算大盘系数线（红线）
        
        Formula: 大盘系数 = 上涨家数 / 20
        """
        print(f"\n[大盘系数线] 计算 {start_date} ~ {end_date}")
        return self.market_breadth.calculate_major_coefficient_series(start_date, end_date)
    
    def calculate_sentiment_line(
        self, 
        start_date: str, 
        end_date: str
    ) -> pd.DataFrame:
        """
        计算超短情绪线（紫线）
        
        Formula: 超短情绪 = 涨停数 + 新增百日新高(92%)/2 + 昨日涨停表现×10
        """
        print(f"\n[超短情绪线] 计算 {start_date} ~ {end_date}")
        print("Formula: 涨停数 + 新增百日新高(92%)/2 + 昨日涨停表现×10")
        
        # 获取交易日
        trading_dates = self.calendar.get_trading_days_between(start_date, end_date)
        
        # 步骤1: 计算百日新高序列
        print("\n步骤1: 计算百日新高序列...")
        new_high_data = self.new_high_calc.calculate_series(start_date, end_date, mark_new_add=True)
        
        # 步骤2: 计算每日情绪指标
        print("\n步骤2: 计算每日情绪指标...")
        results = []
        
        for i, date in enumerate(trading_dates, 1):
            print(f"\n[{i}/{len(trading_dates)}] {date}:")
            
            # 获取涨停数
            counts = self.limit_manager.get_limit_up_down_counts(date)
            limit_up = counts['limit_up']
            print(f"  涨停数: {limit_up}")
            
            # 获取新增百日新高数
            if not new_high_data.empty:
                day_new_high = new_high_data[
                    (new_high_data['trade_date'] == date) & 
                    (new_high_data['is_new_add'] == 1)
                ]
                new_highs = len(day_new_high)
            else:
                new_highs = 0
            print(f"  新增百日新高: {new_highs}")
            
            # 获取昨日涨停表现
            sector_perf = self.sector_querier.get_limit_up_sector_performance(date)
            yest_limit_perf = sector_perf['change_pct']
            print(f"  昨日涨停表现(883900): {yest_limit_perf:.2f}%")
            
            # 计算超短情绪（统一精度：中间结果保留2位小数）
            new_highs_half = round(new_highs / 2, 2)
            yest_perf_x10 = round(yest_limit_perf * 10, 2)
            sentiment = round(limit_up + new_highs_half + yest_perf_x10, 2)
            print(f"  超短情绪: {limit_up} + {new_highs_half} + {yest_perf_x10} = {sentiment}")
            
            results.append({
                'trade_date': date,
                'limit_up': limit_up,
                'new_highs': new_highs,
                'yest_limit_perf': round(yest_limit_perf, 2),
                'short_term_sentiment': round(sentiment, 2)
            })
        
        return pd.DataFrame(results)
    
    def calculate_loss_effect_line(
        self, 
        start_date: str, 
        end_date: str
    ) -> pd.DataFrame:
        """
        计算亏钱效应线（绿线）
        
        Formula: 亏钱效应 = 炸板率 + 2×(跌停数 + 大幅回撤)
        """
        print(f"\n[亏钱效应线] 计算 {start_date} ~ {end_date}")
        print("Formula: 炸板率 + 2×(跌停数 + 大幅回撤)")
        
        trading_dates = self.calendar.get_trading_days_between(start_date, end_date)
        
        results = []
        for i, date in enumerate(trading_dates, 1):
            print(f"\n[{i}/{len(trading_dates)}] {date}:")
            
            # 获取跌停数
            counts = self.limit_manager.get_limit_up_down_counts(date)
            limit_down = counts['limit_down']
            print(f"  跌停数: {limit_down}")
            
            # 计算炸板率
            broken_data = self.limit_manager.calculate_broken_rate(date)
            broken_rate = broken_data['broken_rate']
            print(f"  炸板率: {broken_rate}%")
            
            # 计算大幅回撤
            pullback_data = self.limit_analyzer.calculate_big_pullback(date, threshold=7.0)
            big_pullback = pullback_data['big_pullback']
            print(f"  大幅回撤: {big_pullback} (回撤>7%占比{pullback_data['pullback_ratio']:.1f}%)")
            
            # 计算亏钱效应（统一精度：中间结果保留2位小数）
            limit_down_plus_pullback = round(limit_down + big_pullback, 2)
            loss_effect = round(broken_rate + 2 * limit_down_plus_pullback, 2)
            print(f"  亏钱效应: {broken_rate} + 2×{limit_down_plus_pullback} = {loss_effect}")
            
            results.append({
                'trade_date': date,
                'broken_rate': broken_rate,
                'broken_count': broken_data['broken_count'],
                'limit_up': broken_data['limit_up_count'],
                'limit_down': limit_down,
                'big_pullback': big_pullback,
                'pullback_ratio': pullback_data['pullback_ratio'],
                'yesterday_limit': pullback_data['yesterday_limit'],
                'loss_effect': round(loss_effect, 2)
            })
        
        return pd.DataFrame(results)
    
    def calculate_three_lines(
        self, 
        start_date: str, 
        end_date: str
    ) -> pd.DataFrame:
        """
        计算完整的三线数据
        
        Args:
            start_date: 开始日期
            end_date: 结束日期
            
        Returns:
            DataFrame with all three lines data
        """
        print("=" * 70)
        print("情绪周期三线计算")
        print("=" * 70)
        print(f"分析区间: {start_date} ~ {end_date}")
        
        # 计算三线
        df_major = self.calculate_major_coefficient_line(start_date, end_date)
        df_sentiment = self.calculate_sentiment_line(start_date, end_date)
        df_loss = self.calculate_loss_effect_line(start_date, end_date)
        
        # 合并数据
        print("\n[数据合并]")
        df = df_major.copy()
        df = df.merge(
            df_sentiment[['trade_date', 'short_term_sentiment', 'limit_up', 'new_highs', 'yest_limit_perf']],
            on='trade_date',
            how='outer'
        )
        df = df.merge(
            df_loss[['trade_date', 'loss_effect', 'limit_down', 'broken_rate', 'big_pullback']],
            on='trade_date',
            how='outer'
        )
        
        # 添加日期列
        df['date'] = pd.to_datetime(df['trade_date'], format='%Y%m%d')
        df = df.sort_values('date')
        
        print(f"\n计算完成: {len(df)} 个交易日")
        
        return df


if __name__ == "__main__":
    # 测试
    print("=" * 70)
    print("Three Line Calculator Test")
    print("=" * 70)
    
    try:
        client = TushareClient()
        calc = ThreeLineCalculator(tushare_pro=client.pro)
        
        # 测试最近5个交易日
        from datetime import datetime, timedelta
        end = datetime.now().strftime('%Y%m%d')
        start = (datetime.now() - timedelta(days=10)).strftime('%Y%m%d')
        
        df = calc.calculate_three_lines(start, end)
        
        print("\n结果预览:")
        print(df[['trade_date', 'major_coefficient', 'short_term_sentiment', 'loss_effect']].to_string(index=False))
        
        print("\n" + "=" * 70)
        print("Test completed!")
        
    except Exception as e:
        print(f"Test failed: {e}")
        import traceback
        traceback.print_exc()
