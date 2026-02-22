#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据缓存查询器

优先从本地 daily_data 数据库获取数据，减少 API 调用。
可以获取的数据：
- 上涨家数、涨停数、跌停数（基于 pct_chg 计算）
- 大盘系数（上涨家数 / 20）

仍需 API 获取的数据：
- 上证指数（000001.SH）
- 昨日涨停表现（883900.TI）
- 炸板率、大幅回撤（需要 limit_list_d 接口）
"""

import sys
from pathlib import Path
from typing import Optional, Dict, List
import sqlite3

import pandas as pd


class DataCacheQuerier:
    """
    数据缓存查询器
    
    优先从本地数据库缓存获取数据，减少对 Tushare API 的依赖。
    """
    
    def __init__(self, db_path: Optional[str] = None):
        """
        初始化
        
        Args:
            db_path: 数据库路径，默认使用项目根目录下的 data/daily_data.db
        """
        if db_path is None:
            project_root = Path(__file__).parent.parent.parent.parent
            db_path = project_root / "data" / "daily_data.db"
        
        self.db_path = Path(db_path)
    
    def _get_connection(self):
        """获取数据库连接"""
        return sqlite3.connect(self.db_path)
    
    def has_date_data(self, trade_date: str) -> bool:
        """
        检查某日是否有日线数据缓存
        
        Args:
            trade_date: 交易日期
            
        Returns:
            是否有数据
        """
        with self._get_connection() as conn:
            cursor = conn.execute(
                "SELECT COUNT(*) FROM daily_data WHERE trade_date=?",
                (trade_date,)
            )
            count = cursor.fetchone()[0]
            return count > 0
    
    def get_market_stats(self, trade_date: str) -> Optional[Dict]:
        """
        获取市场统计指标（基于本地缓存的日线数据）
        
        Args:
            trade_date: 交易日期
            
        Returns:
            {
                'up_count': 上涨家数,
                'down_count': 下跌家数,
                'flat_count': 平盘家数,
                'total': 总家数,
                'major_coefficient': 大盘系数,
                'limit_up_estimate': 估算涨停数(>9.5%),
                'limit_down_estimate': 估算跌停数(<-9.5%)
            }
        """
        if not self.has_date_data(trade_date):
            return None
        
        with self._get_connection() as conn:
            # 上涨家数
            cursor = conn.execute(
                "SELECT COUNT(*) FROM daily_data WHERE trade_date=? AND pct_chg > 0",
                (trade_date,)
            )
            up_count = cursor.fetchone()[0]
            
            # 下跌家数
            cursor = conn.execute(
                "SELECT COUNT(*) FROM daily_data WHERE trade_date=? AND pct_chg < 0",
                (trade_date,)
            )
            down_count = cursor.fetchone()[0]
            
            # 平盘家数
            cursor = conn.execute(
                "SELECT COUNT(*) FROM daily_data WHERE trade_date=? AND pct_chg = 0",
                (trade_date,)
            )
            flat_count = cursor.fetchone()[0]
            
            # 总数（排除指数）
            cursor = conn.execute(
                "SELECT COUNT(*) FROM daily_data WHERE trade_date=? AND ts_code NOT LIKE '%.SH' AND ts_code NOT LIKE '%.SZ'",
                (trade_date,)
            )
            # 重新计算总数（包含所有）
            cursor = conn.execute(
                "SELECT COUNT(*) FROM daily_data WHERE trade_date=?",
                (trade_date,)
            )
            total = cursor.fetchone()[0]
            
            # 估算涨停数（>9.5%，排除ST股可能不准确）
            cursor = conn.execute(
                "SELECT COUNT(*) FROM daily_data WHERE trade_date=? AND pct_chg > 9.5",
                (trade_date,)
            )
            limit_up_estimate = cursor.fetchone()[0]
            
            # 估算跌停数（<-9.5%）
            cursor = conn.execute(
                "SELECT COUNT(*) FROM daily_data WHERE trade_date=? AND pct_chg < -9.5",
                (trade_date,)
            )
            limit_down_estimate = cursor.fetchone()[0]
            
            # 大盘系数
            major_coefficient = round(up_count / 20, 2)
            
            return {
                'up_count': up_count,
                'down_count': down_count,
                'flat_count': flat_count,
                'total': total,
                'major_coefficient': major_coefficient,
                'limit_up_estimate': limit_up_estimate,
                'limit_down_estimate': limit_down_estimate,
                'source': 'cache'  # 标记数据来源
            }
    
    def get_sh_index(self, trade_date: str) -> Optional[Dict]:
        """
        获取上证指数数据（从本地缓存）
        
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
        with self._get_connection() as conn:
            df = pd.read_sql_query(
                """SELECT open, high, low, close, pct_chg as pct_change 
                   FROM daily_data 
                   WHERE trade_date=? AND ts_code='000001.SH'""",
                conn, params=(trade_date,)
            )
            
            if df.empty:
                return None
            
            row = df.iloc[0]
            return {
                'close': float(row['close']),
                'open': float(row['open']),
                'high': float(row['high']),
                'low': float(row['low']),
                'pct_change': float(row['pct_change']) if pd.notna(row['pct_change']) else 0.0,
                'source': 'cache'
            }
    
    def get_date_range(self) -> tuple:
        """
        获取缓存数据的日期范围
        
        Returns:
            (min_date, max_date)
        """
        with self._get_connection() as conn:
            cursor = conn.execute(
                "SELECT MIN(trade_date), MAX(trade_date) FROM daily_data"
            )
            row = cursor.fetchone()
            return (row[0], row[1]) if row else (None, None)
    
    def get_cache_stats(self) -> Dict:
        """
        获取缓存统计信息
        
        Returns:
            {
                'total_records': 总记录数,
                'date_range': 日期范围,
                'stock_count': 股票数量
            }
        """
        with self._get_connection() as conn:
            # 总记录数
            cursor = conn.execute("SELECT COUNT(*) FROM daily_data")
            total = cursor.fetchone()[0]
            
            # 日期范围
            cursor = conn.execute(
                "SELECT MIN(trade_date), MAX(trade_date) FROM daily_data"
            )
            min_date, max_date = cursor.fetchone()
            
            # 不同股票数量
            cursor = conn.execute(
                "SELECT COUNT(DISTINCT ts_code) FROM daily_data"
            )
            stock_count = cursor.fetchone()[0]
            
            return {
                'total_records': total,
                'date_range': (min_date, max_date),
                'stock_count': stock_count
            }


def create_querier(db_path: Optional[str] = None) -> DataCacheQuerier:
    """创建查询器的便捷函数"""
    return DataCacheQuerier(db_path)


if __name__ == "__main__":
    # 测试代码
    print("=" * 60)
    print("Data Cache Querier Test")
    print("=" * 60)
    
    querier = DataCacheQuerier()
    
    # 检查缓存统计
    stats = querier.get_cache_stats()
    print(f"\n缓存统计:")
    print(f"  总记录数: {stats['total_records']:,}")
    print(f"  日期范围: {stats['date_range'][0]} ~ {stats['date_range'][1]}")
    print(f"  股票数量: {stats['stock_count']}")
    
    # 测试某日数据
    test_date = '20250218'
    print(f"\n测试日期: {test_date}")
    
    if querier.has_date_data(test_date):
        print("  有缓存数据")
        
        # 市场统计
        stats = querier.get_market_stats(test_date)
        if stats:
            print(f"\n  市场统计:")
            print(f"    上涨: {stats['up_count']}, 下跌: {stats['down_count']}, 平盘: {stats['flat_count']}")
            print(f"    大盘系数: {stats['major_coefficient']}")
            print(f"    估算涨停: {stats['limit_up_estimate']}, 估算跌停: {stats['limit_down_estimate']}")
        
        # 上证指数
        sh_index = querier.get_sh_index(test_date)
        if sh_index:
            print(f"\n  上证指数:")
            print(f"    收盘: {sh_index['close']:.2f}, 涨跌: {sh_index['pct_change']:.2f}%")
        else:
            print("\n  上证指数: 无缓存数据")
    else:
        print("  无缓存数据")
    
    print("\n" + "=" * 60)
    print("Test completed!")
    print("=" * 60)
