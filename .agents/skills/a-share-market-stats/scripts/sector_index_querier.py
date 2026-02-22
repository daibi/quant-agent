#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
板块指数查询模块 (Skill 版本)

功能：
1. 查询同花顺板块指数日线数据
2. 获取昨日涨停表现（883900指数）
3. 查询热门板块涨跌幅

使用示例：
    from sector_index_querier import SectorIndexQuerier
    from _shared import TushareClient
    
    client = TushareClient()
    querier = SectorIndexQuerier(tushare_pro=client.pro)
    
    # 获取昨日涨停表现
    perf = querier.get_limit_up_sector_performance('20260220')
"""

import sys
import time
from pathlib import Path
from typing import Optional, Dict

import pandas as pd

# 添加 _shared 到路径
_shared_path = Path(__file__).parent.parent.parent / "_shared"
if str(_shared_path) not in sys.path:
    sys.path.insert(0, str(_shared_path))


class SectorIndexQuerier:
    """
    板块指数查询器
    
    封装同花顺板块指数相关接口，以及大盘指数查询。
    """
    
    # 常用板块代码
    SECTOR_CODES = {
        'limit_up': '883900.TI',      # 昨日涨停
        'limit_up_bak': '880006.TI',  # 昨日涨停（备用）
        'chi_next': '883958.TI',      # 创业板综
        'star_market': '883983.TI',   # 科创50
    }
    
    # 大盘指数代码
    INDEX_CODES = {
        'sh': '000001.SH',    # 上证指数
        'sz': '399001.SZ',    # 深证成指
        'cy': '399006.SZ',    # 创业板指
        'kc': '000688.SH',    # 科创50
        'hs300': '000300.SH', # 沪深300
    }
    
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
    
    def get_sector_daily(
        self, 
        ts_code: str, 
        trade_date: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> pd.DataFrame:
        """
        获取板块指数日线数据
        
        Args:
            ts_code: 板块代码，如 '883900.TI'
            trade_date: 特定日期（YYYYMMDD）
            start_date: 开始日期（与end_date一起使用）
            end_date: 结束日期
            
        Returns:
            DataFrame with sector index data
        """
        if self.pro is None:
            raise ValueError("Tushare Pro API not initialized")
        
        try:
            params = {'ts_code': ts_code}
            
            if trade_date:
                params['trade_date'] = trade_date
            elif start_date and end_date:
                params['start_date'] = start_date
                params['end_date'] = end_date
            
            df = self._rate_limited_call(self.pro.ths_daily, **params)
            
            if df is not None and not df.empty:
                return df
            return pd.DataFrame()
            
        except Exception as e:
            print(f"[SectorIndex] Error fetching {ts_code}: {e}")
            return pd.DataFrame()
    
    def get_limit_up_sector_performance(self, trade_date: str) -> Dict:
        """
        获取昨日涨停板块表现（883900指数）
        
        用于计算"昨日涨停表现"指标
        
        Args:
            trade_date: 交易日期
            
        Returns:
            {
                'change_pct': 涨跌幅(%),
                'close': 收盘价,
                'open': 开盘价,
                'high': 最高价,
                'low': 最低价
            }
        """
        # 尝试两个代码
        for code in ['883900.TI', '880006.TI']:
            df = self.get_sector_daily(code, trade_date=trade_date)
            
            if not df.empty:
                # 获取涨跌幅
                if 'pct_change' in df.columns:
                    change_pct = float(df['pct_change'].iloc[0])
                elif 'close' in df.columns and 'pre_close' in df.columns:
                    close = float(df['close'].iloc[0])
                    pre_close = float(df['pre_close'].iloc[0])
                    change_pct = round((close / pre_close - 1) * 100, 2)
                else:
                    continue
                
                return {
                    'ts_code': code,
                    'trade_date': trade_date,
                    'change_pct': change_pct,
                    'close': float(df['close'].iloc[0]) if 'close' in df.columns else 0,
                    'open': float(df['open'].iloc[0]) if 'open' in df.columns else 0,
                    'high': float(df['high'].iloc[0]) if 'high' in df.columns else 0,
                    'low': float(df['low'].iloc[0]) if 'low' in df.columns else 0
                }
        
        # 未找到数据
        return {
            'ts_code': None,
            'trade_date': trade_date,
            'change_pct': 0.0,
            'close': 0,
            'open': 0,
            'high': 0,
            'low': 0
        }
    
    def get_index_daily(
        self, 
        ts_code: str,
        trade_date: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> pd.DataFrame:
        """
        获取大盘指数日线数据
        
        Args:
            ts_code: 指数代码，如 '000001.SH'
            trade_date: 特定日期
            start_date: 开始日期
            end_date: 结束日期
            
        Returns:
            DataFrame with index data
        """
        if self.pro is None:
            raise ValueError("Tushare Pro API not initialized")
        
        try:
            params = {'ts_code': ts_code}
            
            if trade_date:
                params['trade_date'] = trade_date
            elif start_date and end_date:
                params['start_date'] = start_date
                params['end_date'] = end_date
            
            df = self._rate_limited_call(self.pro.index_daily, **params)
            
            if df is not None and not df.empty:
                return df
            return pd.DataFrame()
            
        except Exception as e:
            print(f"[Index] Error fetching {ts_code}: {e}")
            return pd.DataFrame()
    
    def get_sh_index(self, trade_date: str) -> Dict:
        """
        获取上证指数数据（便捷方法）
        
        Args:
            trade_date: 交易日期
            
        Returns:
            {
                'close': 收盘价,
                'open': 开盘价,
                'high': 最高价,
                'low': 最低价,
                'pct_change': 涨跌幅
            }
        """
        df = self.get_index_daily(self.INDEX_CODES['sh'], trade_date=trade_date)
        
        if not df.empty:
            return {
                'ts_code': self.INDEX_CODES['sh'],
                'trade_date': trade_date,
                'close': float(df['close'].iloc[0]),
                'open': float(df['open'].iloc[0]),
                'high': float(df['high'].iloc[0]),
                'low': float(df['low'].iloc[0]),
                'pct_change': float(df['pct_chg'].iloc[0]) if 'pct_chg' in df.columns else 0.0,
            }
        
        return {
            'ts_code': self.INDEX_CODES['sh'],
            'trade_date': trade_date,
            'close': 0.0,
            'open': 0.0,
            'high': 0.0,
            'low': 0.0,
            'pct_change': 0.0,
        }
    
    def get_sh_index_series(
        self, 
        start_date: str, 
        end_date: str
    ) -> pd.DataFrame:
        """
        获取上证指数时间序列
        
        Args:
            start_date: 开始日期
            end_date: 结束日期
            
        Returns:
            DataFrame with daily SH index data
        """
        df = self.get_index_daily(
            self.INDEX_CODES['sh'],
            start_date=start_date,
            end_date=end_date
        )
        
        if not df.empty:
            # 确保日期格式正确
            df['trade_date'] = df['trade_date'].astype(str)
            # 按日期排序
            df = df.sort_values('trade_date')
            return df[['trade_date', 'open', 'high', 'low', 'close', 'pct_chg']]
        
        return pd.DataFrame()
    
    def get_sector_performance_batch(
        self, 
        trade_date: str,
        sector_codes: Optional[list] = None
    ) -> pd.DataFrame:
        """
        批量获取多个板块的表现
        
        Args:
            trade_date: 交易日期
            sector_codes: 板块代码列表，None则使用常用板块
            
        Returns:
            DataFrame with all sectors data
        """
        if sector_codes is None:
            sector_codes = list(self.SECTOR_CODES.values())
        
        results = []
        for code in sector_codes:
            df = self.get_sector_daily(code, trade_date=trade_date)
            if not df.empty:
                df['ts_code'] = code
                results.append(df)
        
        if results:
            return pd.concat(results, ignore_index=True)
        return pd.DataFrame()


def create_querier(tushare_pro=None) -> SectorIndexQuerier:
    """创建查询器的便捷函数"""
    return SectorIndexQuerier(tushare_pro)


if __name__ == "__main__":
    # 测试代码
    from tushare_client import TushareClient
    
    print("=" * 60)
    print("Sector Index Querier Test (Skill Version)")
    print("=" * 60)
    
    try:
        client = TushareClient()
        querier = SectorIndexQuerier(tushare_pro=client.pro)
        
        test_date = '20250214'
        
        print(f"\n1. 获取 {test_date} 昨日涨停板块表现:")
        perf = querier.get_limit_up_sector_performance(test_date)
        print(f"   板块代码: {perf['ts_code']}")
        print(f"   涨跌幅: {perf['change_pct']}%")
        
        print("\n" + "=" * 60)
        print("Test completed!")
        print("=" * 60)
        
    except Exception as e:
        print(f"Test failed: {e}")
        import traceback
        traceback.print_exc()
