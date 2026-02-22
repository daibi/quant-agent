#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
竞价监控核心模块

功能：
1. 9:15精准启动轮询
2. 可调节轮询间隔（默认5秒）
3. 自动持久化快照数据
4. 9:15/9:20/9:25关键时间点分析
"""

import sys
from pathlib import Path
from datetime import datetime, timedelta
import time
import logging

# 添加项目路径
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))
sys.path.insert(0, str(project_root / '.agents' / 'skills' / 'a-share-snapshot-poller' / 'scripts'))
sys.path.insert(0, str(project_root / '.agents' / 'skills' / 'ths-sector-manager' / 'scripts'))
sys.path.insert(0, str(project_root / '.agents' / 'skills' / '_shared'))

import pandas as pd
import numpy as np

from auction_db import AuctionDatabase
from precise_scheduler import PreciseScheduler
from stock_snapshot_poller import StockSnapshotPoller
from tushare_client import TushareClient
from ths_sector_manager import ThsSectorManager

logger = logging.getLogger(__name__)


class AuctionMonitor:
    """
    竞价监控器
    
    监控时间：9:15 - 9:25
    轮询间隔：可配置（默认5秒）
    """
    
    # 关键时间点
    KEY_TIMES = {
        'start': (9, 15, 0),      # 9:15:00 开始
        '分水岭': (9, 20, 0),     # 9:20:00 分水岭
        'end': (9, 25, 0),        # 9:25:00 结束
    }
    
    def __init__(self, poll_interval: float = 5.0, use_precise_start: bool = True):
        """
        初始化监控器
        
        Args:
            poll_interval: 轮询间隔（秒），默认5秒
            use_precise_start: 是否使用精准启动（等待到9:15:00）
        """
        self.poll_interval = poll_interval
        self.use_precise_start = use_precise_start
        
        # 初始化组件
        self.db = AuctionDatabase()
        self.scheduler = PreciseScheduler()
        self.sector_manager = ThsSectorManager()
        
        # 初始化Tushare
        client = TushareClient()
        self.poller = StockSnapshotPoller(tushare_pro=client.pro, max_workers=3)
        
        # 状态
        self.is_running = False
        self.poll_count = 0
        self.session_id = None
        self.today = datetime.now().strftime('%Y-%m-%d')
        
        logger.info(f"[AuctionMonitor] Initialized, poll_interval={poll_interval}s")
    
    def _is_trading_day(self) -> bool:
        """检查今天是否为交易日"""
        # 简单检查：周一到周五
        weekday = datetime.now().weekday()
        return weekday < 5  # 0-4 是周一到周五
    
    def _wait_for_start(self):
        """等待到9:15:00开始"""
        if not self.use_precise_start:
            logger.info("[AuctionMonitor] Skipping precise start")
            return
        
        target_hour, target_minute, target_second = self.KEY_TIMES['start']
        logger.info(f"[AuctionMonitor] Waiting for {target_hour:02d}:{target_minute:02d}:{target_second:02d}")
        
        self.scheduler.wait_for_market_time(target_hour, target_minute, target_second)
        
        logger.info("[AuctionMonitor] Start time reached, beginning polling")
    
    def _poll_once(self) -> pd.DataFrame:
        """执行一次轮询"""
        start_time = time.time()
        df = self.poller.get_snapshot_all_markets()
        elapsed = time.time() - start_time
        
        query_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        logger.info(f"[AuctionMonitor] Poll #{self.poll_count} at {query_time}, "
                   f"got {len(df)} stocks in {elapsed:.2f}s")
        
        return df, query_time
    
    def _save_snapshot(self, df: pd.DataFrame, query_time: str):
        """保存快照到数据库"""
        self.db.save_snapshot(df, query_time)
    
    def _should_stop(self) -> bool:
        """检查是否应该停止（9:25后）"""
        now = datetime.now()
        end_hour, end_minute, end_second = self.KEY_TIMES['end']
        
        if now.hour > end_hour:
            return True
        if now.hour == end_hour and now.minute >= end_minute:
            return True
        return False
    
    def _analyze_915(self, query_time: str):
        """9:15隔夜单分析"""
        logger.info("=" * 60)
        logger.info("【9:15 隔夜单分析】")
        logger.info("=" * 60)
        
        # 获取快照数据
        df = self.db.get_snapshots_by_time(query_time)
        if df.empty:
            logger.warning("No data found for 9:15")
            return
        
        # 计算一字板（9:15时刻）
        df['涨停价'] = df.apply(lambda x: x['pre_close'] * 1.1 if x['ts_code'].endswith('.SH') or 
                               x['ts_code'].startswith('0') or x['ts_code'].startswith('6')
                               else x['pre_close'] * 1.2, axis=1)
        df['是否一字'] = (df['close'] >= df['涨停价']) & (df['bid_volume1'] > 0)
        df['封单额'] = df['bid_volume1'] * df['bid_price1'] / 100000000  # 转为亿元
        
        # 统计亿级封单
        yi_zi = df[df['是否一字'] & (df['封单额'] >= 1)].copy()
        yi_zi = yi_zi.sort_values('封单额', ascending=False)
        
        logger.info(f"一字板总数: {df['是否一字'].sum()} 只")
        logger.info(f"亿级封单: {len(yi_zi)} 只")
        
        if not yi_zi.empty:
            logger.info("\n【亿级封单排行】")
            for _, row in yi_zi.head(10).iterrows():
                logger.info(f"  {row['ts_code']:12} {row['name']:8} 封单额: {row['封单额']:.2f}亿")
        
        # 保存一字板统计
        yi_zi_data = yi_zi[['ts_code', 'name', 'bid_volume1', 'bid_price1', '封单额']].to_dict('records')
        self.db.save_yi_zi_stats(query_time, yi_zi_data)
        
        return yi_zi
    
    def _analyze_920(self, query_time: str):
        """9:20分水岭分析（对比9:15和9:20）"""
        logger.info("=" * 60)
        logger.info("【9:20 分水岭分析】")
        logger.info("=" * 60)
        
        # 获取9:15和9:20的数据
        times = self.db.get_poll_times(self.today)
        
        time_915 = None
        time_920 = None
        
        for t in times:
            if '09:15' in t or '09:16' in t:
                time_915 = t
            if '09:20' in t or '09:21' in t:
                time_920 = t
        
        if not time_915 or not time_920:
            logger.warning("Missing data for 9:15 or 9:20 comparison")
            return
        
        df_915 = self.db.get_snapshots_by_time(time_915)
        df_920 = self.db.get_snapshots_by_time(time_920)
        
        if df_915.empty or df_920.empty:
            return
        
        # 对比封单变化
        merged = df_915[['ts_code', 'name', 'bid_volume1']].merge(
            df_920[['ts_code', 'bid_volume1']], on='ts_code', suffixes=('_915', '_920')
        )
        merged['封单变化'] = merged['bid_volume1_920'] - merged['bid_volume1_915']
        merged['封单变化率'] = merged['封单变化'] / merged['bid_volume1_915'] * 100
        
        # 识别撤单严重的（假一字）
        fake_yi_zi = merged[merged['封单变化率'] < -50].sort_values('封单变化率')
        
        logger.info(f"封单大幅减少(>50%)的个股: {len(fake_yi_zi)} 只")
        if not fake_yi_zi.empty:
            logger.info("\n【撤单严重（假一字）】")
            for _, row in fake_yi_zi.head(5).iterrows():
                logger.info(f"  {row['ts_code']:12} {row['name']:8} 变化: {row['封单变化率']:.1f}%")
        
        # 识别真一字（封单稳定）
        real_yi_zi = merged[merged['封单变化率'] > -10].sort_values('bid_volume1_920', ascending=False)
        
        logger.info(f"\n封单稳定(变化<10%)的个股: {len(real_yi_zi)} 只")
        if not real_yi_zi.empty:
            logger.info("\n【真一字（封单稳定）】")
            for _, row in real_yi_zi.head(5).iterrows():
                logger.info(f"  {row['ts_code']:12} {row['name']:8} 9:20封单: {row['bid_volume1_920']:,.0f}")
    
    def _analyze_925(self, query_time: str):
        """9:25最终分析（板块涨幅排名）"""
        logger.info("=" * 60)
        logger.info("【9:25 板块涨幅排名（九四选股法）】")
        logger.info("=" * 60)
        
        df = self.db.get_snapshots_by_time(query_time)
        if df.empty:
            logger.warning("No data found for 9:25")
            return
        
        # 获取所有板块
        sectors = self.sector_manager.get_sectors()
        
        results = []
        for _, sector in sectors.iterrows():
            sector_code = sector['ts_code']
            sector_name = sector['name']
            
            # 获取成分股
            members = self.sector_manager.get_member_codes(sector_code)
            if not members:
                continue
            
            # 合并计算涨幅
            sector_stocks = df[df['ts_code'].isin(members)].copy()
            if len(sector_stocks) < 3:  # 成分股太少跳过
                continue
            
            sector_stocks['涨幅'] = (sector_stocks['close'] - sector_stocks['pre_close']) / sector_stocks['pre_close'] * 100
            
            # 统计
            avg_change = sector_stocks['涨幅'].mean()
            median_change = sector_stocks['涨幅'].median()
            up_ratio = (sector_stocks['涨幅'] > 0).sum() / len(sector_stocks) * 100
            
            # 一字板统计
            sector_stocks['涨停价'] = sector_stocks.apply(
                lambda x: x['pre_close'] * 1.1 if x['ts_code'].endswith('.SH') or 
                x['ts_code'].startswith('0') or x['ts_code'].startswith('6')
                else x['pre_close'] * 1.2, axis=1
            )
            sector_stocks['是否一字'] = (sector_stocks['close'] >= sector_stocks['涨停价']) & (sector_stocks['bid_volume1'] > 0)
            yi_zi_count = sector_stocks['是否一字'].sum()
            
            results.append({
                'sector_code': sector_code,
                'sector_name': sector_name,
                'type': sector['type'],
                'avg_change': avg_change,
                'median_change': median_change,
                'up_ratio': up_ratio,
                'yi_zi_count': yi_zi_count,
                'member_count': len(sector_stocks)
            })
        
        # 排序
        df_results = pd.DataFrame(results).sort_values('avg_change', ascending=False)
        
        logger.info(f"分析板块数: {len(df_results)}\n")
        
        # 输出Top 15
        logger.info("【板块涨幅排名 Top 15】")
        logger.info(f"{'排名':<4} {'代码':<12} {'类型':<4} {'名称':<20} {'平均涨幅':>8} {'上涨比':>6} {'一字板':>5}")
        logger.info("-" * 80)
        
        type_names = {'N': '概念', 'I': '行业', 'R': '地区'}
        
        for i, (_, row) in enumerate(df_results.head(15).iterrows(), 1):
            type_name = type_names.get(row['type'], row['type'])
            logger.info(f"{i:<4} {row['sector_code']:<12} {type_name:<4} {row['sector_name'][:18]:<20} "
                       f"{row['avg_change']:>7.2f}% {row['up_ratio']:>5.1f}% {int(row['yi_zi_count']):>5d}")
        
        # 保存结果
        for _, row in df_results.iterrows():
            self.db.save_sector_analysis(
                row['sector_code'], row['sector_name'], query_time,
                {
                    'avg_change': row['avg_change'],
                    'median_change': row['median_change'],
                    'up_ratio': row['up_ratio'],
                    'yi_zi_count': row['yi_zi_count'],
                    'member_count': row['member_count'],
                    'yi_zi_amount': 0  # 暂不计算
                }
            )
        
        return df_results
    
    def run(self):
        """运行监控"""
        if not self._is_trading_day():
            logger.info("[AuctionMonitor] Today is not a trading day, exiting")
            return
        
        logger.info("=" * 60)
        logger.info("竞价监控启动")
        logger.info(f"轮询间隔: {self.poll_interval}秒")
        logger.info(f"监控时段: 9:15 - 9:25")
        logger.info("=" * 60)
        
        # 创建会话
        self.session_id = self.db.create_session(self.today)
        
        # 等待到9:15
        if self.use_precise_start:
            self._wait_for_start()
        
        self.is_running = True
        self.poll_count = 0
        
        try:
            while self.is_running:
                now = datetime.now()
                current_time_str = now.strftime('%Y-%m-%d %H:%M:%S')
                
                # 执行轮询
                df, query_time = self._poll_once()
                self.poll_count += 1
                
                # 保存数据
                self._save_snapshot(df, query_time)
                
                # 关键时间点分析
                if now.minute == 15 and now.hour == 9:
                    self._analyze_915(query_time)
                elif now.minute == 20 and now.hour == 9:
                    self._analyze_920(query_time)
                elif now.minute == 25 and now.hour == 9:
                    self._analyze_925(query_time)
                    # 9:25后停止
                    logger.info("[AuctionMonitor] Reached 9:25, stopping")
                    break
                
                # 检查是否应该停止
                if self._should_stop():
                    logger.info("[AuctionMonitor] Stop condition met")
                    break
                
                # 等待下一次轮询
                next_poll_time = self.scheduler.get_next_poll_time(self.poll_interval)
                sleep_seconds = (next_poll_time - datetime.now()).total_seconds()
                
                if sleep_seconds > 0:
                    time.sleep(sleep_seconds)
                
        except KeyboardInterrupt:
            logger.info("[AuctionMonitor] Interrupted by user")
        finally:
            self.is_running = False
            self.db.close_session(self.session_id, self.poll_count)
            logger.info(f"[AuctionMonitor] Session closed, total polls: {self.poll_count}")


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    monitor = AuctionMonitor(poll_interval=5.0)
    monitor.run()
