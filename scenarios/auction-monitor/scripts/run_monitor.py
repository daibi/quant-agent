#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
竞价监控启动脚本

用法：
    python run_monitor.py                    # 默认配置（5秒间隔，精准启动）
    python run_monitor.py --interval 3       # 3秒轮询间隔
    python run_monitor.py --no-precise       # 立即启动（不等待9:15）
    python run_monitor.py --query 9:15       # 查询9:15的分析结果
    python run_monitor.py --query 9:25       # 查询9:25的板块排名
    python run_monitor.py --history          # 查看历史监控记录
"""

import sys
from pathlib import Path
import argparse

# 添加项目路径
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))
sys.path.insert(0, str(project_root / '.agents' / 'skills' / 'a-share-snapshot-poller' / 'scripts'))
sys.path.insert(0, str(project_root / '.agents' / 'skills' / 'ths-sector-manager' / 'scripts'))
sys.path.insert(0, str(project_root / '.agents' / 'skills' / '_shared'))

import logging
from datetime import datetime

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)


def main():
    parser = argparse.ArgumentParser(description='A股竞价阶段监控（9:15-9:25）')
    parser.add_argument('--interval', type=float, default=5.0,
                       help='轮询间隔（秒），默认5秒')
    parser.add_argument('--no-precise', action='store_true',
                       help='立即启动，不等待9:15精准时间')
    parser.add_argument('--query', type=str, metavar='TIME',
                       help='查询历史数据（如: 9:15, 9:20, 9:25）')
    parser.add_argument('--history', action='store_true',
                       help='查看监控历史记录')
    parser.add_argument('--stats', action='store_true',
                       help='查看数据库统计')
    
    args = parser.parse_args()
    
    if args.history:
        from auction_db import AuctionDatabase
        db = AuctionDatabase()
        stats = db.get_stats()
        
        print("=" * 60)
        print("数据库统计")
        print("=" * 60)
        print(f"快照记录数: {stats['snapshot_count']:,}")
        print(f"涉及股票数: {stats['stock_count']:,}")
        print(f"时间点数量: {stats['time_points']:,}")
        print(f"最新数据: {stats['latest_time']}")
        
        # 显示时间点
        times = db.get_poll_times()
        if times:
            print(f"\n今天已采集 {len(times)} 个时间点:")
            for t in times[:10]:
                print(f"  {t}")
            if len(times) > 10:
                print(f"  ... 还有 {len(times) - 10} 个")
    
    elif args.stats:
        from auction_db import AuctionDatabase
        db = AuctionDatabase()
        stats = db.get_stats()
        
        print("=" * 60)
        print("数据库统计")
        print("=" * 60)
        for key, value in stats.items():
            print(f"{key}: {value}")
    
    elif args.query:
        from auction_db import AuctionDatabase
        db = AuctionDatabase()
        
        today = datetime.now().strftime('%Y-%m-%d')
        query_time = f"{today} {args.query}:00"
        
        print(f"查询时间: {query_time}")
        
        df = db.get_snapshots_by_time(query_time)
        if df.empty:
            print("该时间点无数据")
            return
        
        print(f"\n数据条数: {len(df)}")
        print(f"\n前10条数据:")
        print(df.head(10)[['ts_code', 'name', 'pre_close', 'close', 'bid_volume1']].to_string())
    
    else:
        # 启动监控
        from auction_monitor import AuctionMonitor
        
        print("=" * 60)
        print("A股竞价阶段监控")
        print("=" * 60)
        print(f"轮询间隔: {args.interval}秒")
        print(f"精准启动: {'否' if args.no_precise else '是'}")
        print("=" * 60)
        
        monitor = AuctionMonitor(
            poll_interval=args.interval,
            use_precise_start=not args.no_precise
        )
        monitor.run()


if __name__ == "__main__":
    main()
