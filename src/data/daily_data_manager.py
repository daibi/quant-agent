"""
日线数据管理模块

功能：
1. 从 Tushare 获取日线数据并持久化到 SQLite
2. 支持检查数据是否存在（缓存机制）
3. 支持批量获取全市场股票数据
4. 基于交易日列表获取所需历史数据

数据表结构：
- daily_data: 日线数据表，包含所有股票的OHLCV数据
- daily_data_meta: 元数据表，记录每只股票的数据更新状态
"""

import os
import sqlite3
import time
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Tuple
from pathlib import Path

import pandas as pd
import numpy as np
import tushare as ts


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
            project_root = Path(__file__).parent.parent.parent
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
    
    def get_stock_list(self) -> pd.DataFrame:
        """获取全市场股票列表"""
        try:
            # 获取所有A股列表
            df = self._rate_limited_call(
                self.pro.stock_basic,
                exchange='',
                list_status='L',
                fields='ts_code,symbol,name,area,industry,list_date'
            )
            return df if df is not None else pd.DataFrame()
        except Exception as e:
            print(f"[DailyData] Error getting stock list: {e}")
            return pd.DataFrame()
    
    def fetch_daily_data(
        self, 
        ts_code: str, 
        start_date: str, 
        end_date: str
    ) -> Optional[pd.DataFrame]:
        """
        从Tushare获取单只股票的日线数据
        使用 pro.daily 接口
        
        Args:
            ts_code: 股票代码
            start_date: 开始日期 (YYYYMMDD)
            end_date: 结束日期 (YYYYMMDD)
            
        Returns:
            DataFrame with columns: ts_code, trade_date, open, high, low, close, 
                                   pre_close, change, pct_chg, vol, amount
        """
        try:
            # 使用 pro.daily 获取日线数据
            df = self._rate_limited_call(
                self.pro.daily,
                ts_code=ts_code,
                start_date=start_date,
                end_date=end_date
            )
            
            if df is not None and not df.empty:
                # 确保字段名统一
                columns_needed = ['ts_code', 'trade_date', 'open', 'high', 'low', 'close', 
                                 'pre_close', 'change', 'pct_chg', 'vol', 'amount']
                
                # 选择存在的列
                df = df[[col for col in columns_needed if col in df.columns]]
                
                # 按日期排序
                df = df.sort_values('trade_date')
                
                return df
            
            return None
            
        except Exception as e:
            print(f"[DailyData] Error fetching {ts_code}: {e}")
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
            # 准备数据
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
            
            # 批量插入或替换
            conn.executemany("""
                INSERT OR REPLACE INTO daily_data 
                (ts_code, trade_date, open, high, low, close, pre_close, 
                 change, pct_chg, vol, amount, update_time)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            """, records)
            
            conn.commit()
            
            # 更新元数据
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
    
    def check_data_coverage(
        self, 
        ts_code: str, 
        start_date: str, 
        end_date: str
    ) -> Tuple[bool, Optional[str], Optional[str]]:
        """
        检查数据库中是否包含指定日期范围的数据
        
        Returns:
            (是否完整覆盖, 缺失开始日期, 缺失结束日期)
        """
        with sqlite3.connect(self.db_path) as conn:
            # 检查元数据
            cursor = conn.execute(
                "SELECT first_date, last_date FROM daily_data_meta WHERE ts_code = ?",
                (ts_code,)
            )
            result = cursor.fetchone()
            
            if result is None:
                return False, start_date, end_date
            
            db_first, db_last = result
            
            # 检查是否完全覆盖
            if db_first <= start_date and db_last >= end_date:
                # 进一步检查具体日期数量
                cursor = conn.execute(
                    """SELECT COUNT(DISTINCT trade_date) FROM daily_data 
                       WHERE ts_code = ? AND trade_date BETWEEN ? AND ?""",
                    (ts_code, start_date, end_date)
                )
                count = cursor.fetchone()[0]
                
                # 简单判断：如果记录数大于0就认为有数据
                # 更精确的判断需要知道交易日数量
                if count > 0:
                    return True, None, None
            
            # 计算缺失范围
            missing_start = max(start_date, db_first) if db_first else start_date
            missing_end = min(end_date, db_last) if db_last else end_date
            
            return False, missing_start, missing_end
    
    def fetch_daily_data_by_date(self, trade_date: str) -> Optional[pd.DataFrame]:
        """
        按日期批量获取日线数据（高效方式）
        使用 pro.daily 接口，不传 ts_code，只传 trade_date 获取当天全部股票数据
        
        Args:
            trade_date: 交易日期 (YYYYMMDD)
            
        Returns:
            DataFrame with all stocks data for the date
        """
        try:
            df = self._rate_limited_call(
                self.pro.daily,
                trade_date=trade_date
            )
            
            if df is not None and not df.empty:
                # 确保字段名统一
                columns_needed = ['ts_code', 'trade_date', 'open', 'high', 'low', 'close', 
                                 'pre_close', 'change', 'pct_chg', 'vol', 'amount']
                
                # 选择存在的列
                df = df[[col for col in columns_needed if col in df.columns]]
                
                return df
            
            return None
            
        except Exception as e:
            print(f"[DailyData] Error fetching date {trade_date}: {e}")
            return None
    
    def update_daily_data_fast(
        self,
        start_date: str,
        end_date: str,
        trade_calendar_manager=None
    ) -> Dict[str, int]:
        """
        快速更新日线数据（按日期批量获取，极大提升速度）
        
        优化原理：
        - 原方案：每只股票的每个日期都调用一次API
        - 新方案：每天只调用一次API获取全市场数据
        - 提升：5000只股票只需要 交易日数量 次API调用
        
        Args:
            start_date: 开始日期 (YYYYMMDD)
            end_date: 结束日期 (YYYYMMDD)
            trade_calendar_manager: 交易日历管理器，用于获取交易日列表
            
        Returns:
            统计信息 dict
        """
        from data.trade_calendar import TradeCalendarManager
        
        stats = {
            'total_days': 0,
            'success_days': 0,
            'failed_days': 0,
            'total_records': 0
        }
        
        # 获取交易日列表
        if trade_calendar_manager is None:
            cal = TradeCalendarManager(tushare_pro=self.pro)
        else:
            cal = trade_calendar_manager
        
        # 获取需要更新的交易日
        trading_days = cal.get_trading_days_between(start_date, end_date)
        stats['total_days'] = len(trading_days)
        
        print(f"[DailyData] 快速更新模式: {len(trading_days)} 个交易日 ({start_date} ~ {end_date})")
        print(f"[DailyData] 预计API调用次数: {len(trading_days)} 次 (原方案需要约 {len(trading_days) * 5000} 次)")
        
        for i, trade_date in enumerate(trading_days, 1):
            # 按日期获取全市场数据
            df = self.fetch_daily_data_by_date(trade_date)
            
            if df is not None and not df.empty:
                saved = self.save_daily_data(df)
                stats['success_days'] += 1
                stats['total_records'] += saved
                print(f"  [{i}/{len(trading_days)}] {trade_date}: 获取 {len(df)} 只股票数据")
            else:
                stats['failed_days'] += 1
                print(f"  [{i}/{len(trading_days)}] {trade_date}: 获取失败")
        
        print(f"[DailyData] 更新完成: 成功 {stats['success_days']}/{stats['total_days']} 天, "
              f"共 {stats['total_records']} 条记录")
        
        return stats
    
    def fetch_and_save_batch(
        self,
        ts_codes: List[str],
        start_date: str,
        end_date: str,
        skip_existing: bool = True
    ) -> Dict[str, int]:
        """
        批量获取并保存日线数据（保留原方法用于兼容性，但推荐使用 update_daily_data_fast）
        
        注意：此方法已过时，建议使用 update_daily_data_fast 方法，速度提升约5000倍
        
        Args:
            ts_codes: 股票代码列表
            start_date: 开始日期
            end_date: 结束日期
            skip_existing: 是否跳过已存在的数据
            
        Returns:
            统计信息 dict
        """
        print(f"[DailyData] 警告：使用旧版批量获取方法，速度较慢。建议改用 update_daily_data_fast")
        
        stats = {
            'total': len(ts_codes),
            'success': 0,
            'failed': 0,
            'skipped': 0,
            'total_records': 0
        }
        
        print(f"[DailyData] Batch fetching {len(ts_codes)} stocks ({start_date} ~ {end_date})")
        
        for i, ts_code in enumerate(ts_codes, 1):
            # 检查是否已存在
            if skip_existing:
                existing_df = self.get_data_from_db(ts_code, start_date, end_date)
                if existing_df is not None and len(existing_df) >= 100:  # 简化判断
                    stats['skipped'] += 1
                    if i % 100 == 0:
                        print(f"  Progress: {i}/{len(ts_codes)} (skipped: {stats['skipped']})")
                    continue
            
            # 获取数据
            df = self.fetch_daily_data(ts_code, start_date, end_date)
            
            if df is not None and not df.empty:
                saved = self.save_daily_data(df)
                stats['success'] += 1
                stats['total_records'] += saved
            else:
                stats['failed'] += 1
            
            # 进度报告
            if i % 10 == 0 or i == len(ts_codes):
                print(f"  Progress: {i}/{len(ts_codes)} (success: {stats['success']}, "
                      f"failed: {stats['failed']}, skipped: {stats['skipped']})")
        
        return stats
    
    def get_all_data_for_dates(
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


if __name__ == "__main__":
    # 测试代码
    import sys
    from dotenv import load_dotenv
    load_dotenv()
    
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from api.tushare_client import TushareClient
    
    print("=" * 60)
    print("Daily Data Manager Test")
    print("=" * 60)
    
    client = TushareClient()
    dm = DailyDataManager(tushare_pro=client.pro)
    
    # 数据库信息
    print("\n1. Database info:")
    info = dm.get_database_info()
    for key, value in info.items():
        print(f"   {key}: {value}")
    
    # 获取股票列表
    print("\n2. Getting stock list...")
    stocks = dm.get_stock_list()
    if not stocks.empty:
        print(f"   Total stocks: {len(stocks)}")
        print(f"   Sample: {stocks['ts_code'].head(5).tolist()}")
    
    print("\n" + "=" * 60)
    print("Test completed!")
    print("=" * 60)
