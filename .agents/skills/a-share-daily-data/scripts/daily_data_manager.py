#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
日线数据管理模块 (Skill 版本)

功能：
1. 从 Tushare 获取日线数据并持久化到 SQLite
2. 支持检查数据是否存在（缓存机制）
3. 支持批量获取全市场股票数据
4. 基于交易日列表获取所需历史数据

使用示例：
    from daily_data_manager import DailyDataManager
    from _shared import TushareClient
    
    client = TushareClient()
    dm = DailyDataManager(tushare_pro=client.pro)
    
    # 快速更新（按日期批量）
    dm.update_daily_data_fast('20260101', '20260131')
    
    # 查询数据
    df = dm.get_data_from_db('000001.SZ', '20260101', '20260131')
"""

import os
import sys
import sqlite3
import time
from datetime import datetime
from typing import Optional, List, Dict, Tuple
from pathlib import Path

import pandas as pd
import numpy as np

# 添加 _shared 到路径
_shared_path = Path(__file__).parent.parent.parent / "_shared"
if str(_shared_path) not in sys.path:
    sys.path.insert(0, str(_shared_path))


class DailyDataManager:
    """日线数据管理器"""
    
    def __init__(self, db_path: Optional[str] = None, tushare_pro=None):
        """
        初始化日线数据管理器
        
        Args:
            db_path: SQLite数据库路径，默认使用项目根目录下的 data/daily_data.db
            tushare_pro: Tushare Pro API 实例
        """
        if db_path is None:
            # 从 skill 位置推算项目根目录: .agents/skills/a-share-daily-data/scripts/ -> 项目根目录
            project_root = Path(__file__).parent.parent.parent.parent.parent
            db_path = project_root / "data" / "daily_data.db"
        
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.pro = tushare_pro
        
        # 频率限制：200次/分钟
        self.last_call_time = 0
        self.min_interval = 0.3  # 每次调用间隔至少0.3秒
        
        self._init_database()
    
    def _init_database(self):
        """初始化数据库表结构"""
        with sqlite3.connect(self.db_path) as conn:
            # 日线数据表
            conn.execute("""
                CREATE TABLE IF NOT EXISTS daily_data (
                    ts_code TEXT NOT NULL,
                    trade_date TEXT NOT NULL,
                    open REAL,
                    high REAL,
                    low REAL,
                    close REAL,
                    pre_close REAL,
                    change REAL,
                    pct_chg REAL,
                    vol REAL,
                    amount REAL,
                    update_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (ts_code, trade_date)
                )
            """)
            
            # 元数据表：记录每只股票的数据范围
            conn.execute("""
                CREATE TABLE IF NOT EXISTS daily_data_meta (
                    ts_code TEXT PRIMARY KEY,
                    first_date TEXT,
                    last_date TEXT,
                    record_count INTEGER DEFAULT 0,
                    last_update TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # 索引
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_daily_data_date 
                ON daily_data(trade_date)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_daily_data_ts_code 
                ON daily_data(ts_code)
            """)
            
            conn.commit()
    
    def _rate_limited_call(self, func, **kwargs):
        """带频率限制的API调用"""
        elapsed = time.time() - self.last_call_time
        if elapsed < self.min_interval:
            time.sleep(self.min_interval - elapsed)
        
        result = func(**kwargs)
        self.last_call_time = time.time()
        return result
    
    def fetch_daily_data(
        self, 
        ts_code: str, 
        start_date: str, 
        end_date: str
    ) -> Optional[pd.DataFrame]:
        """
        从Tushare获取单只股票的日线数据
        
        Args:
            ts_code: 股票代码
            start_date: 开始日期 (YYYYMMDD)
            end_date: 结束日期 (YYYYMMDD)
            
        Returns:
            DataFrame or None
        """
        if self.pro is None:
            raise ValueError("Tushare Pro API not initialized")
        
        try:
            df = self._rate_limited_call(
                self.pro.daily,
                ts_code=ts_code,
                start_date=start_date,
                end_date=end_date
            )
            
            if df is not None and not df.empty:
                columns_needed = ['ts_code', 'trade_date', 'open', 'high', 'low', 'close', 
                                 'pre_close', 'change', 'pct_chg', 'vol', 'amount']
                df = df[[col for col in columns_needed if col in df.columns]]
                df = df.sort_values('trade_date')
                return df
            
            return None
            
        except Exception as e:
            print(f"[DailyData] Error fetching {ts_code}: {e}")
            return None
    
    def fetch_daily_data_by_date(self, trade_date: str) -> Optional[pd.DataFrame]:
        """
        按日期批量获取日线数据（高效方式）
        
        Args:
            trade_date: 交易日期 (YYYYMMDD)
            
        Returns:
            DataFrame with all stocks data for the date
        """
        if self.pro is None:
            raise ValueError("Tushare Pro API not initialized")
        
        try:
            df = self._rate_limited_call(
                self.pro.daily,
                trade_date=trade_date
            )
            
            if df is not None and not df.empty:
                columns_needed = ['ts_code', 'trade_date', 'open', 'high', 'low', 'close', 
                                 'pre_close', 'change', 'pct_chg', 'vol', 'amount']
                df = df[[col for col in columns_needed if col in df.columns]]
                return df
            
            return None
            
        except Exception as e:
            print(f"[DailyData] Error fetching date {trade_date}: {e}")
            return None
    
    def save_daily_data(self, df: pd.DataFrame) -> int:
        """
        保存日线数据到数据库
        
        Args:
            df: DataFrame with daily data
            
        Returns:
            保存的记录数
        """
        if df is None or df.empty:
            return 0
        
        with sqlite3.connect(self.db_path) as conn:
            records = []
            for _, row in df.iterrows():
                record = (
                    row.get('ts_code'),
                    row.get('trade_date'),
                    float(row.get('open', 0)) if pd.notna(row.get('open')) else None,
                    float(row.get('high', 0)) if pd.notna(row.get('high')) else None,
                    float(row.get('low', 0)) if pd.notna(row.get('low')) else None,
                    float(row.get('close', 0)) if pd.notna(row.get('close')) else None,
                    float(row.get('pre_close', 0)) if pd.notna(row.get('pre_close')) else None,
                    float(row.get('change', 0)) if pd.notna(row.get('change')) else None,
                    float(row.get('pct_chg', 0)) if pd.notna(row.get('pct_chg')) else None,
                    float(row.get('vol', 0)) if pd.notna(row.get('vol')) else None,
                    float(row.get('amount', 0)) if pd.notna(row.get('amount')) else None,
                )
                records.append(record)
            
            conn.executemany("""
                INSERT OR REPLACE INTO daily_data 
                (ts_code, trade_date, open, high, low, close, pre_close, 
                 change, pct_chg, vol, amount, update_time)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            """, records)
            
            conn.commit()
            self._update_metadata(df)
            
            return len(records)
    
    def _update_metadata(self, df: pd.DataFrame):
        """更新日线数据元数据"""
        if df is None or df.empty:
            return
        
        with sqlite3.connect(self.db_path) as conn:
            for ts_code in df['ts_code'].unique():
                stock_df = df[df['ts_code'] == ts_code]
                first_date = stock_df['trade_date'].min()
                last_date = stock_df['trade_date'].max()
                count = len(stock_df)
                
                conn.execute("""
                    INSERT OR REPLACE INTO daily_data_meta 
                    (ts_code, first_date, last_date, record_count, last_update)
                    VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
                """, (ts_code, first_date, last_date, count))
            
            conn.commit()
    
    def get_data_from_db(
        self, 
        ts_code: str, 
        start_date: str, 
        end_date: str
    ) -> Optional[pd.DataFrame]:
        """
        从数据库获取日线数据
        
        Args:
            ts_code: 股票代码
            start_date: 开始日期 (YYYYMMDD)
            end_date: 结束日期 (YYYYMMDD)
            
        Returns:
            DataFrame or None
        """
        with sqlite3.connect(self.db_path) as conn:
            query = """
                SELECT * FROM daily_data 
                WHERE ts_code = ? AND trade_date BETWEEN ? AND ?
                ORDER BY trade_date ASC
            """
            df = pd.read_sql_query(query, conn, params=(ts_code, start_date, end_date))
            
            if not df.empty:
                return df
            return None
    
    def get_market_data_for_date(self, trade_date: str) -> pd.DataFrame:
        """
        获取指定日期的全市场数据
        
        Args:
            trade_date: 交易日期 (YYYYMMDD)
            
        Returns:
            DataFrame with all stocks data for the date
        """
        with sqlite3.connect(self.db_path) as conn:
            query = """
                SELECT * FROM daily_data 
                WHERE trade_date = ?
                ORDER BY ts_code
            """
            return pd.read_sql_query(query, conn, params=(trade_date,))
    
    def get_data_for_dates(
        self,
        start_date: str,
        end_date: str
    ) -> pd.DataFrame:
        """
        获取指定日期范围内的所有股票数据
        
        Args:
            start_date: 开始日期
            end_date: 结束日期
            
        Returns:
            DataFrame with all stocks data
        """
        with sqlite3.connect(self.db_path) as conn:
            query = """
                SELECT * FROM daily_data 
                WHERE trade_date BETWEEN ? AND ?
                ORDER BY ts_code, trade_date ASC
            """
            return pd.read_sql_query(query, conn, params=(start_date, end_date))
    
    def get_existing_dates(self, start_date: str, end_date: str) -> List[str]:
        """
        获取数据库中已存在的日期列表
        
        Args:
            start_date: 开始日期
            end_date: 结束日期
            
        Returns:
            已存在的日期列表
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                """SELECT DISTINCT trade_date FROM daily_data 
                   WHERE trade_date BETWEEN ? AND ?
                   ORDER BY trade_date""",
                (start_date, end_date)
            )
            return [row[0] for row in cursor.fetchall()]
    
    def update_daily_data_fast(
        self,
        start_date: str,
        end_date: str,
        trade_calendar_manager=None,
        incremental: bool = True
    ) -> Dict[str, int]:
        """
        快速更新日线数据（按日期批量获取，极大提升速度）
        
        Args:
            start_date: 开始日期 (YYYYMMDD)
            end_date: 结束日期 (YYYYMMDD)
            trade_calendar_manager: 交易日历管理器
            incremental: 是否增量更新（只更新缺失的日期）
            
        Returns:
            统计信息 dict
        """
        stats = {
            'total_days': 0,
            'success_days': 0,
            'skipped_days': 0,
            'failed_days': 0,
            'total_records': 0
        }
        
        # 获取交易日列表
        if trade_calendar_manager is None:
            # 动态导入避免循环依赖
            sys.path.insert(0, str(Path(__file__).parent.parent.parent / "a-share-trade-calendar" / "scripts"))
            from trade_calendar_manager import TradeCalendarManager
            cal = TradeCalendarManager(tushare_pro=self.pro)
        else:
            cal = trade_calendar_manager
        
        trading_days = cal.get_trading_days_between(start_date, end_date)
        
        # 如果是增量更新，过滤掉已存在的日期
        if incremental:
            existing_dates = set(self.get_existing_dates(start_date, end_date))
            days_to_update = [d for d in trading_days if d not in existing_dates]
            skipped_count = len(trading_days) - len(days_to_update)
        else:
            days_to_update = trading_days
            skipped_count = 0
        
        stats['total_days'] = len(days_to_update)
        stats['skipped_days'] = skipped_count
        
        if incremental and skipped_count > 0:
            print(f"[DailyData] 增量更新模式: {len(days_to_update)} 个待更新交易日 ({start_date} ~ {end_date})")
            print(f"           跳过 {skipped_count} 个已存在日期")
        else:
            print(f"[DailyData] 全量更新模式: {len(days_to_update)} 个交易日 ({start_date} ~ {end_date})")
        
        if not days_to_update:
            print("[DailyData] 所有数据已是最新，无需更新")
            return stats
        
        for i, trade_date in enumerate(days_to_update, 1):
            df = self.fetch_daily_data_by_date(trade_date)
            
            if df is not None and not df.empty:
                saved = self.save_daily_data(df)
                stats['success_days'] += 1
                stats['total_records'] += saved
                print(f"  [{i}/{len(days_to_update)}] {trade_date}: 获取 {len(df)} 只股票数据")
            else:
                stats['failed_days'] += 1
                print(f"  [{i}/{len(days_to_update)}] {trade_date}: 获取失败")
        
        print(f"[DailyData] 更新完成: 成功 {stats['success_days']}/{stats['total_days']} 天, 跳过 {stats['skipped_days']} 天")
        
        return stats
    
    def get_stock_list_from_db(self) -> List[str]:
        """获取数据库中所有股票的代码列表"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute("SELECT DISTINCT ts_code FROM daily_data")
            return [row[0] for row in cursor.fetchall()]
    
    def get_database_info(self) -> dict:
        """获取数据库信息"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute("SELECT COUNT(*) FROM daily_data")
            total_records = cursor.fetchone()[0]
            
            cursor = conn.execute("SELECT COUNT(DISTINCT ts_code) FROM daily_data")
            stock_count = cursor.fetchone()[0]
            
            cursor = conn.execute(
                "SELECT MIN(trade_date), MAX(trade_date) FROM daily_data"
            )
            date_range = cursor.fetchone()
            
            return {
                'db_path': str(self.db_path),
                'total_records': total_records,
                'stock_count': stock_count,
                'date_range': {
                    'start': date_range[0],
                    'end': date_range[1]
                } if date_range[0] else None
            }


def create_manager(db_path: Optional[str] = None, tushare_pro=None) -> DailyDataManager:
    """创建日线数据管理器的便捷函数"""
    return DailyDataManager(db_path, tushare_pro)


if __name__ == "__main__":
    # 测试代码
    from tushare_client import TushareClient
    
    print("=" * 60)
    print("Daily Data Manager Test (Skill Version)")
    print("=" * 60)
    
    try:
        client = TushareClient()
        dm = DailyDataManager(tushare_pro=client.pro)
        
        # 数据库信息
        print("\n1. Database info:")
        info = dm.get_database_info()
        for key, value in info.items():
            print(f"   {key}: {value}")
        
        # 获取股票列表
        print("\n2. Stock list from DB:")
        stocks = dm.get_stock_list_from_db()
        print(f"   Total stocks: {len(stocks)}")
        if stocks:
            print(f"   Sample: {stocks[:5]}")
        
        print("\n" + "=" * 60)
        print("Test completed!")
        print("=" * 60)
        
    except Exception as e:
        print(f"Test failed: {e}")
        import traceback
        traceback.print_exc()
