#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
涨跌停数据缓存模块

基于 Tushare limit_list_d 接口的涨跌停数据缓存。
数据从 2020 年开始，包含涨停、跌停、炸板准确数据。

接口文档: https://tushare.pro/document/2?doc_id=298
"""

import sys
from pathlib import Path
from typing import Optional, List, Dict
from datetime import datetime
import sqlite3

import pandas as pd


class LimitListCacheManager:
    """
    涨跌停数据缓存管理器
    
    管理 limit_list_d 接口数据的缓存，支持按交易日缓存。
    """
    
    def __init__(self, db_path: Optional[str] = None):
        """
        初始化缓存管理器
        
        Args:
            db_path: 数据库路径，默认使用项目根目录下的 data/daily_data.db
        """
        if db_path is None:
            project_root = Path(__file__).parent.parent.parent.parent.parent
            db_path = project_root / "data" / "daily_data.db"
        
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        
        self._init_database()
    
    def _init_database(self):
        """初始化缓存表结构"""
        with sqlite3.connect(self.db_path) as conn:
            # 涨跌停数据缓存表
            conn.execute("""
                CREATE TABLE IF NOT EXISTS limit_list_cache (
                    ts_code TEXT NOT NULL,
                    trade_date TEXT NOT NULL,
                    industry TEXT,
                    name TEXT,
                    close REAL,
                    pct_chg REAL,
                    amount REAL,
                    limit_amount REAL,
                    float_mv REAL,
                    total_mv REAL,
                    turnover_ratio REAL,
                    fd_amount REAL,
                    first_time TEXT,
                    last_time TEXT,
                    open_times INTEGER,
                    up_stat TEXT,
                    limit_times INTEGER,
                    limit_type TEXT,  -- U涨停 D跌停 Z炸板
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (ts_code, trade_date)
                )
            """)
            
            # 创建索引
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_limit_list_date 
                ON limit_list_cache(trade_date)
            """)
            
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_limit_list_type 
                ON limit_list_cache(trade_date, limit_type)
            """)
            
            conn.commit()
    
    def has_date_data(self, trade_date: str) -> bool:
        """
        检查某日是否有缓存数据
        
        Args:
            trade_date: 交易日期
            
        Returns:
            是否有缓存数据
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                "SELECT COUNT(*) FROM limit_list_cache WHERE trade_date=?",
                (trade_date,)
            )
            count = cursor.fetchone()[0]
            return count > 0
    
    def get_cached_dates(self, start_date: str, end_date: str) -> List[str]:
        """
        获取指定范围内已缓存的日期列表
        
        Args:
            start_date: 开始日期
            end_date: 结束日期
            
        Returns:
            已缓存的日期列表
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                """SELECT DISTINCT trade_date FROM limit_list_cache 
                   WHERE trade_date >= ? AND trade_date <= ?
                   ORDER BY trade_date""",
                (start_date, end_date)
            )
            return [row[0] for row in cursor.fetchall()]
    
    def get_limit_list(self, trade_date: str, limit_type: Optional[str] = None) -> pd.DataFrame:
        """
        获取某日的涨跌停列表
        
        Args:
            trade_date: 交易日期
            limit_type: 类型过滤 ('U'=涨停, 'D'=跌停, 'Z'=炸板, None=全部)
            
        Returns:
            DataFrame with limit list data
        """
        with sqlite3.connect(self.db_path) as conn:
            if limit_type:
                df = pd.read_sql_query(
                    """SELECT * FROM limit_list_cache 
                       WHERE trade_date=? AND limit_type=?
                       ORDER BY ts_code""",
                    conn, params=(trade_date, limit_type)
                )
            else:
                df = pd.read_sql_query(
                    """SELECT * FROM limit_list_cache 
                       WHERE trade_date=?
                       ORDER BY limit_type, ts_code""",
                    conn, params=(trade_date,)
                )
            return df
    
    def get_limit_counts(self, trade_date: str) -> Dict[str, int]:
        """
        获取涨跌停统计
        
        Args:
            trade_date: 交易日期
            
        Returns:
            {'limit_up': 涨停数, 'limit_down': 跌停数, 'broken': 炸板数}
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                """SELECT limit_type, COUNT(*) FROM limit_list_cache 
                   WHERE trade_date=? GROUP BY limit_type""",
                (trade_date,)
            )
            counts = {row[0]: row[1] for row in cursor.fetchall()}
            
            return {
                'limit_up': counts.get('U', 0),
                'limit_down': counts.get('D', 0),
                'broken': counts.get('Z', 0),
                'total': sum(counts.values())
            }
    
    def save_limit_list(self, df: pd.DataFrame, trade_date: str):
        """
        保存涨跌停数据到缓存
        
        Args:
            df: DataFrame with limit_list_d data
            trade_date: 交易日期
        """
        if df.empty:
            return
        
        # 确保列名映射正确
        column_mapping = {
            'limit': 'limit_type',
        }
        
        df = df.copy()
        for old_col, new_col in column_mapping.items():
            if old_col in df.columns and new_col not in df.columns:
                df[new_col] = df[old_col]
        
        # 选择需要的列
        required_cols = [
            'ts_code', 'trade_date', 'industry', 'name', 'close', 'pct_chg',
            'amount', 'limit_amount', 'float_mv', 'total_mv', 'turnover_ratio',
            'fd_amount', 'first_time', 'last_time', 'open_times', 'up_stat',
            'limit_times', 'limit_type'
        ]
        
        # 只保留存在的列
        available_cols = [c for c in required_cols if c in df.columns]
        df_save = df[available_cols].copy()
        
        # 添加时间戳
        now = datetime.now().isoformat()
        
        with sqlite3.connect(self.db_path) as conn:
            for _, row in df_save.iterrows():
                columns = list(row.index) + ['updated_at']
                placeholders = ','.join(['?' for _ in columns])
                
                # 构建 INSERT OR REPLACE 语句
                sql = f"""
                    INSERT OR REPLACE INTO limit_list_cache 
                    ({','.join(columns)}) 
                    VALUES ({placeholders})
                """
                
                values = list(row.values) + [now]
                conn.execute(sql, values)
            
            conn.commit()
    
    def get_broken_rate(self, trade_date: str) -> Dict:
        """
        计算炸板率
        
        Args:
            trade_date: 交易日期
            
        Returns:
            {
                'broken_rate': 炸板率(%),
                'broken_count': 炸板数,
                'limit_up_count': 涨停数,
                'touched_count': 触及涨停总数
            }
        """
        counts = self.get_limit_counts(trade_date)
        
        limit_up = counts['limit_up']
        broken = counts['broken']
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
    
    def clear_cache(self, start_date: Optional[str] = None, end_date: Optional[str] = None):
        """
        清除缓存
        
        Args:
            start_date: 开始日期，None则清除全部
            end_date: 结束日期，None则清除全部
        """
        with sqlite3.connect(self.db_path) as conn:
            if start_date and end_date:
                conn.execute(
                    "DELETE FROM limit_list_cache WHERE trade_date >= ? AND trade_date <= ?",
                    (start_date, end_date)
                )
            else:
                conn.execute("DELETE FROM limit_list_cache")
            conn.commit()


def create_manager(db_path: Optional[str] = None) -> LimitListCacheManager:
    """创建管理器的便捷函数"""
    return LimitListCacheManager(db_path)


if __name__ == "__main__":
    # 测试代码
    print("=" * 60)
    print("Limit List Cache Manager Test")
    print("=" * 60)
    
    manager = LimitListCacheManager()
    
    # 检查缓存统计
    print("\n缓存状态:")
    print(f"  数据库路径: {manager.db_path}")
    
    # 测试保存数据
    test_data = pd.DataFrame({
        'ts_code': ['000001.SZ', '000002.SZ', '000003.SZ'],
        'trade_date': ['20250218', '20250218', '20250218'],
        'name': ['股票A', '股票B', '股票C'],
        'close': [10.0, 20.0, 30.0],
        'pct_chg': [9.98, 9.95, -9.98],
        'limit_type': ['U', 'U', 'D'],
        'limit_times': [1, 2, 1],
        'fd_amount': [1000000, 2000000, 0],
    })
    
    print("\n保存测试数据...")
    manager.save_limit_list(test_data, '20250218')
    
    # 查询数据
    print("\n查询缓存数据:")
    df = manager.get_limit_list('20250218')
    print(f"  总记录数: {len(df)}")
    
    counts = manager.get_limit_counts('20250218')
    print(f"  涨停: {counts['limit_up']}, 跌停: {counts['limit_down']}, 炸板: {counts['broken']}")
    
    broken_data = manager.get_broken_rate('20250218')
    print(f"  炸板率: {broken_data['broken_rate']}%")
    
    # 清理
    manager.clear_cache()
    print("\n清理测试数据")
    
    print("\n" + "=" * 60)
    print("Test completed!")
    print("=" * 60)
