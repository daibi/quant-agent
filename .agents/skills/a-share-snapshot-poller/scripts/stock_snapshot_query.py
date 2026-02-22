#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
股票快照查询命令行工具 (通配符并行查询版)

使用示例:
  # 单次轮询全市场
  python stock_snapshot_query.py poll-once

  # 单次轮询深交所
  python stock_snapshot_query.py poll-once --exchange SZSE

  # 持续轮询，每30秒一次
  python stock_snapshot_query.py poll-continuous --interval 30

  # 查看数据库中的股票列表
  python stock_snapshot_query.py list-stocks
"""

import sys
import time
from pathlib import Path
from typing import List, Optional

# 添加当前目录到路径
sys.path.insert(0, str(Path(__file__).parent))

import argparse
import pandas as pd

from tushare_client import TushareClient
from stock_snapshot_poller import StockSnapshotPoller
from stock_list_manager import StockListManager


def cmd_poll_once(args):
    """执行单次轮询"""
    print("[StockSnapshotQuery] 执行单次轮询...")
    
    try:
        # 初始化
        client = TushareClient()
        poller = StockSnapshotPoller(tushare_pro=client.pro, max_workers=3)
        
        # 准备存储结果的列表
        all_results = []
        
        def callback(df):
            print(f"[Callback] 收到 {len(df)} 只股票快照")
            all_results.append(df)
        
        # 执行轮询
        start_time = time.time()
        df = poller.get_snapshot_all_markets(exchange=args.exchange)
        elapsed = time.time() - start_time
        
        if not df.empty:
            callback(df)
            
            # 打印市场分布
            summary = poller.get_market_summary(df)
            print(f"\n市场分布:")
            for market, count in summary.items():
                print(f"  {market}: {count} 只")
            
            # 显示前5条数据
            print("\n前5条数据示例:")
            display_cols = ['ts_code', 'name', 'pre_close', 'close', 'query_time']
            available_cols = [c for c in display_cols if c in df.columns]
            print(df[available_cols].head().to_string(index=False))
            
            # 保存到CSV
            if args.output:
                output_path = Path(args.output)
                output_path.parent.mkdir(parents=True, exist_ok=True)
                df.to_csv(output_path, index=False, encoding='utf-8-sig')
                print(f"\n[StockSnapshotQuery] 数据已保存到: {output_path}")
        else:
            print("\n[StockSnapshotQuery] 未获取到数据")
        
        # 显示统计
        stats = poller.get_stats()
        print(f"\n查询统计:")
        print(f"  耗时: {elapsed:.2f}s")
        print(f"  股票数: {stats['total_stocks']}")
        print(f"  请求数: {stats['total_requests']}")
        
    except Exception as e:
        print(f"[StockSnapshotQuery] 错误: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


def cmd_poll_continuous(args):
    """执行持续轮询"""
    print(f"[StockSnapshotQuery] 启动持续轮询，间隔: {args.interval}秒")
    
    try:
        # 初始化
        client = TushareClient()
        poller = StockSnapshotPoller(tushare_pro=client.pro, max_workers=3)
        
        # 轮询计数
        poll_count = 0
        
        def callback(df):
            nonlocal poll_count
            poll_count += 1
            timestamp = pd.Timestamp.now().strftime('%Y-%m-%d %H:%M:%S')
            
            # 计算涨跌幅统计
            if not df.empty and 'close' in df.columns and 'pre_close' in df.columns:
                df['change_pct'] = (df['close'] - df['pre_close']) / df['pre_close'] * 100
                avg_change = df['change_pct'].mean()
                up_count = len(df[df['change_pct'] > 0])
                down_count = len(df[df['change_pct'] < 0])
                
                print(f"[{timestamp}] 第{poll_count}次轮询: {len(df)} 只")
                print(f"  平均涨跌幅: {avg_change:+.2f}%")
                print(f"  上涨: {up_count} 只, 下跌: {down_count} 只")
            else:
                print(f"[{timestamp}] 第{poll_count}次轮询: {len(df)} 只")
        
        # 启动轮询
        poller.start_polling(
            callback=callback,
            interval=args.interval,
            exchange=args.exchange,
            max_polls=args.max_polls
        )
        
        # 等待轮询完成
        try:
            while poller.is_running():
                time.sleep(1)
                
                # 显示统计信息
                if poll_count % 10 == 0 and poll_count > 0:
                    stats = poller.get_stats()
                    print(f"\n[统计] 总轮询: {stats['total_polls']}, "
                          f"总股票: {stats['total_stocks']}, "
                          f"平均耗时: {stats['avg_poll_time']:.2f}s")
        
        except KeyboardInterrupt:
            print("\n[StockSnapshotQuery] 收到中断信号，正在停止...")
        
        finally:
            poller.stop_polling()
            
            # 显示最终统计
            stats = poller.get_stats()
            print(f"\n[StockSnapshotQuery] 轮询结束")
            print(f"总轮询次数: {stats['total_polls']}")
            print(f"总处理股票数: {stats['total_stocks']}")
            print(f"总请求数: {stats['total_requests']}")
            print(f"平均轮询耗时: {stats['avg_poll_time']:.2f}s")
        
    except Exception as e:
        print(f"[StockSnapshotQuery] 错误: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


def cmd_list_stocks(args):
    """列出数据库中的股票"""
    print("[StockSnapshotQuery] 查询股票列表...")
    
    try:
        manager = StockListManager()
        
        # 数据库信息
        print("\n数据库信息:")
        info = manager.get_database_info()
        print(f"  路径: {info['db_path']}")
        print(f"  总股票数: {info['total_stocks']}")
        print(f"  最后更新: {info['last_update']}")
        
        # 按交易所统计
        print("\n按交易所分布:")
        for exchange in ['SSE', 'SZSE', 'BJ']:
            count = manager.get_stock_count(exchange=exchange)
            print(f"  {exchange}: {count} 只")
        
        # 按市场类型统计
        print("\n按市场类型分布:")
        for market in ['主板', '创业板', '科创板', '北交所']:
            count = manager.get_stock_count(market=market)
            print(f"  {market}: {count} 只")
        
        # 显示股票列表（如指定）
        if args.show:
            print(f"\n股票列表示例 (前{args.limit}只):")
            codes = manager.get_stock_codes(
                exchange=args.exchange,
                market=args.market,
                min_records=args.min_records
            )
            for code in codes[:args.limit]:
                print(f"  {code}")
        
    except Exception as e:
        print(f"[StockSnapshotQuery] 错误: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


def cmd_compare_methods(args):
    """对比通配符查询和分批查询的性能"""
    print("[StockSnapshotQuery] 性能对比测试...")
    
    try:
        import os
        from concurrent.futures import ThreadPoolExecutor, as_completed
        
        client = TushareClient()
        
        # 测试1: 通配符查询
        print("\n[测试1] 通配符并行查询")
        poller = StockSnapshotPoller(tushare_pro=client.pro, max_workers=3)
        
        start = time.time()
        df_wildcard = poller.get_snapshot_all_markets()
        elapsed_wildcard = time.time() - start
        
        print(f"  耗时: {elapsed_wildcard:.2f}s")
        print(f"  股票数: {len(df_wildcard)}")
        print(f"  请求数: {poller.get_stats()['total_requests']}")
        
        # 测试2: 分批查询（从数据库获取股票列表）
        print("\n[测试2] 股票列表分批查询")
        manager = StockListManager()
        codes = manager.get_stock_codes()[:1000]  # 只测前1000只
        
        batch_size = 300
        batches = [codes[i:i+batch_size] for i in range(0, len(codes), batch_size)]
        
        start = time.time()
        all_data = []
        
        def fetch_batch(batch):
            try:
                codes_str = ','.join(batch)
                return client.pro.rt_k(ts_code=codes_str)
            except Exception as e:
                return None
        
        with ThreadPoolExecutor(max_workers=5) as executor:
            futures = [executor.submit(fetch_batch, batch) for batch in batches]
            for future in as_completed(futures):
                df = future.result()
                if df is not None and not df.empty:
                    all_data.append(df)
        
        elapsed_batch = time.time() - start
        
        if all_data:
            df_batch = pd.concat(all_data, ignore_index=True)
            df_batch = df_batch.drop_duplicates(subset=['ts_code'])
        else:
            df_batch = pd.DataFrame()
        
        print(f"  耗时: {elapsed_batch:.2f}s")
        print(f"  股票数: {len(df_batch)}")
        print(f"  批次数: {len(batches)}")
        
        # 对比结果
        print("\n[对比结果]")
        print(f"  通配符查询: {elapsed_wildcard:.2f}s ({poller.get_stats()['total_requests']}请求)")
        print(f"  分批查询:   {elapsed_batch:.2f}s ({len(batches)}请求)")
        
        if elapsed_wildcard > 0:
            speedup = elapsed_batch / elapsed_wildcard
            print(f"  加速比:     {speedup:.2f}x")
        
    except Exception as e:
        print(f"[StockSnapshotQuery] 错误: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


def main():
    """主函数"""
    parser = argparse.ArgumentParser(
        description='A股股票快照查询工具 (通配符并行查询版)',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  # 单次轮询全市场（推荐）
  python stock_snapshot_query.py poll-once
  
  # 单次轮询深交所
  python stock_snapshot_query.py poll-once --exchange SZSE --output szse.csv
  
  # 持续轮询，每30秒一次
  python stock_snapshot_query.py poll-continuous --interval 30 --max-polls 100
  
  # 查看股票列表
  python stock_snapshot_query.py list-stocks --show --limit 20
  
  # 性能对比测试
  python stock_snapshot_query.py compare-methods
        """
    )
    
    subparsers = parser.add_subparsers(dest='command', help='可用命令')
    
    # 单次轮询命令
    parser_poll_once = subparsers.add_parser('poll-once', help='执行单次轮询')
    parser_poll_once.add_argument('--exchange', type=str, choices=['SSE', 'SZSE', 'BJ'],
                                 help='交易所筛选（默认全市场）')
    parser_poll_once.add_argument('--output', type=str, default='snapshot_result.csv',
                                 help='输出CSV文件路径 (默认: snapshot_result.csv)')
    parser_poll_once.set_defaults(func=cmd_poll_once)
    
    # 持续轮询命令
    parser_poll_cont = subparsers.add_parser('poll-continuous', help='执行持续轮询')
    parser_poll_cont.add_argument('--interval', type=float, default=30.0,
                                 help='轮询间隔（秒） (默认: 30)')
    parser_poll_cont.add_argument('--exchange', type=str, choices=['SSE', 'SZSE', 'BJ'],
                                 help='交易所筛选')
    parser_poll_cont.add_argument('--max-polls', type=int,
                                 help='最大轮询次数，不指定则为无限轮询')
    parser_poll_cont.set_defaults(func=cmd_poll_continuous)
    
    # 列出股票命令
    parser_list = subparsers.add_parser('list-stocks', help='列出数据库中的股票')
    parser_list.add_argument('--show', action='store_true',
                            help='显示具体股票代码')
    parser_list.add_argument('--exchange', type=str, choices=['SSE', 'SZSE', 'BJ'],
                            help='按交易所筛选')
    parser_list.add_argument('--market', type=str, choices=['主板', '创业板', '科创板', '北交所'],
                            help='按市场类型筛选')
    parser_list.add_argument('--min-records', type=int, default=1,
                            help='最小历史记录数')
    parser_list.add_argument('--limit', type=int, default=20,
                            help='显示数量限制 (默认: 20)')
    parser_list.set_defaults(func=cmd_list_stocks)
    
    # 性能对比命令
    parser_compare = subparsers.add_parser('compare-methods', help='对比查询方法性能')
    parser_compare.set_defaults(func=cmd_compare_methods)
    
    # 解析参数
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        sys.exit(1)
    
    # 执行命令
    args.func(args)


if __name__ == "__main__":
    main()
