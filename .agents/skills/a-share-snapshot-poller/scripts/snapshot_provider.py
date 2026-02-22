#!/usr/bin/env python3
"""
统一快照查询接口 - 智能选择最优查询策略

根据测试数据：
- 通配符并行查询: 0.41s / 5请求 (推荐用于全市场)
- 股票列表分批查询: 0.93s / 19请求 (推荐用于小股票池)
"""

import time
import sqlite3
import logging
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Dict, Optional, Callable
from dataclasses import dataclass
from enum import Enum

import pandas as pd

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class QueryStrategy(Enum):
    """查询策略"""
    WILDCARD = "wildcard"      # 通配符查询（适合全市场）
    BATCH = "batch"            # 分批查询（适合小股票池）
    AUTO = "auto"              # 自动选择


@dataclass
class QueryResult:
    """查询结果"""
    data: pd.DataFrame
    strategy: QueryStrategy
    elapsed_time: float
    request_count: int
    stock_count: int


class SnapshotProvider:
    """
    统一快照查询接口
    
    使用示例:
        provider = SnapshotProvider(tushare_pro=pro)
        
        # 方式1: 自动选择最优策略
        result = provider.get_snapshot()
        
        # 方式2: 指定通配符查询（全市场）
        result = provider.get_snapshot_by_wildcard()
        
        # 方式3: 指定股票列表查询
        result = provider.get_snapshot_by_codes(['000001.SZ', '600000.SH'])
    """
    
    # 市场通配符配置（基于测试结果优化）
    MARKET_PATTERNS = {
        'sse': '6*.SH,688*.SH',      # 上交所（主板+科创板）
        'szse': '0*.SZ,3*.SZ',        # 深交所（主板+创业板）
        'bjse': '8*.BJ,9*.BJ',        # 北交所
    }
    
    # 性能阈值（基于测试数据）
    WILDCARD_THRESHOLD = 1000       # >1000只股票时优先通配符
    BATCH_SIZE = 500                # 每批股票数（Tushare限制6000）
    MAX_WORKERS = 5                 # 最大并行线程数
    
    def __init__(self, tushare_pro, daily_db_path: Optional[str] = None):
        """
        初始化
        
        Args:
            tushare_pro: Tushare Pro API 实例
            daily_db_path: daily_data.db 路径，默认使用项目根目录
        """
        self.pro = tushare_pro
        
        if daily_db_path is None:
            project_root = Path(__file__).parent.parent.parent.parent.parent
            daily_db_path = project_root / "data" / "daily_data.db"
        
        self.daily_db_path = Path(daily_db_path)
        
        logger.info(f"SnapshotProvider initialized, daily_db: {self.daily_db_path}")
    
    def get_snapshot(
        self,
        stock_codes: Optional[List[str]] = None,
        strategy: QueryStrategy = QueryStrategy.AUTO
    ) -> QueryResult:
        """
        获取快照数据（智能选择策略）
        
        Args:
            stock_codes: 股票代码列表，None表示全市场
            strategy: 查询策略，AUTO时自动选择
        
        Returns:
            QueryResult 包含数据和元信息
        """
        # 自动选择策略
        if strategy == QueryStrategy.AUTO:
            if stock_codes is None or len(stock_codes) > self.WILDCARD_THRESHOLD:
                strategy = QueryStrategy.WILDCARD
                logger.info(f"Auto-selected WILDCARD strategy (stock count: {len(stock_codes) if stock_codes else 'all'})")
            else:
                strategy = QueryStrategy.BATCH
                logger.info(f"Auto-selected BATCH strategy (stock count: {len(stock_codes)})")
        
        # 执行查询
        if strategy == QueryStrategy.WILDCARD:
            return self._query_by_wildcard(stock_codes)
        else:
            codes = stock_codes or self._get_all_codes_from_db()
            return self._query_by_codes(codes)
    
    def get_snapshot_by_wildcard(
        self,
        markets: Optional[List[str]] = None
    ) -> QueryResult:
        """
        使用通配符查询（推荐用于全市场或整个板块）
        
        Args:
            markets: 市场列表，如 ['sse', 'szse']，None表示全市场
        
        Returns:
            QueryResult
        """
        return self._query_by_wildcard(markets=markets)
    
    def get_snapshot_by_codes(
        self,
        stock_codes: List[str],
        batch_size: Optional[int] = None
    ) -> QueryResult:
        """
        使用股票代码分批查询（推荐用于自定义股票池）
        
        Args:
            stock_codes: 股票代码列表
            batch_size: 每批数量，默认使用配置值
        
        Returns:
            QueryResult
        """
        return self._query_by_codes(stock_codes, batch_size)
    
    def _query_by_wildcard(
        self,
        stock_codes: Optional[List[str]] = None,
        markets: Optional[List[str]] = None
    ) -> QueryResult:
        """通配符查询实现"""
        start_time = time.time()
        
        # 确定查询的市场
        if markets:
            patterns = [self.MARKET_PATTERNS[m] for m in markets if m in self.MARKET_PATTERNS]
        else:
            # 合并为3个大类，减少请求次数
            patterns = [
                '6*.SH,688*.SH',   # 上交所
                '0*.SZ,3*.SZ',      # 深交所
                '8*.BJ,9*.BJ',      # 北交所
            ]
        
        logger.info(f"Wildcard query with {len(patterns)} patterns: {patterns}")
        
        all_data = []
        request_count = 0
        
        def fetch_pattern(pattern):
            try:
                df = self.pro.rt_k(ts_code=pattern)
                return df, True
            except Exception as e:
                logger.error(f"Query failed for pattern {pattern}: {e}")
                return None, False
        
        # 并行查询各市场
        with ThreadPoolExecutor(max_workers=len(patterns)) as executor:
            futures = {executor.submit(fetch_pattern, p): p for p in patterns}
            
            for future in as_completed(futures):
                pattern = futures[future]
                df, success = future.result()
                request_count += 1
                
                if success and df is not None and not df.empty:
                    all_data.append(df)
                    logger.debug(f"Pattern {pattern}: {len(df)} stocks")
        
        # 合并数据
        if all_data:
            combined = pd.concat(all_data, ignore_index=True)
            combined = combined.drop_duplicates(subset=['ts_code'])
        else:
            combined = pd.DataFrame()
        
        # 如有指定股票列表，进行过滤
        if stock_codes:
            combined = combined[combined['ts_code'].isin(stock_codes)]
        
        elapsed = time.time() - start_time
        
        return QueryResult(
            data=combined,
            strategy=QueryStrategy.WILDCARD,
            elapsed_time=elapsed,
            request_count=request_count,
            stock_count=len(combined)
        )
    
    def _query_by_codes(
        self,
        stock_codes: List[str],
        batch_size: Optional[int] = None
    ) -> QueryResult:
        """分批查询实现"""
        start_time = time.time()
        batch_size = batch_size or self.BATCH_SIZE
        
        # 分批
        batches = [
            stock_codes[i:i+batch_size]
            for i in range(0, len(stock_codes), batch_size)
        ]
        
        logger.info(f"Batch query: {len(stock_codes)} stocks in {len(batches)} batches")
        
        all_data = []
        request_count = 0
        
        def fetch_batch(batch):
            try:
                codes_str = ','.join(batch)
                df = self.pro.rt_k(ts_code=codes_str)
                return df, True
            except Exception as e:
                logger.error(f"Batch query failed: {e}")
                return None, False
        
        # 并行查询
        with ThreadPoolExecutor(max_workers=self.MAX_WORKERS) as executor:
            futures = [executor.submit(fetch_batch, batch) for batch in batches]
            
            for future in as_completed(futures):
                df, success = future.result()
                request_count += 1
                
                if success and df is not None and not df.empty:
                    all_data.append(df)
        
        # 合并
        if all_data:
            combined = pd.concat(all_data, ignore_index=True)
            combined = combined.drop_duplicates(subset=['ts_code'])
        else:
            combined = pd.DataFrame()
        
        elapsed = time.time() - start_time
        
        return QueryResult(
            data=combined,
            strategy=QueryStrategy.BATCH,
            elapsed_time=elapsed,
            request_count=request_count,
            stock_count=len(combined)
        )
    
    def _get_all_codes_from_db(self) -> List[str]:
        """从 daily_data.db 获取所有股票代码"""
        if not self.daily_db_path.exists():
            logger.warning(f"Database not found: {self.daily_db_path}")
            return []
        
        try:
            with sqlite3.connect(self.daily_db_path) as conn:
                cursor = conn.execute("SELECT DISTINCT ts_code FROM daily_data_meta")
                codes = [row[0] for row in cursor.fetchall()]
                logger.info(f"Loaded {len(codes)} codes from daily_data.db")
                return codes
        except Exception as e:
            logger.error(f"Failed to load codes from db: {e}")
            return []
    
    def get_codes_by_filter(
        self,
        exchange: Optional[str] = None,
        market: Optional[str] = None,
        min_records: int = 10
    ) -> List[str]:
        """
        根据条件从 daily_data.db 筛选股票
        
        Args:
            exchange: 交易所 (sse/szse/bj)
            market: 市场类型 (主板/创业板/科创板/北交所)
            min_records: 最小历史记录数
        
        Returns:
            股票代码列表
        """
        if not self.daily_db_path.exists():
            return []
        
        query = """
            SELECT ts_code 
            FROM daily_data_meta 
            WHERE record_count >= ?
        """
        params = [min_records]
        
        # 交易所筛选
        if exchange == 'sse':
            query += " AND ts_code LIKE '%.SH'"
        elif exchange == 'szse':
            query += " AND ts_code LIKE '%.SZ'"
        elif exchange == 'bj':
            query += " AND ts_code LIKE '%.BJ'"
        
        # 市场类型筛选（通过代码前缀）
        if market == '科创板':
            query += " AND ts_code LIKE '688%'"
        elif market == '创业板':
            query += " AND ts_code LIKE '3%'"
        elif market == '主板':
            query += " AND (ts_code LIKE '0%' OR ts_code LIKE '6%')"
        elif market == '北交所':
            query += " AND (ts_code LIKE '8%' OR ts_code LIKE '9%')"
        
        try:
            with sqlite3.connect(self.daily_db_path) as conn:
                cursor = conn.execute(query, params)
                codes = [row[0] for row in cursor.fetchall()]
                return codes
        except Exception as e:
            logger.error(f"Filter query failed: {e}")
            return []


# 便捷函数
def create_provider(tushare_pro, daily_db_path: Optional[str] = None) -> SnapshotProvider:
    """创建快照查询器"""
    return SnapshotProvider(tushare_pro, daily_db_path)


if __name__ == "__main__":
    # 测试代码
    import os
    from dotenv import load_dotenv
    
    load_dotenv()
    
    print("SnapshotProvider Test")
    print("=" * 60)
    
    try:
        token = os.getenv('TUSHARE_TOKEN')
        ts.set_token(token)
        pro = ts.pro_api()
        
        provider = create_provider(pro)
        
        # 测试1: 自动选择策略（全市场）
        print("\n[Test 1] Auto strategy (full market)")
        result = provider.get_snapshot()
        print(f"  Strategy: {result.strategy.value}")
        print(f"  Elapsed: {result.elapsed_time:.2f}s")
        print(f"  Requests: {result.request_count}")
        print(f"  Stocks: {result.stock_count}")
        
        # 测试2: 指定股票列表
        print("\n[Test 2] Small stock pool (batch strategy)")
        codes = provider.get_codes_by_filter(exchange='sse')[:100]  # 前100只
        result = provider.get_snapshot(stock_codes=codes)
        print(f"  Strategy: {result.strategy.value}")
        print(f"  Elapsed: {result.elapsed_time:.2f}s")
        print(f"  Requests: {result.request_count}")
        print(f"  Stocks: {result.stock_count}")
        
        print("\nTest completed!")
        
    except Exception as e:
        print(f"Test failed: {e}")
        import traceback
        traceback.print_exc()
