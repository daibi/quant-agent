#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
情绪周期三线数据缓存模块

功能：
1. 缓存每个交易日的三线指标数据
2. 支持增量更新（只计算缺失的日期）
3. 提供快速查询接口

数据表结构：
- three_line_cache: 存储三线指标
- three_line_cache_meta: 存储缓存元数据
"""

import sys
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Dict
import sqlite3

import pandas as pd


class ThreeLineCacheManager:
    """
    三线数据缓存管理器
    
    管理情绪周期三线数据的缓存，支持增量更新。
    """
    
    def __init__(self, db_path: Optional[str] = None):
        """
        初始化缓存管理器
        
        Args:
            db_path: 数据库路径，默认使用项目根目录下的 data/daily_data.db
        """
        if db_path is None:
            project_root = Path(__file__).parent.parent.parent.parent
            db_path = project_root / "data" / "daily_data.db"
        
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        
        self._init_database()
    
    def _init_database(self):
        """初始化缓存表结构"""
        with sqlite3.connect(self.db_path) as conn:
            # 检查表是否存在
            cursor = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='three_line_cache'"
            )
            table_exists = cursor.fetchone() is not None
            
            if not table_exists:
                # 创建新表
                conn.execute("""
                    CREATE TABLE three_line_cache (
                        trade_date TEXT PRIMARY KEY,
                        major_coefficient REAL,
                        short_term_sentiment REAL,
                        loss_effect REAL,
                        -- 详细指标
                        up_count INTEGER,
                        limit_up INTEGER,
                        new_highs INTEGER,
                        yest_limit_perf REAL,
                        broken_rate REAL,
                        limit_down INTEGER,
                        big_pullback REAL,
                        -- 上证指数数据
                        sh_close REAL,
                        sh_open REAL,
                        sh_high REAL,
                        sh_low REAL,
                        sh_pct_change REAL,
                        -- 元数据
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                """)
            else:
                # 检查并添加缺失的列（迁移）
                cursor = conn.execute("PRAGMA table_info(three_line_cache)")
                existing_cols = {row[1] for row in cursor.fetchall()}
                
                # 需要添加的列
                new_columns = [
                    ('sh_close', 'REAL'),
                    ('sh_open', 'REAL'),
                    ('sh_high', 'REAL'),
                    ('sh_low', 'REAL'),
                    ('sh_pct_change', 'REAL'),
                ]
                
                for col_name, col_type in new_columns:
                    if col_name not in existing_cols:
                        conn.execute(f"ALTER TABLE three_line_cache ADD COLUMN {col_name} {col_type}")
                        print(f"[Cache] Added column: {col_name}")
            
            # 缓存元数据表
            conn.execute("""
                CREATE TABLE IF NOT EXISTS three_line_cache_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            conn.commit()
    
    def get_cached_dates(self, start_date: str, end_date: str) -> List[str]:
        """
        获取指定范围内已缓存的日期列表
        
        Args:
            start_date: 开始日期 (YYYYMMDD)
            end_date: 结束日期 (YYYYMMDD)
            
        Returns:
            已缓存的日期列表
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                """SELECT trade_date FROM three_line_cache 
                   WHERE trade_date >= ? AND trade_date <= ?
                   ORDER BY trade_date""",
                (start_date, end_date)
            )
            return [row[0] for row in cursor.fetchall()]
    
    def get_missing_dates(self, trading_dates: List[str]) -> List[str]:
        """
        从交易日列表中获取未缓存的日期
        
        Args:
            trading_dates: 完整的交易日列表
            
        Returns:
            未缓存的日期列表
        """
        if not trading_dates:
            return []
        
        start_date = min(trading_dates)
        end_date = max(trading_dates)
        cached_dates = set(self.get_cached_dates(start_date, end_date))
        
        return [d for d in trading_dates if d not in cached_dates]
    
    def get_cached_data(self, start_date: str, end_date: str) -> pd.DataFrame:
        """
        获取缓存的三线数据
        
        Args:
            start_date: 开始日期
            end_date: 结束日期
            
        Returns:
            DataFrame with cached data
        """
        with sqlite3.connect(self.db_path) as conn:
            df = pd.read_sql_query(
                """SELECT * FROM three_line_cache 
                   WHERE trade_date >= ? AND trade_date <= ?
                   ORDER BY trade_date""",
                conn, params=(start_date, end_date)
            )
            # 确保日期列类型正确
            if not df.empty:
                df['trade_date'] = df['trade_date'].astype(str)
                df['date'] = pd.to_datetime(df['trade_date'], format='%Y%m%d')
            return df
    
    def save_data(self, df: pd.DataFrame):
        """
        保存三线数据到缓存
        
        Args:
            df: DataFrame with three line data
        """
        if df.empty:
            return
        
        # 确保必要的列存在
        required_cols = ['trade_date']
        optional_cols = [
            'major_coefficient', 'short_term_sentiment', 'loss_effect',
            'up_count', 'limit_up', 'new_highs', 'yest_limit_perf',
            'broken_rate', 'limit_down', 'big_pullback',
            'sh_close', 'sh_open', 'sh_high', 'sh_low', 'sh_pct_change'
        ]
        
        with sqlite3.connect(self.db_path) as conn:
            for _, row in df.iterrows():
                trade_date = str(row['trade_date'])
                
                # 构建插入/更新语句
                columns = ['trade_date']
                values = [trade_date]
                updates = []
                
                for col in optional_cols:
                    if col in row and pd.notna(row[col]):
                        columns.append(col)
                        values.append(row[col])
                        updates.append(f"{col}=excluded.{col}")
                
                # 添加时间戳
                columns.append('updated_at')
                values.append(datetime.now().isoformat())
                
                if len(columns) > 1:  # 至少有一个数据列
                    placeholders = ','.join(['?' for _ in values])
                    columns_str = ','.join(columns)
                    
                    if updates:
                        update_str = ','.join(updates) + ',updated_at=excluded.updated_at'
                        sql = f"""INSERT INTO three_line_cache ({columns_str}) 
                                  VALUES ({placeholders})
                                  ON CONFLICT(trade_date) DO UPDATE SET {update_str}"""
                    else:
                        sql = f"""INSERT INTO three_line_cache ({columns_str}) 
                                  VALUES ({placeholders})
                                  ON CONFLICT(trade_date) DO NOTHING"""
                    
                    conn.execute(sql, values)
            
            conn.commit()
    
    def update_cache_meta(self, key: str, value: str):
        """更新缓存元数据"""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """INSERT INTO three_line_cache_meta (key, value, updated_at)
                   VALUES (?, ?, ?)
                   ON CONFLICT(key) DO UPDATE SET 
                   value=excluded.value, updated_at=excluded.updated_at""",
                (key, value, datetime.now().isoformat())
            )
            conn.commit()
    
    def get_cache_meta(self, key: str) -> Optional[str]:
        """获取缓存元数据"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                "SELECT value FROM three_line_cache_meta WHERE key=?",
                (key,)
            )
            row = cursor.fetchone()
            return row[0] if row else None
    
    def get_cache_stats(self) -> Dict:
        """获取缓存统计信息"""
        with sqlite3.connect(self.db_path) as conn:
            # 总记录数
            cursor = conn.execute("SELECT COUNT(*) FROM three_line_cache")
            total_count = cursor.fetchone()[0]
            
            # 日期范围
            cursor = conn.execute(
                "SELECT MIN(trade_date), MAX(trade_date) FROM three_line_cache"
            )
            row = cursor.fetchone()
            date_range = {
                'start': row[0] if row and row[0] else None,
                'end': row[1] if row and row[1] else None
            }
            
            # 最后更新时间
            cursor = conn.execute(
                "SELECT MAX(updated_at) FROM three_line_cache"
            )
            last_update = cursor.fetchone()[0]
            
            return {
                'total_count': total_count,
                'date_range': date_range,
                'last_update': last_update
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
                    "DELETE FROM three_line_cache WHERE trade_date >= ? AND trade_date <= ?",
                    (start_date, end_date)
                )
            else:
                conn.execute("DELETE FROM three_line_cache")
            conn.commit()


def create_cache_manager(db_path: Optional[str] = None) -> ThreeLineCacheManager:
    """创建缓存管理器的便捷函数"""
    return ThreeLineCacheManager(db_path)


if __name__ == "__main__":
    # 测试代码
    print("=" * 60)
    print("Three Line Cache Manager Test")
    print("=" * 60)
    
    cache = ThreeLineCacheManager()
    
    # 查看缓存统计
    stats = cache.get_cache_stats()
    print(f"\n缓存统计:")
    print(f"  总记录数: {stats['total_count']}")
    print(f"  日期范围: {stats['date_range']['start']} ~ {stats['date_range']['end']}")
    print(f"  最后更新: {stats['last_update']}")
    
    # 测试保存数据
    test_data = pd.DataFrame({
        'trade_date': ['20250218', '20250219'],
        'major_coefficient': [100.5, 105.2],
        'short_term_sentiment': [50.3, 55.1],
        'loss_effect': [30.2, 28.5],
        'up_count': [2010, 2104],
        'limit_up': [47, 52],
        'new_highs': [5, 8],
        'yest_limit_perf': [0.34, 1.2],
        'broken_rate': [35.62, 30.5],
        'limit_down': [16, 12],
        'big_pullback': [0.0, 2.5]
    })
    
    print(f"\n保存测试数据...")
    cache.save_data(test_data)
    
    # 再次查看统计
    stats = cache.get_cache_stats()
    print(f"\n更新后缓存统计:")
    print(f"  总记录数: {stats['total_count']}")
    
    # 查询数据
    df = cache.get_cached_data('20250218', '20250219')
    print(f"\n查询结果:")
    print(df[['trade_date', 'major_coefficient', 'short_term_sentiment', 'loss_effect']].to_string(index=False))
    
    # 测试缺失日期检测
    missing = cache.get_missing_dates(['20250217', '20250218', '20250219', '20250220'])
    print(f"\n缺失日期: {missing}")
    
    print("\n" + "=" * 60)
    print("Test completed!")
    print("=" * 60)
