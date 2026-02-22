#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
市场宽度计算模块 (Skill 版本)

功能：
1. 计算大盘系数（上涨家数 / 20）
2. 统计涨跌家数
3. 计算市场宽度指标

使用示例：
    from market_breadth import MarketBreadthCalculator
    from _shared import TushareClient
    
    client = TushareClient()
    calc = MarketBreadthCalculator(tushare_pro=client.pro)
    
    # 计算某日大盘系数
    coeff = calc.calculate_major_coefficient('20260220')
"""

import sys
import time
from pathlib import Path
from typing import Optional, Dict, List

import pandas as pd

# 添加 _shared 到路径
_shared_path = Path(__file__).parent.parent.parent / "_shared"
if str(_shared_path) not in sys.path:
    sys.path.insert(0, str(_shared_path))


class MarketBreadthCalculator:
    """
    市场宽度计算器
    
    计算市场整体涨跌情况、大盘系数等指标。
    """
    
    def __init__(self, tushare_pro=None):
        """
        初始化
        
        Args:
            tushare_pro: Tushare Pro API 实例
        """
        self.pro = tushare_pro
        self.last_call_time = 0
        self.min_interval = 0.3
    
    def _rate_limited_call(self, func, **kwargs):
        """带频率限制的API调用"""
        elapsed = time.time() - self.last_call_time
        if elapsed < self.min_interval:
            time.sleep(self.min_interval - elapsed)
        
        result = func(**kwargs)
        self.last_call_time = time.time()
        return result
    
    def get_market_data(self, trade_date: str) -> pd.DataFrame:
        """
        获取某日全市场日线数据
        
        Args:
            trade_date: 交易日期 (YYYYMMDD)
            
        Returns:
            DataFrame with all stocks data
        """
        if self.pro is None:
            raise ValueError("Tushare Pro API not initialized")
        
        try:
            df = self._rate_limited_call(
                self.pro.daily,
                trade_date=trade_date
            )
            
            if df is not None and not df.empty:
                return df
            return pd.DataFrame()
            
        except Exception as e:
            print(f"[MarketBreadth] Error fetching {trade_date}: {e}")
            return pd.DataFrame()
    
    def calculate_major_coefficient(self, trade_date: str) -> Dict:
        """
        计算大盘系数
        
        公式: 大盘系数 = 上涨家数 / 20
        
        Args:
            trade_date: 交易日期
            
        Returns:
            {
                'major_coefficient': 大盘系数,
                'up_count': 上涨家数,
                'down_count': 下跌家数,
                'flat_count': 平盘家数,
                'total': 总家数
            }
        """
        df = self.get_market_data(trade_date)
        
        if df.empty:
            return {
                'major_coefficient': 0.0,
                'up_count': 0,
                'down_count': 0,
                'flat_count': 0,
                'total': 0
            }
        
        # 计算涨跌
        up_count = len(df[df['pct_chg'] > 0])
        down_count = len(df[df['pct_chg'] < 0])
        flat_count = len(df[df['pct_chg'] == 0])
        total = len(df)
        
        # 大盘系数
        major_coefficient = round(up_count / 20.0, 2)
        
        return {
            'major_coefficient': major_coefficient,
            'up_count': up_count,
            'down_count': down_count,
            'flat_count': flat_count,
            'total': total
        }
    
    def get_up_down_stats(self, trade_date: str) -> Dict:
        """
        获取涨跌家数统计
        
        Args:
            trade_date: 交易日期
            
        Returns:
            {
                'up': 上涨家数,
                'down': 下跌家数,
                'flat': 平盘家数,
                'up_ratio': 上涨比例(%),
                'limit_up': 涨停家数（基于涨幅>9.5%估算）,
                'limit_down': 跌停家数（基于跌幅<-9.5%估算）
            }
        """
        df = self.get_market_data(trade_date)
        
        if df.empty:
            return {
                'up': 0,
                'down': 0,
                'flat': 0,
                'up_ratio': 0.0,
                'limit_up': 0,
                'limit_down': 0
            }
        
        up = len(df[df['pct_chg'] > 0])
        down = len(df[df['pct_chg'] < 0])
        flat = len(df[df['pct_chg'] == 0])
        total = len(df)
        
        # 估算涨跌停（非ST股票）
        limit_up = len(df[df['pct_chg'] > 9.5])
        limit_down = len(df[df['pct_chg'] < -9.5])
        
        up_ratio = round(up / total * 100, 2) if total > 0 else 0
        
        return {
            'up': up,
            'down': down,
            'flat': flat,
            'up_ratio': up_ratio,
            'limit_up': limit_up,
            'limit_down': limit_down
        }
    
    def calculate_major_coefficient_series(
        self, 
        start_date: str, 
        end_date: str
    ) -> pd.DataFrame:
        """
        计算时间序列的大盘系数
        
        Args:
            start_date: 开始日期
            end_date: 结束日期
            
        Returns:
            DataFrame with daily major coefficient
        """
        # 获取交易日列表
        sys.path.insert(0, str(Path(__file__).parent.parent.parent / "a-share-trade-calendar" / "scripts"))
        from trade_calendar_manager import TradeCalendarManager
        
        cal = TradeCalendarManager(tushare_pro=self.pro)
        trading_dates = cal.get_trading_days_between(start_date, end_date)
        
        results = []
        print(f"[大盘系数计算] {start_date} ~ {end_date}, 共 {len(trading_dates)} 个交易日")
        
        for i, date in enumerate(trading_dates, 1):
            print(f"  [{i}/{len(trading_dates)}] 计算 {date}...", end=' ')
            data = self.calculate_major_coefficient(date)
            
            results.append({
                'trade_date': date,
                'up_count': data['up_count'],
                'down_count': data['down_count'],
                'total': data['total'],
                'major_coefficient': data['major_coefficient']
            })
            
            print(f"上涨: {data['up_count']:4d}, 系数: {data['major_coefficient']:.2f}")
        
        return pd.DataFrame(results)
    
    def calculate_advance_decline_line(
        self, 
        start_date: str, 
        end_date: str
    ) -> pd.DataFrame:
        """
        计算腾落指标 (Advance-Decline Line)
        
        ADL = 累计上涨家数 - 下跌家数
        
        Args:
            start_date: 开始日期
            end_date: 结束日期
            
        Returns:
            DataFrame with ADL values
        """
        # 获取每日涨跌统计
        sys.path.insert(0, str(Path(__file__).parent.parent.parent / "a-share-trade-calendar" / "scripts"))
        from trade_calendar_manager import TradeCalendarManager
        
        cal = TradeCalendarManager(tushare_pro=self.pro)
        trading_dates = cal.get_trading_days_between(start_date, end_date)
        
        results = []
        adl = 0  # 累计腾落值
        
        for date in trading_dates:
            stats = self.get_up_down_stats(date)
            net = stats['up'] - stats['down']
            adl += net
            
            results.append({
                'trade_date': date,
                'up': stats['up'],
                'down': stats['down'],
                'net': net,
                'adl': adl
            })
        
        return pd.DataFrame(results)


def create_calculator(tushare_pro=None) -> MarketBreadthCalculator:
    """创建计算器的便捷函数"""
    return MarketBreadthCalculator(tushare_pro)


if __name__ == "__main__":
    # 测试代码
    from tushare_client import TushareClient
    
    print("=" * 60)
    print("Market Breadth Calculator Test (Skill Version)")
    print("=" * 60)
    
    try:
        client = TushareClient()
        calc = MarketBreadthCalculator(tushare_pro=client.pro)
        
        test_date = '20250214'
        
        print(f"\n1. 计算 {test_date} 大盘系数:")
        coeff = calc.calculate_major_coefficient(test_date)
        print(f"   大盘系数: {coeff['major_coefficient']}")
        print(f"   上涨: {coeff['up_count']}, 下跌: {coeff['down_count']}")
        
        print(f"\n2. 涨跌统计:")
        stats = calc.get_up_down_stats(test_date)
        print(f"   上涨: {stats['up']}, 下跌: {stats['down']}, 涨停: {stats['limit_up']}")
        
        print("\n" + "=" * 60)
        print("Test completed!")
        print("=" * 60)
        
    except Exception as e:
        print(f"Test failed: {e}")
        import traceback
        traceback.print_exc()
