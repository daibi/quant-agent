#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
新高股票计算模块 (Skill 版本)

功能：
1. 计算百日新高（92%阈值）
2. 计算52周新高
3. 统计新增新高股票

使用示例：
    from new_high_calculator import NewHighCalculator
    from _shared import TushareClient
    
    client = TushareClient()
    calc = NewHighCalculator(tushare_pro=client.pro)
    
    # 计算单日百日新高
    df = calc.calculate_new_high_92('20260220')
    
    # 计算时间序列
    df_series = calc.calculate_series('20260101', '20260220')
"""

import sys
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict

import pandas as pd
import numpy as np

# 添加 _shared 到路径
_shared_path = Path(__file__).parent.parent.parent / "_shared"
if str(_shared_path) not in sys.path:
    sys.path.insert(0, str(_shared_path))


class NewHighCalculator:
    """
    新高股票计算器
    
    基于日线数据计算各种新高指标。
    """
    
    # 百日新高阈值
    NEW_HIGH_92_THRESHOLD = 0.92
    
    def __init__(self, tushare_pro=None, db_path: Optional[str] = None):
        """
        初始化
        
        Args:
            tushare_pro: Tushare Pro API（用于获取交易日历）
            db_path: 日线数据库路径
        """
        self.pro = tushare_pro
        
        if db_path is None:
            project_root = Path(__file__).parent.parent.parent.parent.parent
            db_path = project_root / "data" / "daily_data.db"
        self.db_path = Path(db_path)
    
    def _get_trading_dates(self, end_date: str, n_days: int) -> List[str]:
        """
        获取交易日列表
        
        Args:
            end_date: 结束日期
            n_days: 获取前N个交易日
            
        Returns:
            交易日列表（升序）
        """
        # 动态导入避免循环依赖
        sys.path.insert(0, str(Path(__file__).parent.parent.parent / "a-share-trade-calendar" / "scripts"))
        from trade_calendar_manager import TradeCalendarManager
        
        cal = TradeCalendarManager(tushare_pro=self.pro)
        dates = cal.get_last_n_trading_days(n_days, end_date)
        return sorted(dates)  # 升序排列
    
    def _check_stock_new_high_92(
        self, 
        conn, 
        ts_code: str, 
        trade_date: str,
        last_5d_dates: List[str], 
        prev_100d_dates: List[str]
    ) -> Optional[Dict]:
        """
        检查单个股票是否满足百日新高(92%阈值)条件
        
        条件：
        1. 最近5天最高价 >= 这5天之前100天最高价 * 0.999
        2. 当日收盘价 >= 最近5天最高价 * 0.92
        
        Args:
            conn: SQLite连接
            ts_code: 股票代码
            trade_date: 交易日
            last_5d_dates: 最近5个交易日
            prev_100d_dates: 之前100个交易日
            
        Returns:
            dict or None
        """
        try:
            # 查询最近5个交易日的数据
            placeholders_5d = ','.join(['?' for _ in last_5d_dates])
            df5 = pd.read_sql_query(
                f"""SELECT trade_date, high, close FROM daily_data 
                    WHERE ts_code=? AND trade_date IN ({placeholders_5d})
                    ORDER BY trade_date DESC""",
                conn, params=[ts_code] + last_5d_dates
            )
            
            if df5.empty or trade_date not in df5['trade_date'].values:
                return None
            
            # 必须至少有5个交易日的数据
            if len(df5) < 5:
                return None
            
            close = df5[df5['trade_date'] == trade_date]['close'].iloc[0]
            high_5d = df5['high'].max()
            
            # 查询这5天之前100个交易日的最高价
            if prev_100d_dates:
                placeholders_100d = ','.join(['?' for _ in prev_100d_dates])
                df100 = pd.read_sql_query(
                    f"""SELECT MAX(high) as max_high FROM daily_data 
                        WHERE ts_code=? AND trade_date IN ({placeholders_100d})""",
                    conn, params=[ts_code] + prev_100d_dates
                )
                high_100d_before = df100['max_high'].iloc[0] if not df100.empty and pd.notna(df100['max_high'].iloc[0]) else high_5d * 0.99
            else:
                high_100d_before = high_5d * 0.99
            
            # 判断是否满足条件
            is_new_high = high_5d >= high_100d_before * 0.999
            no_pullback = close >= high_5d * self.NEW_HIGH_92_THRESHOLD
            
            if is_new_high and no_pullback:
                return {
                    'ts_code': ts_code,
                    'trade_date': trade_date,
                    'close': close,
                    'high_5d': high_5d,
                    'high_100d_before': high_100d_before,
                    'pullback_ratio': round((high_5d - close) / high_5d * 100, 2)
                }
            return None
            
        except Exception as e:
            return None
    
    def calculate_new_high_92_for_date(
        self, 
        trade_date: str,
        stocks: Optional[List[str]] = None
    ) -> pd.DataFrame:
        """
        计算单日百日新高股票
        
        Args:
            trade_date: 交易日期
            stocks: 股票列表，None则使用数据库中的所有股票
            
        Returns:
            DataFrame with new high stocks
        """
        if not self.db_path.exists():
            print(f"[NewHigh] Database not found: {self.db_path}")
            return pd.DataFrame()
        
        with sqlite3.connect(self.db_path) as conn:
            # 获取股票列表
            if stocks is None:
                stocks = [r[0] for r in conn.execute('SELECT DISTINCT ts_code FROM daily_data').fetchall()]
            
            # 获取交易日
            last_5d_dates = self._get_trading_dates(trade_date, 5)
            if len(last_5d_dates) < 5:
                print(f"[NewHigh] Warning: {trade_date} 前5个交易日数据不足")
                return pd.DataFrame()
            
            # 获取前100个交易日
            earliest_5d = last_5d_dates[0]
            prev_100d_dates = self._get_trading_dates(earliest_5d, 100)
            # 排除 earliest_5d 本身
            if prev_100d_dates and prev_100d_dates[-1] == earliest_5d:
                prev_100d_dates = prev_100d_dates[:-1]
            
            print(f"[NewHigh] {trade_date}: 分析 {len(stocks)} 只股票")
            print(f"  5个交易日: {last_5d_dates}")
            print(f"  前100个交易日: {len(prev_100d_dates)}天")
            
            # 检查每只股票
            results = []
            total = len(stocks)
            
            for i, ts_code in enumerate(stocks):
                result = self._check_stock_new_high_92(
                    conn, ts_code, trade_date, last_5d_dates, prev_100d_dates
                )
                if result:
                    results.append(result)
                
                # 每1000只打印进度
                if (i + 1) % 1000 == 0:
                    print(f"  进度: {i+1}/{total}, 已找到 {len(results)} 只")
            
            print(f"[NewHigh] {trade_date}: 共 {len(results)} 只股票满足条件")
            
            if results:
                return pd.DataFrame(results)
            return pd.DataFrame()
    
    def calculate_series(
        self, 
        start_date: str, 
        end_date: str,
        mark_new_add: bool = True
    ) -> pd.DataFrame:
        """
        计算时间序列的百日新高
        
        Args:
            start_date: 开始日期
            end_date: 结束日期
            mark_new_add: 是否标记新增股票
            
        Returns:
            DataFrame with all new high records
        """
        # 获取交易日列表
        sys.path.insert(0, str(Path(__file__).parent.parent.parent / "a-share-trade-calendar" / "scripts"))
        from trade_calendar_manager import TradeCalendarManager
        
        cal = TradeCalendarManager(tushare_pro=self.pro)
        trading_dates = cal.get_trading_days_between(start_date, end_date)
        
        if not trading_dates:
            print("[NewHigh] Error: 无法获取交易日列表")
            return pd.DataFrame()
        
        # 需要多取一天作为基准
        first_date = trading_dates[0]
        prev_date = cal.get_previous_trading_day(first_date)
        all_dates = [prev_date] + trading_dates if prev_date else trading_dates
        
        print(f"\n[百日新高92%计算] {start_date} ~ {end_date}")
        print(f"  基准日: {prev_date}")
        print(f"  分析日: {len(trading_dates)} 天")
        
        # 获取所有股票
        with sqlite3.connect(self.db_path) as conn:
            stocks = [r[0] for r in conn.execute('SELECT DISTINCT ts_code FROM daily_data').fetchall()]
        
        print(f"  股票总数: {len(stocks)}")
        
        all_results = []
        prev_stocks = set()
        
        for i, date in enumerate(all_dates, 1):
            print(f"\n  [{i}/{len(all_dates)}] 计算 {date}:")
            df = self.calculate_new_high_92_for_date(date, stocks)
            
            if not df.empty:
                curr_stocks = set(df['ts_code'])
                
                # 如果不是基准日，标记新增股票
                if mark_new_add and i > 1:
                    new_add = curr_stocks - prev_stocks
                    df['is_new_add'] = df['ts_code'].apply(lambda x: 1 if x in new_add else 0)
                    all_results.append(df)
                    print(f"    新增: {len(new_add)}, 持续: {len(curr_stocks & prev_stocks)}, 总计: {len(curr_stocks)}")
                else:
                    df['is_new_add'] = 0
                    all_results.append(df)
                    print(f"    基准日共 {len(curr_stocks)} 只")
                
                prev_stocks = curr_stocks
            else:
                print(f"    无满足条件的股票")
                prev_stocks = set()
        
        if all_results:
            combined = pd.concat(all_results, ignore_index=True)
            print(f"\n[百日新高] 总计: {len(combined)} 条记录")
            return combined
        
        return pd.DataFrame()
    
    def get_new_high_count(self, trade_date: str, new_add_only: bool = True) -> int:
        """
        获取单日新高股票数量
        
        Args:
            trade_date: 交易日期
            new_add_only: 是否只统计新增的（排除持续新高的）
            
        Returns:
            新高股票数量
        """
        df = self.calculate_new_high_92_for_date(trade_date)
        
        if df.empty:
            return 0
        
        if new_add_only and 'is_new_add' in df.columns:
            return len(df[df['is_new_add'] == 1])
        return len(df)
    
    def get_continuous_new_high_days(self, ts_code: str, end_date: str, max_days: int = 10) -> int:
        """
        获取股票连续新高天数
        
        Args:
            ts_code: 股票代码
            end_date: 结束日期
            max_days: 最大回溯天数
            
        Returns:
            连续新高天数
        """
        # 获取日期序列
        dates = self._get_trading_dates(end_date, max_days)
        
        continuous_days = 0
        for date in reversed(dates):  # 从最近日期倒序检查
            df = self.calculate_new_high_92_for_date(date, [ts_code])
            if not df.empty:
                continuous_days += 1
            else:
                break
        
        return continuous_days


class NewHighQuery:
    """
    新高股票查询器
    
    用于快速查询新高股票列表。
    """
    
    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            project_root = Path(__file__).parent.parent.parent.parent.parent
            db_path = project_root / "data" / "daily_data.db"
        self.db_path = Path(db_path)
    
    def is_new_high(self, ts_code: str, trade_date: str, lookback: int = 100) -> bool:
        """
        检查股票是否在某日创新高
        
        简化版本：检查当日收盘价是否 >= 前lookback日最高价 * 0.92
        """
        if not self.db_path.exists():
            return False
        
        try:
            with sqlite3.connect(self.db_path) as conn:
                # 获取当日数据
                df_today = pd.read_sql_query(
                    """SELECT close, high FROM daily_data 
                       WHERE ts_code=? AND trade_date=?""",
                    conn, params=(ts_code, trade_date)
                )
                
                if df_today.empty:
                    return False
                
                today_close = df_today['close'].iloc[0]
                today_high = df_today['high'].iloc[0]
                
                # 获取历史最高价
                df_hist = pd.read_sql_query(
                    """SELECT MAX(high) as max_high FROM daily_data 
                       WHERE ts_code=? AND trade_date < ?
                       ORDER BY trade_date DESC LIMIT ?""",
                    conn, params=(ts_code, trade_date, lookback)
                )
                
                if df_hist.empty or pd.isna(df_hist['max_high'].iloc[0]):
                    return False
                
                hist_high = df_hist['max_high'].iloc[0]
                
                # 判断是否新高
                return today_high >= hist_high * 0.999 and today_close >= today_high * 0.92
                
        except Exception as e:
            return False


def create_calculator(tushare_pro=None, db_path: Optional[str] = None) -> NewHighCalculator:
    """创建计算器的便捷函数"""
    return NewHighCalculator(tushare_pro, db_path)


if __name__ == "__main__":
    # 测试代码
    from tushare_client import TushareClient
    
    print("=" * 60)
    print("New High Calculator Test (Skill Version)")
    print("=" * 60)
    
    try:
        client = TushareClient()
        calc = NewHighCalculator(tushare_pro=client.pro)
        
        # 测试单日计算
        test_date = '20250214'
        print(f"\n1. 计算 {test_date} 百日新高:")
        df = calc.calculate_new_high_92_for_date(test_date)
        
        if not df.empty:
            print(f"   满足条件: {len(df)} 只")
            print(f"\n   前5只:")
            print(df.head()[['ts_code', 'close', 'high_5d', 'pullback_ratio']].to_string(index=False))
        else:
            print("   无满足条件的股票")
        
        print("\n" + "=" * 60)
        print("Test completed!")
        print("=" * 60)
        
    except Exception as e:
        print(f"Test failed: {e}")
        import traceback
        traceback.print_exc()
