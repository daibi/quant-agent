#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Agent驱动的竞价监控调度器

设计思路：
1. Agent无需在9:14手动启动，而是由调度器管理
2. 调度器在交易日自动等待到9:15启动
3. 监控结果自动输出为结构化数据供Agent读取
4. Agent可随时查询历史数据和分析结果

使用模式：
- 被动模式：Agent调用 check_auction_status() 获取当前状态
- 主动模式：调度器自动执行，Agent读取结果文件
"""

import sys
from pathlib import Path
from datetime import datetime, timedelta
import time
import json
import threading
import logging

# 添加项目路径
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))
sys.path.insert(0, str(project_root / '.agents' / 'skills' / 'a-share-snapshot-poller' / 'scripts'))
sys.path.insert(0, str(project_root / '.agents' / 'skills' / 'ths-sector-manager' / 'scripts'))
sys.path.insert(0, str(project_root / '.agents' / 'skills' / '_shared'))

from auction_monitor import AuctionMonitor
from auction_db import AuctionDatabase

logger = logging.getLogger(__name__)

# 结果输出目录
RESULT_DIR = Path(__file__).parent.parent / 'data' / 'results'
RESULT_DIR.mkdir(parents=True, exist_ok=True)


class AgentAuctionScheduler:
    """
    Agent驱动的竞价监控调度器
    
    职责：
    1. 管理监控生命周期（启动/停止）
    2. 输出结构化结果供Agent读取
    3. 提供查询接口供Agent调用
    """
    
    def __init__(self, poll_interval: float = 5.0):
        self.poll_interval = poll_interval
        self.monitor = None
        self.db = AuctionDatabase()
        self.today = datetime.now().strftime('%Y-%m-%d')
        self._stop_event = threading.Event()
        self._thread = None
        
    def is_trading_day(self) -> bool:
        """检查今天是否为交易日"""
        weekday = datetime.now().weekday()
        return weekday < 5  # 周一到周五
    
    def get_next_run_time(self) -> datetime:
        """获取下次运行时间（明天9:15）"""
        now = datetime.now()
        next_run = now.replace(hour=9, minute=15, second=0, microsecond=0)
        if next_run <= now:
            next_run += timedelta(days=1)
        return next_run
    
    def wait_until_next_run(self):
        """等待到下次运行时间"""
        next_run = self.get_next_run_time()
        wait_seconds = (next_run - datetime.now()).total_seconds()
        
        if wait_seconds > 0:
            logger.info(f"[AgentScheduler] 等待 {wait_seconds/60:.1f} 分钟直到 {next_run}")
            time.sleep(wait_seconds)
    
    def _run_monitor_async(self):
        """在后台线程运行监控"""
        try:
            self.monitor = AuctionMonitor(
                poll_interval=self.poll_interval,
                use_precise_start=True
            )
            self.monitor.run()
            
            # 监控结束后，输出结果文件
            self._export_results()
            
        except Exception as e:
            logger.error(f"[AgentScheduler] 监控异常: {e}")
    
    def _export_results(self):
        """导出结果供Agent读取"""
        today = datetime.now().strftime('%Y-%m-%d')
        
        # 1. 导出9:15隔夜单分析
        self._export_915_analysis(today)
        
        # 2. 导出9:25板块排名
        self._export_925_ranking(today)
        
        logger.info(f"[AgentScheduler] 结果已导出到 {RESULT_DIR}")
    
    def _export_915_analysis(self, date: str):
        """导出9:15分析结果"""
        # 获取9:15左右的数据点
        times = self.db.get_poll_times(date)
        time_915 = None
        for t in times:
            if '09:15' in t:
                time_915 = t
                break
        
        if not time_915:
            return
        
        df = self.db.get_snapshots_by_time(time_915)
        if df.empty:
            return
        
        # 计算一字板
        df['涨停价'] = df.apply(lambda x: x['pre_close'] * 1.1 
                              if x['ts_code'].endswith(('.SH', '.SZ')) 
                              and (x['ts_code'].startswith('0') or x['ts_code'].startswith('6'))
                              else x['pre_close'] * 1.2, axis=1)
        df['是否一字'] = (df['close'] >= df['涨停价']) & (df['bid_volume1'] > 0)
        df['封单额'] = df['bid_volume1'] * df['bid_price1'] / 100000000
        
        yi_zi = df[df['是否一字'] & (df['封单额'] >= 1)].sort_values('封单额', ascending=False)
        
        result = {
            'date': date,
            'time': '09:15:00',
            'total_stocks': len(df),
            'yi_zi_count': int(df['是否一字'].sum()),
            'yi_zi_billion_count': len(yi_zi),
            'top_yi_zi': yi_zi.head(10)[['ts_code', 'name', '封单额']].to_dict('records'),
            'generated_at': datetime.now().isoformat()
        }
        
        output_file = RESULT_DIR / f'{date}_915_analysis.json'
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
    
    def _export_925_ranking(self, date: str):
        """导出9:25板块排名"""
        # 简化版，实际应从数据库查询sector_analysis表
        times = self.db.get_poll_times(date)
        time_925 = None
        for t in times:
            if '09:25' in t:
                time_925 = t
                break
        
        if not time_925:
            return
        
        # 这里简化处理，实际应该查询sector_analysis表
        result = {
            'date': date,
            'time': '09:25:00',
            'status': 'completed',
            'query_db': f"SELECT * FROM sector_analysis WHERE analysis_time LIKE '{date} 09:25%'",
            'generated_at': datetime.now().isoformat()
        }
        
        output_file = RESULT_DIR / f'{date}_925_ranking.json'
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
    
    def start_sync(self):
        """
        同步启动监控（阻塞直到9:25结束）
        适用于Agent需要等待监控完成的场景
        """
        if not self.is_trading_day():
            logger.info("[AgentScheduler] 今天不是交易日")
            return
        
        logger.info("[AgentScheduler] 启动同步监控")
        self._run_monitor_async()
    
    def start_daemon(self):
        """启动后台守护线程（自动每日执行）"""
        def daemon_loop():
            while not self._stop_event.is_set():
                if self.is_trading_day():
                    logger.info("[AgentScheduler] 今天是交易日，准备启动监控")
                    self._run_monitor_async()
                else:
                    logger.info("[AgentScheduler] 今天不是交易日")
                
                # 等待到明天
                self.wait_until_next_run()
        
        self._thread = threading.Thread(target=daemon_loop, daemon=True)
        self._thread.start()
        logger.info("[AgentScheduler] 守护线程已启动")
    
    def stop_daemon(self):
        """停止守护线程"""
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=5)
    
    # ==================== Agent查询接口 ====================
    
    def check_auction_status(self) -> dict:
        """
        Agent调用：检查当前竞价状态
        
        Returns:
            {
                'status': 'running' | 'completed' | 'not_started',
                'current_time': '09:17:23',
                'next_key_time': '09:20:00',
                'poll_count': 5,
                'latest_data_time': '09:17:15'
            }
        """
        now = datetime.now()
        times = self.db.get_poll_times(self.today)
        
        # 判断状态
        if not times:
            status = 'not_started'
        elif now.hour == 9 and now.minute < 25:
            status = 'running'
        else:
            status = 'completed'
        
        # 下一个关键时间点
        if now.minute < 15:
            next_key = '09:15:00'
        elif now.minute < 20:
            next_key = '09:20:00'
        elif now.minute < 25:
            next_key = '09:25:00'
        else:
            next_key = None
        
        return {
            'status': status,
            'current_time': now.strftime('%H:%M:%S'),
            'next_key_time': next_key,
            'poll_count': len(times),
            'latest_data_time': times[-1] if times else None,
            'today': self.today
        }
    
    def get_915_analysis(self) -> dict:
        """
        Agent调用：获取9:15隔夜单分析结果
        
        Returns:
            {
                'yi_zi_count': 12,
                'yi_zi_billion_count': 5,
                'top_sectors': [...],
                'has_data': True
            }
        """
        # 优先读取缓存文件
        cache_file = RESULT_DIR / f'{self.today}_915_analysis.json'
        if cache_file.exists():
            with open(cache_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        
        # 否则从数据库查询
        times = self.db.get_poll_times(self.today)
        time_915 = next((t for t in times if '09:15' in t), None)
        
        if not time_915:
            return {'has_data': False, 'message': '9:15数据尚未采集'}
        
        df = self.db.get_snapshots_by_time(time_915)
        if df.empty:
            return {'has_data': False, 'message': '数据为空'}
        
        # 计算一字板...
        return {'has_data': True, 'time': time_915, 'row_count': len(df)}
    
    def get_925_ranking(self, top_n: int = 15) -> list:
        """
        Agent调用：获取9:25板块涨幅排名
        
        Args:
            top_n: 返回前N个板块
            
        Returns:
            [
                {'sector_code': '885943.TI', 'sector_name': 'EDR概念', 'avg_change': 3.85},
                ...
            ]
        """
        # 从数据库查询
        with self.db._connect() as conn:
            query = '''
                SELECT * FROM sector_analysis 
                WHERE analysis_time LIKE ? 
                ORDER BY avg_change DESC
                LIMIT ?
            '''
            df = pd.read_sql_query(query, conn, params=(f'{self.today}%', top_n))
        
        if df.empty:
            return []
        
        return df.to_dict('records')
    
    def get_sector_members_change(self, sector_code: str) -> dict:
        """
        Agent调用：获取指定板块成分股的竞价变化
        
        Args:
            sector_code: 板块代码，如 '885943.TI'
        """
        # 获取该板块所有成分股
        from ths_sector_manager import ThsSectorManager
        manager = ThsSectorManager()
        members = manager.get_member_codes(sector_code)
        
        # 获取9:15和9:25的数据对比
        times = self.db.get_poll_times(self.today)
        time_915 = next((t for t in times if '09:15' in t), None)
        time_925 = next((t for t in times if '09:25' in t), None)
        
        if not time_915 or not time_925:
            return {'has_data': False}
        
        df_915 = self.db.get_snapshots_by_time(time_915)
        df_925 = self.db.get_snapshots_by_time(time_925)
        
        # 筛选成分股并计算变化...
        return {
            'sector_code': sector_code,
            'member_count': len(members),
            'has_data': True
        }


# ==================== 快捷函数供Agent直接调用 ====================

_scheduler_instance = None

def init_scheduler(poll_interval: float = 5.0) -> AgentAuctionScheduler:
    """初始化调度器（Agent入口）"""
    global _scheduler_instance
    if _scheduler_instance is None:
        _scheduler_instance = AgentAuctionScheduler(poll_interval)
    return _scheduler_instance

def get_auction_status() -> dict:
    """Agent调用：获取当前竞价状态"""
    scheduler = init_scheduler()
    return scheduler.check_auction_status()

def get_915_report() -> dict:
    """Agent调用：获取9:15报告"""
    scheduler = init_scheduler()
    return scheduler.get_915_analysis()

def get_925_report(top_n: int = 15) -> list:
    """Agent调用：获取9:25板块排名"""
    scheduler = init_scheduler()
    return scheduler.get_925_ranking(top_n)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    
    # 测试Agent接口
    scheduler = AgentAuctionScheduler()
    
    print("=" * 60)
    print("Agent接口测试")
    print("=" * 60)
    
    status = scheduler.check_auction_status()
    print(f"\n当前状态: {status}")
    
    analysis = scheduler.get_915_analysis()
    print(f"\n9:15分析: {analysis}")
