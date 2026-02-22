#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
竞价监控数据库管理模块

功能：
1. 存储时间序列快照数据（按时间戳）
2. 支持按时间范围查询历史快照
3. 存储板块分析结果
"""

import sqlite3
import pandas as pd
from datetime import datetime
from pathlib import Path
import logging

logger = logging.getLogger(__name__)

DEFAULT_DB_PATH = Path(__file__).parent.parent / 'data' / 'auction_monitor.db'


class AuctionDatabase:
    """竞价监控数据库管理器"""
    
    def __init__(self, db_path=None):
        self.db_path = db_path or DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()
        logger.info(f"[AuctionDB] Initialized with db: {self.db_path}")
    
    def _init_db(self):
        """初始化数据库表结构"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # 1. 原始快照数据表（时间序列）
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS auction_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts_code TEXT NOT NULL,
                    name TEXT,
                    pre_close REAL,
                    high REAL,
                    open REAL,
                    low REAL,
                    close REAL,
                    vol INTEGER,
                    amount REAL,
                    num INTEGER,
                    ask_price1 REAL,
                    ask_volume1 REAL,
                    bid_price1 REAL,
                    bid_volume1 REAL,
                    trade_time TEXT,
                    query_time TEXT NOT NULL,
                    query_timestamp REAL NOT NULL,
                    UNIQUE(ts_code, query_time)
                )
            ''')
            
            # 2. 板块分析结果表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS sector_analysis (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sector_code TEXT NOT NULL,
                    sector_name TEXT,
                    analysis_time TEXT NOT NULL,
                    avg_change REAL,
                    median_change REAL,
                    up_ratio REAL,
                    yi_zi_count INTEGER,
                    yi_zi_amount REAL,
                    member_count INTEGER,
                    UNIQUE(sector_code, analysis_time)
                )
            ''')
            
            # 3. 一字板统计表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS yi_zi_stats (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    query_time TEXT NOT NULL,
                    ts_code TEXT NOT NULL,
                    name TEXT,
                    sector_code TEXT,
                    bid_volume1 REAL,
                    bid_price1 REAL,
                   封单额 REAL,
                    is_yi_zi BOOLEAN,
                    UNIQUE(query_time, ts_code)
                )
            ''')
            
            # 4. 监控会话表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS monitor_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_date TEXT NOT NULL,
                    start_time TEXT,
                    end_time TEXT,
                    total_polls INTEGER,
                    status TEXT
                )
            ''')
            
            # 创建索引
            cursor.execute('''
                CREATE INDEX IF NOT EXISTS idx_snapshots_time 
                ON auction_snapshots(query_time)
            ''')
            cursor.execute('''
                CREATE INDEX IF NOT EXISTS idx_snapshots_code 
                ON auction_snapshots(ts_code)
            ''')
            cursor.execute('''
                CREATE INDEX IF NOT EXISTS idx_sector_analysis_time 
                ON sector_analysis(analysis_time)
            ''')
            cursor.execute('''
                CREATE INDEX IF NOT EXISTS idx_yi_zi_time 
                ON yi_zi_stats(query_time)
            ''')
            
            conn.commit()
    
    def save_snapshot(self, df: pd.DataFrame, query_time: str = None):
        """
        保存快照数据
        
        Args:
            df: 快照DataFrame
            query_time: 查询时间字符串，默认为当前时间
        """
        if df.empty:
            return
        
        if query_time is None:
            query_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        # 添加时间戳
        df_copy = df.copy()
        df_copy['query_time'] = query_time
        df_copy['query_timestamp'] = datetime.now().timestamp()
        
        # 确保所有必需的列都存在
        required_cols = ['ts_code', 'name', 'pre_close', 'high', 'open', 'low', 
                        'close', 'vol', 'amount', 'num', 'ask_price1', 'ask_volume1',
                        'bid_price1', 'bid_volume1', 'trade_time', 'query_time', 'query_timestamp']
        
        for col in required_cols:
            if col not in df_copy.columns:
                df_copy[col] = None
        
        with sqlite3.connect(self.db_path) as conn:
            df_copy[required_cols].to_sql('auction_snapshots', conn, 
                                          if_exists='append', index=False)
        
        logger.debug(f"[AuctionDB] Saved {len(df_copy)} records at {query_time}")
    
    def get_snapshots_by_time(self, query_time: str) -> pd.DataFrame:
        """
        获取指定时间的快照
        
        Args:
            query_time: 查询时间字符串 '2025-02-22 09:15:00'
        
        Returns:
            DataFrame
        """
        with sqlite3.connect(self.db_path) as conn:
            query = '''
                SELECT * FROM auction_snapshots 
                WHERE query_time = ?
                ORDER BY ts_code
            '''
            df = pd.read_sql_query(query, conn, params=(query_time,))
        return df
    
    def get_snapshots_range(self, start_time: str, end_time: str) -> pd.DataFrame:
        """
        获取时间范围内的所有快照
        
        Args:
            start_time: 开始时间 '2025-02-22 09:15:00'
            end_time: 结束时间 '2025-02-22 09:25:00'
        
        Returns:
            DataFrame
        """
        with sqlite3.connect(self.db_path) as conn:
            query = '''
                SELECT * FROM auction_snapshots 
                WHERE query_time BETWEEN ? AND ?
                ORDER BY query_time, ts_code
            '''
            df = pd.read_sql_query(query, conn, params=(start_time, end_time))
        return df
    
    def get_latest_snapshot_before(self, before_time: str, limit: int = 1) -> pd.DataFrame:
        """
        获取指定时间之前的最新快照
        
        Args:
            before_time: 参考时间 '2025-02-22 09:20:00'
            limit: 返回最近几条记录
        
        Returns:
            DataFrame
        """
        with sqlite3.connect(self.db_path) as conn:
            query = '''
                SELECT * FROM auction_snapshots 
                WHERE query_time <= ?
                ORDER BY query_time DESC
                LIMIT ?
            '''
            df = pd.read_sql_query(query, conn, params=(before_time, limit * 5500))
        return df
    
    def get_poll_times(self, session_date: str = None) -> list:
        """
        获取某天的所有采集时间点
        
        Args:
            session_date: 日期 '2025-02-22'，默认今天
        
        Returns:
            时间列表
        """
        if session_date is None:
            session_date = datetime.now().strftime('%Y-%m-%d')
        
        with sqlite3.connect(self.db_path) as conn:
            query = '''
                SELECT DISTINCT query_time FROM auction_snapshots 
                WHERE query_time LIKE ?
                ORDER BY query_time
            '''
            df = pd.read_sql_query(query, conn, params=(f'{session_date}%',))
        return df['query_time'].tolist()
    
    def save_sector_analysis(self, sector_code: str, sector_name: str, 
                           analysis_time: str, metrics: dict):
        """保存板块分析结果"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO sector_analysis 
                (sector_code, sector_name, analysis_time, avg_change, median_change, 
                 up_ratio, yi_zi_count, yi_zi_amount, member_count)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                sector_code, sector_name, analysis_time,
                metrics.get('avg_change'),
                metrics.get('median_change'),
                metrics.get('up_ratio'),
                metrics.get('yi_zi_count'),
                metrics.get('yi_zi_amount'),
                metrics.get('member_count')
            ))
            conn.commit()
    
    def save_yi_zi_stats(self, query_time: str, yi_zi_data: list):
        """保存一字板统计数据"""
        if not yi_zi_data:
            return
        
        df = pd.DataFrame(yi_zi_data)
        df['query_time'] = query_time
        
        with sqlite3.connect(self.db_path) as conn:
            df.to_sql('yi_zi_stats', conn, if_exists='append', index=False)
    
    def create_session(self, session_date: str) -> int:
        """创建监控会话"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO monitor_sessions (session_date, start_time, status)
                VALUES (?, ?, ?)
            ''', (session_date, datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'running'))
            conn.commit()
            return cursor.lastrowid
    
    def close_session(self, session_id: int, total_polls: int):
        """关闭监控会话"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                UPDATE monitor_sessions 
                SET end_time = ?, total_polls = ?, status = ?
                WHERE id = ?
            ''', (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), total_polls, 'completed', session_id))
            conn.commit()
    
    def get_stats(self) -> dict:
        """获取数据库统计信息"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # 快照记录数
            cursor.execute('SELECT COUNT(*) FROM auction_snapshots')
            snapshot_count = cursor.fetchone()[0]
            
            # 股票数量
            cursor.execute('SELECT COUNT(DISTINCT ts_code) FROM auction_snapshots')
            stock_count = cursor.fetchone()[0]
            
            # 时间点数量
            cursor.execute('SELECT COUNT(DISTINCT query_time) FROM auction_snapshots')
            time_points = cursor.fetchone()[0]
            
            # 最新时间
            cursor.execute('SELECT MAX(query_time) FROM auction_snapshots')
            latest_time = cursor.fetchone()[0]
            
            return {
                'snapshot_count': snapshot_count,
                'stock_count': stock_count,
                'time_points': time_points,
                'latest_time': latest_time
            }


if __name__ == "__main__":
    # 测试
    logging.basicConfig(level=logging.INFO)
    db = AuctionDatabase()
    print("Database stats:", db.get_stats())
