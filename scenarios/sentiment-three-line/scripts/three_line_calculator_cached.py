#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
情绪周期三线计算器 - 缓存版本

基于缓存的原始数据点计算三线指标，支持增量更新。
每日运行时只需要获取最新1天的原始数据。
"""

import sys
from pathlib import Path
from typing import Dict, Optional, List
from datetime import datetime

import pandas as pd
import numpy as np

# 添加基础层路径
_skills_path = Path(__file__).parent.parent.parent.parent / '.agents' / 'skills'
sys.path.insert(0, str(_skills_path / '_shared'))
sys.path.insert(0, str(_skills_path / 'a-share-trade-calendar' / 'scripts'))
sys.path.insert(0, str(_skills_path / 'a-share-limit-up-down' / 'scripts'))
sys.path.insert(0, str(_skills_path / 'a-share-new-high' / 'scripts'))
sys.path.insert(0, str(_skills_path / 'a-share-market-stats' / 'scripts'))

from tushare_client import TushareClient
from trade_calendar_manager import TradeCalendarManager
from limit_list_manager import LimitListManager
from sector_index_querier import SectorIndexQuerier
from three_line_cache import ThreeLineCacheManager
from data_cache_querier import DataCacheQuerier


class ThreeLineCalculatorCached:
    """
    情绪周期三线计算器（缓存版本）
    
    特点：
    1. 从缓存获取历史原始数据点
    2. 只从 API 获取缺失日期的原始数据
    3. 基于原始数据点计算三线指标（无需重复计算历史数据）
    """
    
    def __init__(self, tushare_pro=None):
        """
        初始化
        
        Args:
            tushare_pro: Tushare Pro API
        """
        self.pro = tushare_pro
        self.cache = ThreeLineCacheManager()
        self.calendar = TradeCalendarManager(tushare_pro=tushare_pro)
        self.limit_manager = LimitListManager(tushare_pro)
        self.sector_querier = SectorIndexQuerier(tushare_pro)
        self.data_cache = DataCacheQuerier()  # 本地日线数据缓存
    
    def get_three_lines_from_cache(self, trade_date: str) -> Optional[Dict]:
        """
        从缓存直接获取三线指标值（最优先）
        
        如果缓存中有最终计算好的三线指标，直接返回，无需重新计算。
        
        Args:
            trade_date: 交易日期
            
        Returns:
            三线指标字典，如果不存在返回 None
        """
        cached = self.cache.get_cached_data(trade_date, trade_date)
        if cached.empty:
            return None
        
        row = cached.iloc[0]
        
        # 检查是否有最终三线指标值
        if pd.isna(row.get('major_coefficient')) or pd.isna(row.get('short_term_sentiment')):
            return None
        
        return {
            'trade_date': trade_date,
            'date': pd.to_datetime(trade_date, format='%Y%m%d'),
            'major_coefficient': float(row['major_coefficient']),
            'short_term_sentiment': float(row['short_term_sentiment']),
            'loss_effect': float(row['loss_effect']),
            # 原始数据点（用于参考）
            'up_count': row.get('up_count'),
            'limit_up': row.get('limit_up'),
            'new_highs': row.get('new_highs'),
            'yest_limit_perf': row.get('yest_limit_perf'),
            'broken_rate': row.get('broken_rate'),
            'limit_down': row.get('limit_down'),
            'big_pullback': row.get('big_pullback'),
            # 上证指数
            'sh_close': row.get('sh_close'),
            'sh_open': row.get('sh_open'),
            'sh_high': row.get('sh_high'),
            'sh_low': row.get('sh_low'),
            'sh_pct_change': row.get('sh_pct_change'),
            'source': 'cache'  # 标记来源
        }
    
    def get_raw_data_from_cache(self, trade_date: str) -> Optional[Dict]:
        """
        从缓存获取某日的原始数据点（用于计算）
        
        Args:
            trade_date: 交易日期
            
        Returns:
            原始数据点字典，如果不存在返回 None
        """
        cached = self.cache.get_cached_data(trade_date, trade_date)
        if cached.empty:
            return None
        
        row = cached.iloc[0]
        # 检查关键字段是否有值
        if pd.isna(row.get('up_count')) or pd.isna(row.get('limit_up')):
            return None
        
        return {
            'trade_date': trade_date,
            'up_count': row.get('up_count'),
            'limit_up': row.get('limit_up'),
            'new_highs': row.get('new_highs'),
            'yest_limit_perf': row.get('yest_limit_perf'),
            'broken_rate': row.get('broken_rate'),
            'limit_down': row.get('limit_down'),
            'big_pullback': row.get('big_pullback'),
            'sh_close': row.get('sh_close'),
            'sh_open': row.get('sh_open'),
            'sh_high': row.get('sh_high'),
            'sh_low': row.get('sh_low'),
            'sh_pct_change': row.get('sh_pct_change'),
        }
    
    def fetch_raw_data(self, trade_date: str) -> Dict:
        """
        获取某日的原始数据点（优先使用本地缓存）
        
        数据获取优先级：
        1. 本地 three_line_cache（已计算的原始数据点）
        2. 本地 daily_data 表（日线数据）
        3. Tushare API（最终兜底）
        
        Args:
            trade_date: 交易日期
            
        Returns:
            原始数据点字典
        """
        print(f"\n  [获取数据] {trade_date}")
        
        # 尝试1: 从 three_line_cache 获取
        cached = self.get_raw_data_from_cache(trade_date)
        if cached and cached.get('up_count') is not None:
            print(f"    来源: 三线缓存")
            return cached
        
        # 尝试2: 从 daily_data 表获取
        if self.data_cache.has_date_data(trade_date):
            print(f"    来源: 日线数据缓存")
            return self._fetch_from_daily_data(trade_date)
        
        # 尝试3: 从 API 获取
        print(f"    来源: Tushare API")
        return self._fetch_from_api(trade_date)
    
    def _fetch_from_daily_data(self, trade_date: str) -> Dict:
        """
        从本地 daily_data 表获取原始数据点（优先使用 limit_list_d 缓存）
        
        可以获取的数据：
        - 上涨家数、大盘系数（daily_data）
        - 涨停数、跌停数、炸板率（limit_list_cache）
        
        需要 API 补充的数据：
        - 上证指数
        - 昨日涨停表现
        - 大幅回撤
        """
        # 从日线数据获取上涨家数
        market_stats = self.data_cache.get_market_stats(trade_date)
        up_count = market_stats['up_count'] if market_stats else 0
        
        # 从 limit_list_d 缓存获取涨停、跌停、炸板数据
        limit_counts = self.limit_manager.get_limit_up_down_counts(trade_date)
        limit_up = limit_counts['limit_up']
        limit_down = limit_counts['limit_down']
        
        broken_data = self.limit_manager.calculate_broken_rate(trade_date)
        broken_rate = broken_data['broken_rate']
        
        # 获取上证指数
        sh_index = self.data_cache.get_sh_index(trade_date)
        if sh_index is None:
            sh_index = self.sector_querier.get_sh_index(trade_date)
            sh_source = "API"
        else:
            sh_source = "缓存"
        
        # 从 API 获取其他数据
        sector_perf = self.sector_querier.get_limit_up_sector_performance(trade_date)
        yest_limit_perf = sector_perf['change_pct']
        
        # 大幅回撤必须从 API 获取
        from limit_list_manager import LimitUpAnalyzer
        analyzer = LimitUpAnalyzer(tushare_pro=self.pro)
        pullback_data = analyzer.calculate_big_pullback(trade_date, threshold=7.0)
        big_pullback = pullback_data['big_pullback']
        
        # 判断数据来源
        if self.limit_manager.cache.has_date_data(trade_date):
            limit_source = "缓存"
        else:
            limit_source = "API"
        
        print(f"    上涨: {up_count}, 涨停: {limit_up}, 跌停: {limit_down}, "
              f"炸板率: {broken_rate:.1f}% ({limit_source}), 上证: {sh_index['close']:.0f} ({sh_source})")
        
        return {
            'trade_date': trade_date,
            'up_count': up_count,
            'limit_up': limit_up,
            'limit_down': limit_down,
            'new_highs': None,
            'yest_limit_perf': yest_limit_perf,
            'broken_rate': broken_rate,
            'big_pullback': big_pullback,
            'sh_close': sh_index['close'],
            'sh_open': sh_index['open'],
            'sh_high': sh_index['high'],
            'sh_low': sh_index['low'],
            'sh_pct_change': sh_index['pct_change'],
        }
    
    def _fetch_from_api(self, trade_date: str) -> Dict:
        """
        从 Tushare API 获取原始数据点（兜底方案）
        使用 limit_list_d 接口获取准确的涨跌停数据
        """
        # 1. 大盘系数相关：上涨家数
        from market_breadth import MarketBreadthCalculator
        market_calc = MarketBreadthCalculator(self.pro)
        major_data = market_calc.calculate_major_coefficient(trade_date)
        up_count = major_data['up_count']
        
        # 2. 涨停数、跌停数、炸板率（从 limit_list_d 获取并缓存）
        limit_counts = self.limit_manager.get_limit_up_down_counts(trade_date)
        limit_up = limit_counts['limit_up']
        limit_down = limit_counts['limit_down']
        
        broken_data = self.limit_manager.calculate_broken_rate(trade_date)
        broken_rate = broken_data['broken_rate']
        
        # 3. 昨日涨停表现
        sector_perf = self.sector_querier.get_limit_up_sector_performance(trade_date)
        yest_limit_perf = sector_perf['change_pct']
        
        # 4. 上证指数
        sh_index = self.sector_querier.get_sh_index(trade_date)
        
        # 5. 大幅回撤
        from limit_list_manager import LimitUpAnalyzer
        analyzer = LimitUpAnalyzer(tushare_pro=self.pro)
        pullback_data = analyzer.calculate_big_pullback(trade_date, threshold=7.0)
        big_pullback = pullback_data['big_pullback']
        
        print(f"    上涨: {up_count}, 涨停: {limit_up}, 跌停: {limit_down}, "
              f"炸板率: {broken_rate:.1f}%, 上证: {sh_index['close']:.0f} (API)")
        
        return {
            'trade_date': trade_date,
            'up_count': up_count,
            'limit_up': limit_up,
            'limit_down': limit_down,
            'new_highs': None,
            'yest_limit_perf': yest_limit_perf,
            'broken_rate': broken_rate,
            'big_pullback': big_pullback,
            'sh_close': sh_index['close'],
            'sh_open': sh_index['open'],
            'sh_high': sh_index['high'],
            'sh_low': sh_index['low'],
            'sh_pct_change': sh_index['pct_change'],
        }
    
    def calculate_three_lines_from_raw(self, raw_data_list: List[Dict]) -> pd.DataFrame:
        """
        从原始数据点计算三线指标
        
        Args:
            raw_data_list: 原始数据点列表
            
        Returns:
            DataFrame with three line data
        """
        results = []
        
        for data in raw_data_list:
            # 计算大盘系数
            major_coefficient = round(data['up_count'] / 20, 2) if data['up_count'] else 0
            
            # 计算超短情绪
            new_highs = data['new_highs'] if data['new_highs'] is not None else 0
            new_highs_half = round(new_highs / 2, 2)
            yest_perf_x10 = round(data['yest_limit_perf'] * 10, 2)
            short_term_sentiment = round(data['limit_up'] + new_highs_half + yest_perf_x10, 2)
            
            # 计算亏钱效应
            limit_down_plus_pullback = round(data['limit_down'] + data['big_pullback'], 2)
            loss_effect = round(data['broken_rate'] + 2 * limit_down_plus_pullback, 2)
            
            results.append({
                'trade_date': data['trade_date'],
                'date': pd.to_datetime(data['trade_date'], format='%Y%m%d'),
                'major_coefficient': major_coefficient,
                'short_term_sentiment': short_term_sentiment,
                'loss_effect': loss_effect,
                # 原始数据点
                'up_count': data['up_count'],
                'limit_up': data['limit_up'],
                'new_highs': new_highs,
                'yest_limit_perf': round(data['yest_limit_perf'], 2),
                'broken_rate': data['broken_rate'],
                'limit_down': data['limit_down'],
                'big_pullback': data['big_pullback'],
                # 上证指数
                'sh_close': data.get('sh_close'),
                'sh_open': data.get('sh_open'),
                'sh_high': data.get('sh_high'),
                'sh_low': data.get('sh_low'),
                'sh_pct_change': data.get('sh_pct_change'),
            })
        
        return pd.DataFrame(results)
    
    def calculate_three_lines(
        self, 
        start_date: str, 
        end_date: str,
        force_refresh: bool = False
    ) -> pd.DataFrame:
        """
        计算三线数据（智能缓存版本）
        
        优先直接获取缓存的三线指标值，无需重新计算。
        
        Args:
            start_date: 开始日期
            end_date: 结束日期
            force_refresh: 强制刷新（忽略缓存）
            
        Returns:
            DataFrame with three line data
        """
        print("=" * 70)
        print("情绪周期三线计算（缓存优化版）")
        print("=" * 70)
        print(f"分析区间: {start_date} ~ {end_date}")
        
        # 获取交易日列表
        trading_dates = self.calendar.get_trading_days_between(start_date, end_date)
        print(f"交易日数: {len(trading_dates)}")
        
        # 第一层缓存：直接获取三线指标值
        cached_results = []
        dates_need_calc = []
        
        for date in trading_dates:
            if force_refresh:
                dates_need_calc.append(date)
            else:
                # 尝试直接获取缓存的三线指标值
                cached_three_lines = self.get_three_lines_from_cache(date)
                if cached_three_lines:
                    cached_results.append(cached_three_lines)
                else:
                    dates_need_calc.append(date)
        
        print(f"\n三线缓存命中: {len(cached_results)}/{len(trading_dates)} 天")
        
        # 如果有需要计算的日期
        if dates_need_calc:
            print(f"需要计算: {len(dates_need_calc)} 天")
            
            # 收集原始数据点（第二层缓存）
            raw_data_list = []
            dates_need_api = []
            
            for date in dates_need_calc:
                raw_data = self.fetch_raw_data(date)
                if raw_data:
                    raw_data_list.append(raw_data)
                else:
                    dates_need_api.append(date)
            
            if dates_need_api:
                print(f"需要API: {len(dates_need_api)} 天")
            
            # 计算百日新高（只对需要计算的日期）
            if raw_data_list:
                print(f"\n[百日新高] 计算 {len(dates_need_calc)} 天序列...")
                calc_start = min(dates_need_calc)
                calc_end = max(dates_need_calc)
                
                from new_high_calculator import NewHighCalculator
                new_high_calc = NewHighCalculator(tushare_pro=self.pro)
                new_high_series = new_high_calc.calculate_series(calc_start, calc_end, mark_new_add=True)
                
                # 补充百日新高数据
                for data in raw_data_list:
                    date = data['trade_date']
                    if data['new_highs'] is None:
                        if not new_high_series.empty:
                            day_new_high = new_high_series[
                                (new_high_series['trade_date'] == date) & 
                                (new_high_series['is_new_add'] == 1)
                            ]
                            data['new_highs'] = len(day_new_high)
                        else:
                            data['new_highs'] = 0
                
                # 计算三线指标
                print(f"[计算] 基于原始数据计算三线指标...")
                df_calculated = self.calculate_three_lines_from_raw(raw_data_list)
                
                # 保存到缓存
                print(f"[缓存] 保存 {len(df_calculated)} 天新数据...")
                self.cache.save_data(df_calculated)
                
                # 合并结果
                if cached_results:
                    df_cached = pd.DataFrame(cached_results)
                    df_combined = pd.concat([df_cached, df_calculated], ignore_index=True)
                    df_combined = df_combined.drop_duplicates(subset=['trade_date'], keep='last')
                else:
                    df_combined = df_calculated
            else:
                df_combined = pd.DataFrame(cached_results) if cached_results else pd.DataFrame()
        else:
            # 全部命中缓存
            print("\n[计算] 全部数据已缓存，直接使用缓存结果")
            df_combined = pd.DataFrame(cached_results)
        
        # 按日期排序
        if not df_combined.empty:
            df_combined = df_combined.sort_values('date')
        
        print(f"\n完成: 共 {len(df_combined)} 个交易日")
        return df_combined


def calculate_with_cache(
    start_date: str, 
    end_date: str,
    tushare_pro=None,
    force_refresh: bool = False
) -> pd.DataFrame:
    """便捷函数：使用缓存计算三线数据"""
    calc = ThreeLineCalculatorCached(tushare_pro=tushare_pro)
    return calc.calculate_three_lines(start_date, end_date, force_refresh)


if __name__ == "__main__":
    # 测试
    print("=" * 70)
    print("Three Line Calculator (Cached) Test")
    print("=" * 70)
    
    try:
        client = TushareClient()
        calc = ThreeLineCalculatorCached(tushare_pro=client.pro)
        
        # 测试最近5天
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
