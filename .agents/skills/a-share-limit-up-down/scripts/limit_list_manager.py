#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
涨跌停数据管理模块 (Skill 版本)

功能：
1. 获取每日涨停、跌停、炸板股票列表
2. 计算炸板率、封板率
3. 分析连板数、封板金额等指标

使用示例：
    from limit_list_manager import LimitListManager
    from _shared import TushareClient
    
    client = TushareClient()
    lm = LimitListManager(tushare_pro=client.pro)
    
    # 获取涨停股
    limit_up = lm.get_limit_up_stocks('20260220')
    
    # 计算炸板率
    broken_rate = lm.calculate_broken_rate('20260220')
"""

import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, List, Dict

import pandas as pd

# 添加 _shared 到路径
_shared_path = Path(__file__).parent.parent.parent / "_shared"
if str(_shared_path) not in sys.path:
    sys.path.insert(0, str(_shared_path))


class LimitListManager:
    """
    涨跌停数据管理器（带缓存）
    
    封装 Tushare 的 limit_list_d 接口，提供涨跌停相关数据分析。
    优先使用本地缓存，减少 API 调用。
    
    数据获取优先级：
    1. 本地 limit_list_cache 缓存
    2. Tushare API (limit_list_d)
    """
    
    def __init__(self, tushare_pro=None, use_cache: bool = True):
        """
        初始化
        
        Args:
            tushare_pro: Tushare Pro API 实例
            use_cache: 是否使用缓存（默认True）
        """
        self.pro = tushare_pro
        self.use_cache = use_cache
        self.last_call_time = 0
        self.min_interval = 0.3  # API调用间隔限制
        
        # 初始化缓存管理器
        if use_cache:
            from limit_list_cache import LimitListCacheManager
            self.cache = LimitListCacheManager()
    
    def _rate_limited_call(self, func, **kwargs):
        """带频率限制的API调用"""
        elapsed = time.time() - self.last_call_time
        if elapsed < self.min_interval:
            time.sleep(self.min_interval - elapsed)
        
        result = func(**kwargs)
        self.last_call_time = time.time()
        return result
    
    def get_limit_list(self, trade_date: str, use_cache: Optional[bool] = None) -> pd.DataFrame:
        """
        获取每日涨跌停列表（优先使用缓存）
        
        Args:
            trade_date: 交易日期 (YYYYMMDD)
            use_cache: 是否使用缓存（默认使用初始化时的设置）
            
        Returns:
            DataFrame with columns including:
            - ts_code: 股票代码
            - name: 股票名称
            - limit: 涨停/跌停/炸板标识 (U=涨停, D=跌停, Z=炸板)
            - limit_amount: 封单金额（元）
            - turnover_rate: 换手率
            - fd_amount: 封单金额
            - first_time: 首次封板时间
            - last_time: 最后封板时间
        """
        if use_cache is None:
            use_cache = self.use_cache
        
        # 尝试从缓存获取
        if use_cache and hasattr(self, 'cache'):
            if self.cache.has_date_data(trade_date):
                df = self.cache.get_limit_list(trade_date)
                # 缓存使用 limit_type 列，需要重命名为 limit 以保持与API一致
                if not df.empty and 'limit_type' in df.columns:
                    df = df.rename(columns={'limit_type': 'limit'})
                return df
        
        # 从 API 获取
        if self.pro is None:
            raise ValueError("Tushare Pro API not initialized")
        
        try:
            df = self._rate_limited_call(
                self.pro.limit_list_d,
                trade_date=trade_date
            )
            
            if df is not None and not df.empty:
                # 保存到缓存
                if use_cache and hasattr(self, 'cache'):
                    self.cache.save_limit_list(df, trade_date)
                return df
            return pd.DataFrame()
            
        except Exception as e:
            print(f"[LimitList] Error fetching {trade_date}: {e}")
            return pd.DataFrame()
    
    def get_limit_up_stocks(self, trade_date: str) -> pd.DataFrame:
        """
        获取涨停股票列表
        
        Args:
            trade_date: 交易日期
            
        Returns:
            DataFrame with limit='U' stocks
        """
        df = self.get_limit_list(trade_date)
        if df.empty or 'limit' not in df.columns:
            return pd.DataFrame()
        return df[df['limit'] == 'U'].copy()
    
    def get_limit_down_stocks(self, trade_date: str) -> pd.DataFrame:
        """
        获取跌停股票列表
        
        Args:
            trade_date: 交易日期
            
        Returns:
            DataFrame with limit='D' stocks
        """
        df = self.get_limit_list(trade_date)
        if df.empty or 'limit' not in df.columns:
            return pd.DataFrame()
        return df[df['limit'] == 'D'].copy()
    
    def get_broken_stocks(self, trade_date: str) -> pd.DataFrame:
        """
        获取炸板股票列表
        
        Args:
            trade_date: 交易日期
            
        Returns:
            DataFrame with limit='Z' stocks
        """
        df = self.get_limit_list(trade_date)
        if df.empty or 'limit' not in df.columns:
            return pd.DataFrame()
        return df[df['limit'] == 'Z'].copy()
    
    def get_limit_up_down_counts(self, trade_date: str, use_cache: Optional[bool] = None) -> Dict[str, int]:
        """
        获取涨跌停家数统计（优先使用缓存）
        
        Args:
            trade_date: 交易日期
            use_cache: 是否使用缓存
            
        Returns:
            {'limit_up': 涨停数, 'limit_down': 跌停数, 'broken': 炸板数}
        """
        if use_cache is None:
            use_cache = self.use_cache
        
        # 尝试从缓存直接获取统计
        if use_cache and hasattr(self, 'cache'):
            if self.cache.has_date_data(trade_date):
                return self.cache.get_limit_counts(trade_date)
        
        # 从列表计算
        df = self.get_limit_list(trade_date, use_cache=use_cache)
        
        if df.empty or 'limit' not in df.columns:
            return {'limit_up': 0, 'limit_down': 0, 'broken': 0}
        
        return {
            'limit_up': len(df[df['limit'] == 'U']),
            'limit_down': len(df[df['limit'] == 'D']),
            'broken': len(df[df['limit'] == 'Z'])
        }
    
    def calculate_broken_rate(self, trade_date: str, use_cache: Optional[bool] = None) -> Dict[str, float]:
        """
        计算炸板率（优先使用缓存）
        
        炸板率 = 炸板数 / (涨停数 + 炸板数)
        
        Args:
            trade_date: 交易日期
            use_cache: 是否使用缓存
            
        Returns:
            {
                'broken_rate': 炸板率(%),
                'broken_count': 炸板数,
                'limit_up_count': 涨停数,
                'touched_count': 触及涨停总数
            }
        """
        if use_cache is None:
            use_cache = self.use_cache
        
        # 尝试从缓存直接获取
        if use_cache and hasattr(self, 'cache'):
            if self.cache.has_date_data(trade_date):
                return self.cache.get_broken_rate(trade_date)
        
        # 从列表计算
        df = self.get_limit_list(trade_date, use_cache=use_cache)
        
        if df.empty or 'limit' not in df.columns:
            return {
                'broken_rate': 0.0,
                'broken_count': 0,
                'limit_up_count': 0,
                'touched_count': 0
            }
        
        limit_up = len(df[df['limit'] == 'U'])
        broken = len(df[df['limit'] == 'Z'])
        touched = limit_up + broken
        
        if touched == 0:
            return {
                'broken_rate': 0.0,
                'broken_count': 0,
                'limit_up_count': 0,
                'touched_count': 0
            }
        
        broken_rate = round((broken / touched) * 100, 2)
        
        return {
            'broken_rate': broken_rate,
            'broken_count': broken,
            'limit_up_count': limit_up,
            'touched_count': touched
        }
    
    def get_continuous_limit_up(self, trade_date: str, min_continuous: int = 2) -> pd.DataFrame:
        """
        获取连板股票列表（需要日线数据配合计算）
        
        注意：此方法仅返回当日涨停股票，连板数需要通过其他方式计算
        
        Args:
            trade_date: 交易日期
            min_continuous: 最小连板数
            
        Returns:
            DataFrame with continuous limit up stocks
        """
        # 基础版本只返回当日涨停，连板统计需要结合日线历史数据
        df = self.get_limit_up_stocks(trade_date)
        
        # 如果数据中有连板数字段，直接使用
        if not df.empty and 'limit_times' in df.columns:
            return df[df['limit_times'] >= min_continuous].copy()
        
        return df
    
    def analyze_limit_up_amount(self, trade_date: str) -> Dict[str, float]:
        """
        分析涨停股封单金额
        
        Args:
            trade_date: 交易日期
            
        Returns:
            {
                'total_amount': 总封单金额(亿元),
                'avg_amount': 平均封单金额(万元),
                'max_amount': 最大封单金额(亿元)
            }
        """
        df = self.get_limit_up_stocks(trade_date)
        
        if df.empty:
            return {
                'total_amount': 0.0,
                'avg_amount': 0.0,
                'max_amount': 0.0
            }
        
        # 封单金额字段可能为 fd_amount 或 limit_amount
        amount_col = None
        for col in ['fd_amount', 'limit_amount', 'amount']:
            if col in df.columns:
                amount_col = col
                break
        
        if amount_col is None:
            return {
                'total_amount': 0.0,
                'avg_amount': 0.0,
                'max_amount': 0.0
            }
        
        amounts = df[amount_col].fillna(0)
        
        return {
            'total_amount': round(amounts.sum() / 1e8, 2),  # 亿元
            'avg_amount': round(amounts.mean() / 1e4, 2),   # 万元
            'max_amount': round(amounts.max() / 1e8, 2)     # 亿元
        }


class LimitUpAnalyzer:
    """
    涨停深度分析器
    
    分析涨停股的历史表现、盈亏情况等。
    """
    
    def __init__(self, tushare_pro=None, daily_db_path: Optional[str] = None):
        """
        初始化
        
        Args:
            tushare_pro: Tushare Pro API
            daily_db_path: 日线数据库路径
        """
        self.pro = tushare_pro
        self.limit_manager = LimitListManager(tushare_pro)
        
        if daily_db_path is None:
            project_root = Path(__file__).parent.parent.parent.parent.parent
            daily_db_path = project_root / "data" / "daily_data.db"
        self.daily_db_path = Path(daily_db_path)
    
    def get_yesterday_limit_stocks(self, trade_date: str, include_broken: bool = True) -> List[str]:
        """
        获取昨日涨停股票列表（默认包含炸板股，与 sentiment-monitor 保持一致）
        
        Args:
            trade_date: 今日日期
            include_broken: 是否包含昨日炸板股（Z），默认为True
            
        Returns:
            昨日涨停股票代码列表
        """
        # 需要交易日历来获取昨日
        sys.path.insert(0, str(Path(__file__).parent.parent.parent / "a-share-trade-calendar" / "scripts"))
        from trade_calendar_manager import TradeCalendarManager
        
        cal = TradeCalendarManager(tushare_pro=self.pro)
        yesterday = cal.get_previous_trading_day(trade_date)
        
        if yesterday is None:
            return []
        
        # 获取昨日涨跌停列表
        df = self.limit_manager.get_limit_list(yesterday)
        if df.empty or 'limit' not in df.columns:
            return []
        
        # 统一逻辑：包含涨停(U)和炸板(Z)，与 sentiment-monitor 保持一致
        if include_broken:
            df_limit = df[df['limit'].isin(['U', 'Z'])]
        else:
            df_limit = df[df['limit'] == 'U']
        
        if df_limit.empty:
            return []
        
        return df_limit['ts_code'].tolist()
    
    def analyze_yesterday_limit_performance(
        self, 
        trade_date: str,
        return_detail: bool = False
    ) -> Dict:
        """
        分析昨日涨停股今日表现
        
        用于计算"昨日涨停表现"指标（同花顺883900板块）
        
        Args:
            trade_date: 今日日期
            return_detail: 是否返回详细数据
            
        Returns:
            {
                'avg_change': 平均涨跌幅(%),
                'up_count': 上涨家数,
                'down_count': 下跌家数,
                'limit_up_count': 继续涨停家数,
                'limit_down_count': 跌停家数
            }
        """
        import sqlite3
        
        # 获取昨日涨停股
        yesterday_limit_stocks = self.get_yesterday_limit_stocks(trade_date)
        
        if not yesterday_limit_stocks:
            return {
                'avg_change': 0.0,
                'up_count': 0,
                'down_count': 0,
                'limit_up_count': 0,
                'limit_down_count': 0,
                'detail': pd.DataFrame() if return_detail else None
            }
        
        # 从日线数据库获取今日数据
        try:
            with sqlite3.connect(self.daily_db_path) as conn:
                placeholders = ','.join(['?' for _ in yesterday_limit_stocks])
                query = f"""
                    SELECT ts_code, pct_chg, close, pre_close
                    FROM daily_data 
                    WHERE trade_date = ? AND ts_code IN ({placeholders})
                """
                df = pd.read_sql_query(
                    query, 
                    conn, 
                    params=[trade_date] + yesterday_limit_stocks
                )
        except Exception as e:
            print(f"[LimitUpAnalyzer] Error querying daily data: {e}")
            return {
                'avg_change': 0.0,
                'up_count': 0,
                'down_count': 0,
                'limit_up_count': 0,
                'limit_down_count': 0,
                'detail': pd.DataFrame() if return_detail else None
            }
        
        if df.empty:
            return {
                'avg_change': 0.0,
                'up_count': 0,
                'down_count': 0,
                'limit_up_count': 0,
                'limit_down_count': 0,
                'detail': pd.DataFrame() if return_detail else None
            }
        
        # 统计
        avg_change = df['pct_chg'].mean()
        up_count = len(df[df['pct_chg'] > 0])
        down_count = len(df[df['pct_chg'] < 0])
        
        # 检查今日涨跌停（需要从limit_list获取）
        today_limit = self.limit_manager.get_limit_up_down_counts(trade_date)
        
        # 计算继续涨停的家数（昨日涨停且今日涨停）
        today_limit_up = self.limit_manager.get_limit_up_stocks(trade_date)
        if not today_limit_up.empty:
            continue_limit = len(set(df['ts_code']) & set(today_limit_up['ts_code']))
        else:
            continue_limit = 0
        
        result = {
            'avg_change': round(avg_change, 2),
            'up_count': up_count,
            'down_count': down_count,
            'limit_up_count': continue_limit,
            'limit_down_count': today_limit['limit_down'],
            'total_count': len(df)
        }
        
        if return_detail:
            result['detail'] = df
        
        return result
    
    def calculate_big_pullback(
        self, 
        trade_date: str, 
        threshold: float = 7.0
    ) -> Dict:
        """
        计算大幅回撤
        
        大幅回撤 = 昨天涨停股今天从涨停价回撤超过阈值的占比
        
        公式: 大幅回撤 = 回撤>7%的股票数 / 昨日涨停股票总数 * 50
        
        Args:
            trade_date: 今日日期
            threshold: 回撤阈值(%)
            
        Returns:
            {
                'big_pullback': 大幅回撤值,
                'pullback_ratio': 回撤占比(%),
                'yesterday_limit': 昨日涨停总数,
                'pullback_count': 回撤超过阈值的数量
            }
        """
        import sqlite3
        
        # 获取昨日涨停股
        yesterday_limit_stocks = self.get_yesterday_limit_stocks(trade_date)
        yesterday_limit_count = len(yesterday_limit_stocks)
        
        if yesterday_limit_count == 0:
            return {
                'big_pullback': 0.0,
                'pullback_ratio': 0.0,
                'yesterday_limit': 0,
                'pullback_count': 0
            }
        
        # 获取今日数据
        try:
            with sqlite3.connect(self.daily_db_path) as conn:
                placeholders = ','.join(['?' for _ in yesterday_limit_stocks])
                query = f"""
                    SELECT ts_code, pre_close, low, close
                    FROM daily_data 
                    WHERE trade_date = ? AND ts_code IN ({placeholders})
                """
                df = pd.read_sql_query(
                    query, 
                    conn, 
                    params=[trade_date] + yesterday_limit_stocks
                )
        except Exception as e:
            print(f"[LimitUpAnalyzer] Error: {e}")
            return {
                'big_pullback': 0.0,
                'pullback_ratio': 0.0,
                'yesterday_limit': yesterday_limit_count,
                'pullback_count': 0
            }
        
        if df.empty:
            return {
                'big_pullback': 0.0,
                'pullback_ratio': 0.0,
                'yesterday_limit': yesterday_limit_count,
                'pullback_count': 0
            }
        
        # 计算每只股票的回撤 (从昨天收盘价/涨停价到今天最低价)
        max_pullbacks = []
        for _, row in df.iterrows():
            yesterday_close = row['pre_close']  # 昨天收盘价（涨停价）
            today_low = row['low']
            if yesterday_close > 0:
                max_pullback = (yesterday_close - today_low) / yesterday_close * 100
                max_pullbacks.append(max_pullback)
        
        # 统计回撤超过阈值的股票
        total_with_data = len(max_pullbacks)
        count_threshold = sum(1 for p in max_pullbacks if p >= threshold)
        ratio = (count_threshold / total_with_data * 100) if total_with_data > 0 else 0
        
        # 大幅回撤值 = 占比 * 50 / 100
        big_pullback = round(ratio * 50 / 100, 2)
        
        return {
            'big_pullback': big_pullback,
            'pullback_ratio': round(ratio, 2),
            'yesterday_limit': yesterday_limit_count,
            'pullback_count': count_threshold,
            'total_with_data': total_with_data
        }


def create_manager(tushare_pro=None) -> LimitListManager:
    """创建管理器的便捷函数"""
    return LimitListManager(tushare_pro)


if __name__ == "__main__":
    # 测试代码
    from tushare_client import TushareClient
    
    print("=" * 60)
    print("Limit List Manager Test (Skill Version)")
    print("=" * 60)
    
    try:
        client = TushareClient()
        lm = LimitListManager(tushare_pro=client.pro)
        
        # 测试数据
        test_date = '20250214'
        
        print(f"\n1. 获取 {test_date} 涨跌停数据:")
        counts = lm.get_limit_up_down_counts(test_date)
        print(f"   涨停: {counts['limit_up']}, 跌停: {counts['limit_down']}, 炸板: {counts['broken']}")
        
        print(f"\n2. 计算炸板率:")
        broken = lm.calculate_broken_rate(test_date)
        print(f"   炸板率: {broken['broken_rate']}%, 炸板数: {broken['broken_count']}")
        
        print(f"\n3. 涨停股封单分析:")
        amount = lm.analyze_limit_up_amount(test_date)
        print(f"   总封单: {amount['total_amount']}亿, 平均: {amount['avg_amount']}万")
        
        # 测试分析器
        print(f"\n4. 分析器测试:")
        analyzer = LimitUpAnalyzer(tushare_pro=client.pro)
        perf = analyzer.analyze_yesterday_limit_performance(test_date)
        print(f"   昨日涨停今日平均涨幅: {perf['avg_change']}%")
        
        print("\n" + "=" * 60)
        print("Test completed!")
        print("=" * 60)
        
    except Exception as e:
        print(f"Test failed: {e}")
        import traceback
        traceback.print_exc()
