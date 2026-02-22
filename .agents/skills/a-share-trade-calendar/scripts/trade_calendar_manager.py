#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
交易日历管理模块 (Skill 独立版)

功能：
1. 从 Tushare 获取交易日历并持久化到 SQLite
2. 提供查询接口获取最近交易日
3. 支持获取"今天"和"昨天"（都是交易日）的日期对

数据表结构：
- trade_cal: 交易日历表，包含 exchange, cal_date, is_open, pretrade_date
"""

import os
import sqlite3
from datetime import datetime, timedelta
from typing import Optional, Tuple, List
from pathlib import Path

import pandas as pd


class TradeCalendarManager:
    """交易日历管理器"""
    
    def __init__(self, db_path: Optional[str] = None, tushare_pro=None):
        """
        初始化交易日历管理器
        
        Args:
            db_path: SQLite数据库路径，默认使用项目根目录下的 data/daily_data.db
            tushare_pro: Tushare Pro API 实例，用于获取数据
        """
        if db_path is None:
            # 默认路径：项目根目录/data/daily_data.db（与其他模块一致）
            project_root = Path(__file__).parent.parent.parent.parent.parent
            db_path = project_root / "data" / "daily_data.db"
        
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.pro = tushare_pro
        
        self._init_database()
    
    def _init_database(self):
        """初始化数据库表结构"""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS trade_cal (
                    exchange TEXT NOT NULL,
                    cal_date TEXT NOT NULL,
                    is_open INTEGER NOT NULL,
                    pretrade_date TEXT,
                    update_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (exchange, cal_date)
                )
            """)
            
            # 创建索引加速查询
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_trade_cal_date 
                ON trade_cal(cal_date)
            """)
            
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_trade_cal_open 
                ON trade_cal(exchange, is_open, cal_date)
            """)
            
            conn.commit()
    
    def fetch_from_tushare(
        self, 
        start_date: Optional[str] = None, 
        end_date: Optional[str] = None,
        exchange: str = "SSE"
    ) -> pd.DataFrame:
        """
        从 Tushare 获取交易日历数据
        
        接口文档: https://tushare.pro/document/2?doc_id=26
        
        Args:
            start_date: 开始日期 (YYYYMMDD)，默认为3年前
            end_date: 结束日期 (YYYYMMDD)，默认为明年年底
            exchange: 交易所代码，SSE=上交所, SZSE=深交所
            
        Returns:
            DataFrame 包含交易日历数据
        """
        if self.pro is None:
            raise ValueError("Tushare Pro API not initialized. Please provide tushare_pro parameter.")
        
        # 默认日期范围：3年前到明年年底
        if start_date is None:
            start_date = (datetime.now() - timedelta(days=365*3)).strftime('%Y%m%d')
        if end_date is None:
            end_date = (datetime.now() + timedelta(days=365)).strftime('%Y%m%d')
        
        print(f"[TradeCalendar] Fetching data from Tushare: {start_date} ~ {end_date}")
        
        # 调用 Tushare trade_cal 接口
        df = self.pro.trade_cal(
            exchange=exchange,
            start_date=start_date,
            end_date=end_date
        )
        
        if df is not None and not df.empty:
            # 确保字段类型正确
            df['is_open'] = df['is_open'].astype(int)
            print(f"[TradeCalendar] Fetched {len(df)} records")
        
        return df
    
    def update_database(
        self, 
        start_date: Optional[str] = None, 
        end_date: Optional[str] = None,
        exchange: str = "SSE",
        force_update: bool = False
    ) -> int:
        """
        更新本地交易日历数据库
        
        Args:
            start_date: 开始日期
            end_date: 结束日期
            exchange: 交易所代码
            force_update: 是否强制更新（删除已有数据重新获取）
            
        Returns:
            更新的记录数
        """
        # 获取数据
        df = self.fetch_from_tushare(start_date, end_date, exchange)
        
        if df is None or df.empty:
            print("[TradeCalendar] No data fetched from Tushare")
            return 0
        
        with sqlite3.connect(self.db_path) as conn:
            if force_update:
                # 删除指定范围内的数据
                if start_date and end_date:
                    conn.execute(
                        "DELETE FROM trade_cal WHERE exchange = ? AND cal_date BETWEEN ? AND ?",
                        (exchange, start_date, end_date)
                    )
                else:
                    conn.execute("DELETE FROM trade_cal WHERE exchange = ?", (exchange,))
            
            # 插入数据
            records = [
                (row['exchange'], row['cal_date'], int(row['is_open']), row.get('pretrade_date'))
                for _, row in df.iterrows()
            ]
            
            conn.executemany(
                """
                INSERT OR REPLACE INTO trade_cal 
                (exchange, cal_date, is_open, pretrade_date, update_time)
                VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
                """,
                records
            )
            
            conn.commit()
            print(f"[TradeCalendar] Updated {len(records)} records to database")
            return len(records)
    
    def is_trading_day(self, date: str, exchange: str = "SSE") -> bool:
        """
        判断指定日期是否为交易日
        
        Args:
            date: 日期 (YYYYMMDD)
            exchange: 交易所代码
            
        Returns:
            True if trading day, False otherwise
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                "SELECT is_open FROM trade_cal WHERE exchange = ? AND cal_date = ?",
                (exchange, date)
            )
            result = cursor.fetchone()
            
            if result is None:
                # 数据库中没有该日期，尝试更新
                print(f"[TradeCalendar] Date {date} not in database, updating...")
                self.update_database(date, date, exchange)
                return self.is_trading_day(date, exchange)
            
            return result[0] == 1
    
    def get_previous_trading_day(self, date: str, exchange: str = "SSE") -> Optional[str]:
        """
        获取指定日期的前一个交易日
        
        Args:
            date: 日期 (YYYYMMDD)
            exchange: 交易所代码
            
        Returns:
            前一个交易日的日期字符串，如果找不到则返回 None
        """
        # 首先尝试从数据库中获取 pretrade_date
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                "SELECT pretrade_date FROM trade_cal WHERE exchange = ? AND cal_date = ?",
                (exchange, date)
            )
            result = cursor.fetchone()
            
            if result and result[0]:
                return result[0]
            
            # 如果没有 pretrade_date，查询最近的一个交易日
            cursor = conn.execute(
                """
                SELECT cal_date FROM trade_cal 
                WHERE exchange = ? AND cal_date < ? AND is_open = 1
                ORDER BY cal_date DESC LIMIT 1
                """,
                (exchange, date)
            )
            result = cursor.fetchone()
            
            if result:
                return result[0]
        
        return None
    
    def get_next_trading_day(self, date: str, exchange: str = "SSE") -> Optional[str]:
        """
        获取指定日期的下一个交易日
        
        Args:
            date: 日期 (YYYYMMDD)
            exchange: 交易所代码
            
        Returns:
            下一个交易日的日期字符串，如果找不到则返回 None
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                """
                SELECT cal_date FROM trade_cal 
                WHERE exchange = ? AND cal_date > ? AND is_open = 1
                ORDER BY cal_date ASC LIMIT 1
                """,
                (exchange, date)
            )
            result = cursor.fetchone()
            
            if result:
                return result[0]
        
        return None
    
    def get_recent_trading_days_pair(
        self, 
        reference_date: Optional[str] = None,
        exchange: str = "SSE"
    ) -> Tuple[Optional[str], Optional[str]]:
        """
        获取最近两个交易日的日期对 (today, yesterday)
        
        这个方法是核心功能，用于轮询时获取当天和前一天的交易日。
        如果 reference_date 是交易日，则返回 (reference_date, 前一个交易日)。
        如果 reference_date 不是交易日，则返回 (最近一个交易日, 其前一个交易日)。
        
        Args:
            reference_date: 参考日期 (YYYYMMDD)，默认为今天
            exchange: 交易所代码
            
        Returns:
            Tuple (today_trading_day, yesterday_trading_day)
            如果找不到足够的数据，可能返回 None
        """
        if reference_date is None:
            reference_date = datetime.now().strftime('%Y%m%d')
        
        # 确保数据库中有足够的数据
        self._ensure_data_coverage(reference_date, exchange)
        
        # 判断 reference_date 是否为交易日
        if self.is_trading_day(reference_date, exchange):
            today = reference_date
        else:
            # 找到最近的一个交易日（在 reference_date 或之前）
            today = self._get_nearest_trading_day(reference_date, exchange, direction='backward')
        
        if today is None:
            return None, None
        
        # 获取 today 的前一个交易日
        yesterday = self.get_previous_trading_day(today, exchange)
        
        return today, yesterday
    
    def _get_nearest_trading_day(
        self, 
        date: str, 
        exchange: str, 
        direction: str = 'backward'
    ) -> Optional[str]:
        """
        获取距离指定日期最近的交易日
        
        Args:
            date: 参考日期
            exchange: 交易所代码
            direction: 'backward' 查找之前最近的，'forward' 查找之后最近的
            
        Returns:
            最近交易日的日期
        """
        with sqlite3.connect(self.db_path) as conn:
            if direction == 'backward':
                cursor = conn.execute(
                    """
                    SELECT cal_date FROM trade_cal 
                    WHERE exchange = ? AND cal_date <= ? AND is_open = 1
                    ORDER BY cal_date DESC LIMIT 1
                    """,
                    (exchange, date)
                )
            else:
                cursor = conn.execute(
                    """
                    SELECT cal_date FROM trade_cal 
                    WHERE exchange = ? AND cal_date >= ? AND is_open = 1
                    ORDER BY cal_date ASC LIMIT 1
                    """,
                    (exchange, date)
                )
            
            result = cursor.fetchone()
            return result[0] if result else None
    
    def _ensure_data_coverage(self, date: str, exchange: str):
        """
        确保数据库中包含指定日期附近的数据
        
        当查询日期距离数据库最大交易日期不多（默认30天）时，
        自动获取一段时间之后的交易日历。
        
        Args:
            date: 参考日期
            exchange: 交易所代码
        """
        # 检查数据库中是否有该日期的数据
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                "SELECT COUNT(*) FROM trade_cal WHERE exchange = ? AND cal_date = ?",
                (exchange, date)
            )
            count = cursor.fetchone()[0]
            
            if count == 0:
                # 需要更新数据 - 获取前后一段时间的数据
                start_date = (datetime.strptime(date, '%Y%m%d') - timedelta(days=60)).strftime('%Y%m%d')
                end_date = (datetime.strptime(date, '%Y%m%d') + timedelta(days=90)).strftime('%Y%m%d')
                print(f"[TradeCalendar] Auto-updating data for {date}...")
                self.update_database(start_date, end_date, exchange)
            else:
                # 检查是否需要更新未来数据（距离最大日期不足30天）
                cursor = conn.execute(
                    "SELECT MAX(cal_date) FROM trade_cal WHERE exchange = ?",
                    (exchange,)
                )
                max_date = cursor.fetchone()[0]
                if max_date:
                    max_dt = datetime.strptime(max_date, '%Y%m%d')
                    query_dt = datetime.strptime(date, '%Y%m%d')
                    days_until_max = (max_dt - query_dt).days
                    
                    if days_until_max < 30:
                        # 需要更新未来数据
                        start_date = max_date
                        end_date = (query_dt + timedelta(days=180)).strftime('%Y%m%d')
                        print(f"[TradeCalendar] Data expiring soon ({days_until_max} days left), auto-updating...")
                        self.update_database(start_date, end_date, exchange)
    
    def get_trading_days_between(
        self, 
        start_date: str, 
        end_date: str, 
        exchange: str = "SSE"
    ) -> List[str]:
        """
        获取两个日期之间的所有交易日
        
        Args:
            start_date: 开始日期 (YYYYMMDD)
            end_date: 结束日期 (YYYYMMDD)
            exchange: 交易所代码
            
        Returns:
            交易日列表
        """
        self._ensure_data_coverage(start_date, exchange)
        self._ensure_data_coverage(end_date, exchange)
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                """
                SELECT cal_date FROM trade_cal 
                WHERE exchange = ? AND cal_date BETWEEN ? AND ? AND is_open = 1
                ORDER BY cal_date ASC
                """,
                (exchange, start_date, end_date)
            )
            return [row[0] for row in cursor.fetchall()]
    
    def get_last_n_trading_days(
        self, 
        n: int, 
        reference_date: Optional[str] = None,
        exchange: str = "SSE"
    ) -> List[str]:
        """
        获取参考日期前 N 个交易日
        
        Args:
            n: 需要获取的交易日数量
            reference_date: 参考日期，默认为今天
            exchange: 交易所代码
            
        Returns:
            交易日列表（从新到旧）
        """
        if reference_date is None:
            reference_date = datetime.now().strftime('%Y%m%d')
        
        self._ensure_data_coverage(reference_date, exchange)
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                """
                SELECT cal_date FROM trade_cal 
                WHERE exchange = ? AND cal_date <= ? AND is_open = 1
                ORDER BY cal_date DESC LIMIT ?
                """,
                (exchange, reference_date, n)
            )
            return [row[0] for row in cursor.fetchall()]
    
    def get_database_info(self) -> dict:
        """获取数据库信息"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute("SELECT COUNT(*) FROM trade_cal")
            total_records = cursor.fetchone()[0]
            
            cursor = conn.execute("SELECT COUNT(*) FROM trade_cal WHERE is_open = 1")
            trading_days = cursor.fetchone()[0]
            
            cursor = conn.execute(
                "SELECT MIN(cal_date), MAX(cal_date) FROM trade_cal"
            )
            date_range = cursor.fetchone()
            
            return {
                'db_path': str(self.db_path),
                'total_records': total_records,
                'trading_days': trading_days,
                'date_range': {
                    'start': date_range[0],
                    'end': date_range[1]
                } if date_range[0] else None
            }


# 单例模式，方便全局使用
_calendar_manager: Optional[TradeCalendarManager] = None


def get_calendar_manager(tushare_pro=None, db_path=None) -> TradeCalendarManager:
    """
    获取交易日历管理器单例
    
    Args:
        tushare_pro: Tushare Pro API 实例（首次调用时需要）
        db_path: 数据库路径（首次调用时可选）
        
    Returns:
        TradeCalendarManager 实例
    """
    global _calendar_manager
    if _calendar_manager is None:
        _calendar_manager = TradeCalendarManager(db_path, tushare_pro)
    return _calendar_manager


if __name__ == "__main__":
    # 设置 Windows 控制台 UTF-8 编码
    if sys.platform == 'win32':
        import io
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')
    
    # 测试代码
    from tushare_client import TushareClient
    
    print("=" * 60)
    print("Trade Calendar Manager Test (Skill Version)")
    print("=" * 60)
    
    client = TushareClient()
    cal = TradeCalendarManager(tushare_pro=client.pro)
    
    # 数据库信息
    print("\n1. Database info:")
    info = cal.get_database_info()
    for key, value in info.items():
        print(f"   {key}: {value}")
    
    # 测试获取交易日对
    print("\n2. Testing get_recent_trading_days_pair:")
    
    test_dates = [
        datetime.now().strftime('%Y%m%d'),  # 今天
        "20250127",  # 交易日
        "20250126",  # 周日（非交易日）
        "20250125",  # 周六（非交易日）
    ]
    
    for date in test_dates:
        today, yesterday = cal.get_recent_trading_days_pair(date)
        is_open = cal.is_trading_day(date)
        status = "交易日" if is_open else "非交易日"
        print(f"   {date} ({status}): today={today}, yesterday={yesterday}")
    
    # 测试获取最近N个交易日
    print("\n3. Testing get_last_n_trading_days:")
    last_5 = cal.get_last_n_trading_days(5)
    print(f"   最近5个交易日: {last_5}")
    
    print("\n" + "=" * 60)
    print("Test completed!")
    print("=" * 60)
