#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
精准时间调度模块

功能：
1. 精准等待到目标时间（9:15:00）
2. 支持NTP时间同步（可选）
3. 高精度睡眠等待
"""

import time
from datetime import datetime, timedelta
import logging

logger = logging.getLogger(__name__)


class PreciseScheduler:
    """精准时间调度器"""
    
    def __init__(self, use_ntp: bool = False):
        self.use_ntp = use_ntp
        self.ntp_offset = 0.0
        
        if use_ntp:
            self._sync_ntp()
    
    def _sync_ntp(self):
        """同步NTP时间（可选）"""
        try:
            import ntplib
            client = ntplib.NTPClient()
            response = client.request('pool.ntp.org', version=3)
            self.ntp_offset = response.offset
            logger.info(f"[Scheduler] NTP sync completed, offset: {self.ntp_offset:.3f}s")
        except Exception as e:
            logger.warning(f"[Scheduler] NTP sync failed: {e}, using local time")
            self.ntp_offset = 0.0
    
    def get_precise_time(self) -> datetime:
        """获取精确时间（考虑NTP偏移）"""
        return datetime.now() + timedelta(seconds=self.ntp_offset)
    
    def wait_until(self, target_time: datetime, pre_wake: float = 0.5):
        """
        精准等待到目标时间
        
        Args:
            target_time: 目标时间
            pre_wake: 提前唤醒时间（秒），用于减少调度延迟
        """
        now = self.get_precise_time()
        wait_seconds = (target_time - now).total_seconds()
        
        if wait_seconds <= 0:
            logger.warning(f"[Scheduler] Target time {target_time} already passed")
            return
        
        # 提前一点唤醒，然后用忙等待精确对齐
        sleep_time = wait_seconds - pre_wake
        
        if sleep_time > 0:
            logger.info(f"[Scheduler] Sleeping for {sleep_time:.2f}s until {target_time}")
            time.sleep(sleep_time)
        
        # 忙等待精确对齐
        while self.get_precise_time() < target_time:
            pass
        
        actual_time = self.get_precise_time()
        diff_ms = (actual_time - target_time).total_seconds() * 1000
        logger.info(f"[Scheduler] Target time reached, diff: {diff_ms:.1f}ms")
    
    def wait_for_market_time(self, hour: int = 9, minute: int = 15, second: int = 0):
        """
        等待到指定的市场时间
        
        Args:
            hour: 小时（默认9）
            minute: 分钟（默认15）
            second: 秒（默认0）
        """
        now = self.get_precise_time()
        target = now.replace(hour=hour, minute=minute, second=second, microsecond=0)
        
        # 如果目标时间已过，等待到明天的同一时间
        if target < now:
            target += timedelta(days=1)
            logger.info(f"[Scheduler] Target time passed, waiting until tomorrow {target}")
        
        self.wait_until(target)
    
    def get_next_poll_time(self, interval_seconds: float, align: bool = True) -> datetime:
        """
        获取下一次轮询时间
        
        Args:
            interval_seconds: 轮询间隔（秒）
            align: 是否对齐到整数秒
        
        Returns:
            下一次轮询时间
        """
        now = self.get_precise_time()
        
        if align:
            # 对齐到interval的整数倍
            current_timestamp = now.timestamp()
            next_timestamp = ((int(current_timestamp) // int(interval_seconds)) + 1) * interval_seconds
            return datetime.fromtimestamp(next_timestamp)
        else:
            return now + timedelta(seconds=interval_seconds)


if __name__ == "__main__":
    # 测试
    logging.basicConfig(level=logging.INFO)
    scheduler = PreciseScheduler()
    
    print("Current time:", scheduler.get_precise_time())
    print("Waiting for next 10-second boundary...")
    
    next_time = scheduler.get_next_poll_time(10)
    scheduler.wait_until(next_time)
    
    print("Reached:", scheduler.get_precise_time())
