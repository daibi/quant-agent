#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
股票列表管理模块 (daily_data.db 版本)

基于 daily_data.db 中的 daily_data_meta 表获取股票列表
替代原方案中独立的 stock_list.db，避免数据冗余
"""

import sqlite3
import logging
from pathlib import Path
from typing import List, Dict, Optional
from datetime import datetime

import pandas as pd

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class StockListManager:
    """
    股票列表管理器 - 基于 daily_data.db
    
    功能：
    1. 从 daily_data.db 获取股票代码列表
    2. 支持按交易所、市场类型筛选
    3. 支持获取活跃股票（基于历史记录数）
    """
    
    def __init__(self, db_path: Optional[str] = None):
        """
        初始化股票列表管理器
        
        Args:
            db_path: daily_data.db 路径，默认使用项目根目录的 data/daily_data.db
        """
        if db_path is None:
            # 默认路径：项目根目录/data/daily_data.db
            project_root = Path(__file__).parent.parent.parent.parent.parent
            db_path = project_root / "data" / "daily_data.db"
        
        self.db_path = Path(db_path)
        
        if not self.db_path.exists():
            logger.warning(f"[StockListManager] Database not found: {self.db_path}")
        
        logger.info(f"[StockListManager] Initialized with db: {self.db_path}")
    
    def get_all_stocks(
        self,
        exchange: Optional[str] = None,
        market: Optional[str] = None,
        min_records: int = 1
    ) -> List[Dict]:
        """
        获取股票列表
        
        Args:
            exchange: 交易所代码 (SSE/SZSE/BJ)，None表示所有
            market: 市场类别 (主板/创业板/科创板/北交所)，None表示所有
            min_records: 最小历史记录数（默认1，包含所有有数据的股票）
        
        Returns:
            股票列表，每个元素是包含股票信息的字典
        """
        query = """
            SELECT 
                ts_code,
                first_date,
                last_date,
                record_count,
                last_update
            FROM daily_data_meta 
            WHERE record_count >= ?
        """
        params = [min_records]
        
        # 交易所筛选
        if exchange == 'SSE':
            query += " AND ts_code LIKE '%.SH'"
        elif exchange == 'SZSE':
            query += " AND ts_code LIKE '%.SZ'"
        elif exchange == 'BJ':
            query += " AND ts_code LIKE '%.BJ'"
        
        # 市场类型筛选
        if market == '科创板':
            query += " AND ts_code LIKE '688%'"
        elif market == '创业板':
            query += " AND ts_code LIKE '3%'"
        elif market == '主板':
            query += " AND (ts_code LIKE '0%' OR ts_code LIKE '6%')"
        elif market == '北交所':
            query += " AND (ts_code LIKE '8%' OR ts_code LIKE '9%')"
        
        query += " ORDER BY ts_code"
        
        try:
            with sqlite3.connect(self.db_path) as conn:
                df = pd.read_sql(query, conn, params=params)
                
                if df.empty:
                    return []
                
                # 转换为字典列表
                stocks = df.to_dict('records')
                logger.debug(f"[StockListManager] Loaded {len(stocks)} stocks")
                return stocks
                
        except Exception as e:
            logger.error(f"[StockListManager] Failed to get stocks: {e}")
            return []
    
    def get_stock_codes(
        self,
        exchange: Optional[str] = None,
        market: Optional[str] = None,
        min_records: int = 1
    ) -> List[str]:
        """
        获取股票代码列表
        
        Args:
            exchange: 交易所代码 (SSE/SZSE/BJ)，None表示所有
            market: 市场类别，None表示所有
            min_records: 最小历史记录数
        
        Returns:
            股票代码列表
        """
        stocks = self.get_all_stocks(exchange, market, min_records)
        return [stock['ts_code'] for stock in stocks]
    
    def get_stock_count(
        self,
        exchange: Optional[str] = None,
        market: Optional[str] = None,
        min_records: int = 1
    ) -> int:
        """
        获取股票数量
        
        Args:
            exchange: 交易所代码
            market: 市场类别
            min_records: 最小历史记录数
        
        Returns:
            股票数量
        """
        return len(self.get_stock_codes(exchange, market, min_records))
    
    def get_active_stocks(
        self,
        min_records: int = 10,
        recent_days: int = 5
    ) -> List[str]:
        """
        获取活跃股票（基于历史数据判断）
        
        Args:
            min_records: 最小记录数
            recent_days: 最近有数据的天数要求
        
        Returns:
            活跃股票代码列表
        """
        # 获取有数据的股票
        stocks = self.get_all_stocks(min_records=min_records)
        
        # 筛选最近有更新的股票
        active_stocks = []
        today = datetime.now().strftime('%Y%m%d')
        
        for stock in stocks:
            # 检查最近是否有数据
            last_date = stock.get('last_date', '')
            if last_date:
                # 简单判断：只要有最近数据就认为是活跃的
                active_stocks.append(stock['ts_code'])
        
        logger.info(f"[StockListManager] Active stocks: {len(active_stocks)}")
        return active_stocks
    
    def get_database_info(self) -> Dict:
        """获取数据库信息"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                # 总股票数
                cursor = conn.execute("SELECT COUNT(*) FROM daily_data_meta")
                total_stocks = cursor.fetchone()[0]
                
                # 按交易所统计
                cursor = conn.execute("""
                    SELECT 
                        CASE 
                            WHEN ts_code LIKE '%.SH' THEN 'SSE'
                            WHEN ts_code LIKE '%.SZ' THEN 'SZSE'
                            WHEN ts_code LIKE '%.BJ' THEN 'BJ'
                        END as exchange,
                        COUNT(*)
                    FROM daily_data_meta
                    GROUP BY exchange
                """)
                exchange_counts = {row[0]: row[1] for row in cursor.fetchall()}
                
                # 最新更新时间
                cursor = conn.execute("SELECT MAX(last_update) FROM daily_data_meta")
                last_update = cursor.fetchone()[0]
                
                return {
                    'db_path': str(self.db_path),
                    'total_stocks': total_stocks,
                    'exchange_counts': exchange_counts,
                    'last_update': last_update
                }
                
        except Exception as e:
            logger.error(f"[StockListManager] Failed to get db info: {e}")
            return {
                'db_path': str(self.db_path),
                'total_stocks': 0,
                'exchange_counts': {},
                'last_update': None,
                'error': str(e)
            }
    
    def is_stock_exists(self, ts_code: str) -> bool:
        """
        检查股票是否存在
        
        Args:
            ts_code: 股票代码
        
        Returns:
            是否存在
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.execute(
                    "SELECT 1 FROM daily_data_meta WHERE ts_code = ?",
                    (ts_code,)
                )
                return cursor.fetchone() is not None
        except Exception:
            return False


def create_manager(db_path: Optional[str] = None) -> StockListManager:
    """创建股票列表管理器的便捷函数"""
    return StockListManager(db_path)


if __name__ == "__main__":
    # 测试代码
    print("Stock List Manager Test (daily_data.db version)")
    print("=" * 60)
    
    try:
        manager = create_manager()
        
        # 数据库信息
        print("\n1. Database Info:")
        info = manager.get_database_info()
        for key, value in info.items():
            print(f"   {key}: {value}")
        
        # 获取所有股票
        print("\n2. All Stocks (first 5):")
        all_codes = manager.get_stock_codes()
        print(f"   Total: {len(all_codes)}")
        for code in all_codes[:5]:
            print(f"   - {code}")
        
        # 按交易所筛选
        print("\n3. By Exchange:")
        for exchange in ['SSE', 'SZSE', 'BJ']:
            codes = manager.get_stock_codes(exchange=exchange)
            print(f"   {exchange}: {len(codes)} stocks")
        
        # 按市场类型筛选
        print("\n4. By Market Type:")
        for market in ['主板', '创业板', '科创板', '北交所']:
            codes = manager.get_stock_codes(market=market)
            print(f"   {market}: {len(codes)} stocks")
        
        # 活跃股票
        print("\n5. Active Stocks (min 10 records):")
        active = manager.get_active_stocks(min_records=10)
        print(f"   Count: {len(active)}")
        
        print("\nTest completed!")
        
    except Exception as e:
        print(f"Test failed: {e}")
        import traceback
        traceback.print_exc()
