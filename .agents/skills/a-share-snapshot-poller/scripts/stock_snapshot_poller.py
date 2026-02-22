#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
股票快照轮询管理模块 (通配符并行查询优化版)

基于性能测试结果，使用各市场通配符并行查询替代分批查询：
- 上交所: '6*.SH,688*.SH' (主板+科创板)
- 深交所: '0*.SZ,3*.SZ' (主板+创业板)
- 北交所: '8*.BJ,9*.BJ'

性能对比：
- 通配符并行: ~0.41s / 3请求
- 分批查询: ~0.93s / 19请求
- 加速比: 2.27x
"""

import time
import threading
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Dict, Optional, Callable, Any
from datetime import datetime
from pathlib import Path
import sys

import pandas as pd

# 添加当前目录到路径
sys.path.insert(0, str(Path(__file__).parent))

from tushare_client import TushareClient

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class StockSnapshotPoller:
    """
    股票快照轮询管理器 - 通配符并行查询优化版
    
    核心变更：
    1. 使用市场通配符并行查询（3请求覆盖全市场）
    2. 移除对 stock_list_manager 的依赖（可选）
    3. 支持回调机制处理实时数据
    """
    
    # 市场通配符配置
    MARKET_PATTERNS = {
        'sse': '6*.SH,688*.SH',      # 上交所（主板+科创板）
        'szse': '0*.SZ,3*.SZ',        # 深交所（主板+创业板）
        'bjse': '8*.BJ,9*.BJ',        # 北交所
    }
    
    # 交易所代码映射（用于筛选）
    EXCHANGE_PATTERNS = {
        'SSE': ['6*.SH', '688*.SH'],
        'SZSE': ['0*.SZ', '3*.SZ'],
        'BJ': ['8*.BJ', '9*.BJ'],
    }
    
    def __init__(self, tushare_pro=None, max_workers: int = 3):
        """
        初始化股票快照轮询管理器
        
        Args:
            tushare_pro: Tushare Pro API 实例
            max_workers: 最大并行工作线程数（默认3，对应3个市场）
        """
        self.pro = tushare_pro
        self.max_workers = max_workers
        
        # 轮询状态
        self._is_running = False
        self._polling_thread = None
        self._stop_event = threading.Event()
        
        # 统计信息
        self._stats = {
            'total_polls': 0,
            'total_stocks': 0,
            'total_requests': 0,
            'start_time': None,
            'last_poll_time': None,
            'avg_poll_time': 0.0
        }
        
        # 锁用于线程安全
        self._lock = threading.Lock()
        
        logger.info(f"[StockSnapshotPoller] Initialized with {max_workers} workers")
    
    # rt_k 接口返回的完整字段列表（必须显式指定 fields 参数才能获取盘口数据）
    # 参考文档: https://tushare.pro/document/2?doc_id=372
    RT_K_FIELDS = 'ts_code,name,pre_close,high,open,low,close,vol,amount,num,ask_price1,ask_volume1,bid_price1,bid_volume1,trade_time'
    
    def _fetch_market(self, pattern: str) -> Optional[pd.DataFrame]:
        """
        查询单个市场的快照数据
        
        Args:
            pattern: 通配符模式，如 '6*.SH,688*.SH'
        
        Returns:
            DataFrame or None
        """
        if self.pro is None:
            return None
        
        try:
            # 必须显式指定 fields 参数才能获取 ask_price1/bid_price1 等盘口数据
            df = self.pro.rt_k(ts_code=pattern, fields=self.RT_K_FIELDS)
            
            if df is None or df.empty:
                logger.warning(f"[StockSnapshotPoller] Empty data for pattern: {pattern}")
                return None
            
            # 定义完整的字段列表（用于确保字段顺序和完整性）
            all_fields = [
                'ts_code', 'name', 'pre_close', 'high', 'open', 'low', 
                'close', 'vol', 'amount', 'num',
                'ask_price1', 'ask_volume1', 'bid_price1', 'bid_volume1', 'trade_time'
            ]
            
            # 确保所有字段存在（不存在的填充 None）
            for field in all_fields:
                if field not in df.columns:
                    df[field] = None
            
            # 选择并排序字段
            df = df[all_fields].copy()
            
            # 添加本地查询时间
            df['query_time'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            
            logger.debug(f"[StockSnapshotPoller] Fetched {len(df)} stocks for {pattern}")
            return df
            
        except Exception as e:
            logger.error(f"[StockSnapshotPoller] Failed to fetch {pattern}: {e}")
            return None
    
    def get_snapshot_all_markets(
        self,
        exchange: Optional[str] = None,
        callback: Optional[Callable[[pd.DataFrame], Any]] = None
    ) -> pd.DataFrame:
        """
        获取全市场或指定交易所的快照数据（通配符并行查询）
        
        Args:
            exchange: 交易所筛选 (SSE/SZSE/BJ)，None表示所有市场
            callback: 可选的回调函数，每个市场数据返回时调用
        
        Returns:
            DataFrame 包含所有快照数据
        """
        if self.pro is None:
            raise ValueError("Tushare Pro API not initialized")
        
        # 确定要查询的市场
        if exchange and exchange in self.EXCHANGE_PATTERNS:
            # 指定交易所：合并为该交易所的所有模式
            patterns = [','.join(self.EXCHANGE_PATTERNS[exchange])]
        else:
            # 全市场：3个并行查询
            patterns = list(self.MARKET_PATTERNS.values())
        
        logger.info(f"[StockSnapshotPoller] Querying {len(patterns)} market(s): {patterns}")
        
        start_time = time.time()
        all_data = []
        request_count = 0
        
        # 并行查询各市场
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            future_to_pattern = {
                executor.submit(self._fetch_market, pattern): pattern 
                for pattern in patterns
            }
            
            for future in as_completed(future_to_pattern):
                pattern = future_to_pattern[future]
                
                try:
                    df = future.result()
                    
                    if df is not None and not df.empty:
                        all_data.append(df)
                        request_count += 1
                        
                        # 调用回调函数（如提供）
                        if callback:
                            callback(df)
                        
                        logger.info(f"[StockSnapshotPoller] Market {pattern}: {len(df)} stocks")
                    else:
                        logger.warning(f"[StockSnapshotPoller] Market {pattern}: no data")
                        
                except Exception as e:
                    logger.error(f"[StockSnapshotPoller] Error processing {pattern}: {e}")
        
        # 合并所有市场数据
        if all_data:
            combined_df = pd.concat(all_data, ignore_index=True)
            # 去重（理论上不应有重复，但以防万一）
            combined_df = combined_df.drop_duplicates(subset=['ts_code'])
        else:
            combined_df = pd.DataFrame()
        
        elapsed = time.time() - start_time
        
        # 更新统计
        with self._lock:
            self._stats['total_polls'] += 1
            self._stats['total_stocks'] += len(combined_df)
            self._stats['total_requests'] += request_count
            self._stats['last_poll_time'] = datetime.now()
            
            # 更新平均轮询时间
            n = self._stats['total_polls']
            self._stats['avg_poll_time'] = (
                (self._stats['avg_poll_time'] * (n - 1) + elapsed) / n
            )
        
        logger.info(
            f"[StockSnapshotPoller] Poll completed: {len(combined_df)} stocks "
            f"from {request_count} requests in {elapsed:.2f}s"
        )
        
        return combined_df
    
    def poll_all_stocks(
        self,
        callback: Callable[[pd.DataFrame], Any],
        exchange: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        轮询所有股票的快照数据（单次轮询，兼容旧接口）
        
        Args:
            callback: 回调函数，接收DataFrame参数
            exchange: 交易所筛选 (SSE/SZSE/BJ)
        
        Returns:
            统计信息字典
        """
        # 使用通配符并行查询
        df = self.get_snapshot_all_markets(exchange=exchange)
        
        # 调用回调
        if not df.empty:
            callback(df)
        
        return self._stats.copy()
    
    def start_polling(
        self,
        callback: Callable[[pd.DataFrame], Any],
        interval: float = 30.0,
        exchange: Optional[str] = None,
        max_polls: Optional[int] = None
    ):
        """
        启动持续轮询（后台线程）
        
        Args:
            callback: 回调函数
            interval: 轮询间隔（秒）
            exchange: 交易所筛选
            max_polls: 最大轮询次数，None表示无限轮询
        """
        if self._is_running:
            logger.warning("[StockSnapshotPoller] Polling already running")
            return
        
        def polling_worker():
            """轮询工作线程"""
            poll_count = 0
            
            while not self._stop_event.is_set():
                try:
                    # 执行轮询
                    df = self.get_snapshot_all_markets(exchange=exchange)
                    
                    if not df.empty:
                        callback(df)
                    
                    poll_count += 1
                    
                    # 检查是否达到最大轮询次数
                    if max_polls and poll_count >= max_polls:
                        logger.info(f"[StockSnapshotPoller] Max polls ({max_polls}) reached, stopping")
                        break
                    
                    # 等待下一次轮询
                    logger.info(f"[StockSnapshotPoller] Waiting {interval}s for next poll...")
                    self._stop_event.wait(interval)
                    
                except Exception as e:
                    logger.error(f"[StockSnapshotPoller] Polling error: {e}")
                    self._stop_event.wait(min(interval, 10))
        
        # 启动轮询线程
        self._is_running = True
        self._stop_event.clear()
        
        with self._lock:
            self._stats['start_time'] = datetime.now()
        
        self._polling_thread = threading.Thread(target=polling_worker, daemon=True)
        self._polling_thread.start()
        
        logger.info(f"[StockSnapshotPoller] Polling started, interval: {interval}s")
    
    def stop_polling(self):
        """停止轮询"""
        if not self._is_running:
            logger.warning("[StockSnapshotPoller] Polling not running")
            return
        
        logger.info("[StockSnapshotPoller] Stopping polling...")
        self._is_running = False
        self._stop_event.set()
        
        if self._polling_thread:
            self._polling_thread.join(timeout=10)
        
        logger.info("[StockSnapshotPoller] Polling stopped")
    
    def is_running(self) -> bool:
        """检查轮询是否在运行"""
        return self._is_running
    
    def get_stats(self) -> Dict[str, Any]:
        """获取轮询统计信息"""
        with self._lock:
            return self._stats.copy()
    
    def reset_stats(self):
        """重置统计信息"""
        with self._lock:
            self._stats = {
                'total_polls': 0,
                'total_stocks': 0,
                'total_requests': 0,
                'start_time': None,
                'last_poll_time': None,
                'avg_poll_time': 0.0
            }
    
    def get_market_summary(self, df: pd.DataFrame) -> Dict[str, int]:
        """
        获取市场汇总统计
        
        Args:
            df: 快照数据DataFrame
        
        Returns:
            各市场股票数量统计
        """
        if df.empty:
            return {}
        
        summary = {}
        
        # 按交易所统计
        for exchange in ['SSE', 'SZSE', 'BJ']:
            if exchange == 'SSE':
                count = len(df[df['ts_code'].str.endswith('.SH')])
            elif exchange == 'SZSE':
                count = len(df[df['ts_code'].str.endswith('.SZ')])
            else:
                count = len(df[df['ts_code'].str.endswith('.BJ')])
            
            summary[exchange] = count
        
        return summary


def create_poller(tushare_pro=None, max_workers: int = 3) -> StockSnapshotPoller:
    """创建股票快照轮询管理器的便捷函数"""
    return StockSnapshotPoller(tushare_pro, max_workers)


if __name__ == "__main__":
    # 测试代码
    print("Stock Snapshot Poller Test (Wildcard Parallel Query)")
    print("=" * 60)
    
    try:
        # 初始化客户端
        client = TushareClient()
        
        # 创建轮询管理器
        poller = create_poller(tushare_pro=client.pro, max_workers=3)
        
        # 定义回调函数
        def snapshot_callback(df):
            print(f"\n[Callback] Received {len(df)} stock snapshots")
            if not df.empty:
                # 打印市场分布
                summary = poller.get_market_summary(df)
                print(f"[Callback] Market distribution: {summary}")
                # 打印前3条示例
                print(f"[Callback] Sample data:")
                print(df.head(3)[['ts_code', 'name', 'close']].to_string(index=False))
        
        # 测试单次轮询（全市场）
        print("\n[Test 1] Single poll (all markets)")
        df = poller.get_snapshot_all_markets()
        snapshot_callback(df)
        
        # 测试单次轮询（仅深交所）
        print("\n[Test 2] Single poll (SZSE only)")
        df = poller.get_snapshot_all_markets(exchange='SZSE')
        snapshot_callback(df)
        
        # 显示统计
        stats = poller.get_stats()
        print(f"\n[Stats] Polls: {stats['total_polls']}, "
              f"Stocks: {stats['total_stocks']}, "
              f"Avg time: {stats['avg_poll_time']:.2f}s")
        
        print("\nTest completed!")
        
    except Exception as e:
        logger.error(f"Test failed: {e}")
        import traceback
        traceback.print_exc()
