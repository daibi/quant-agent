#!/usr/bin/env python3
"""
龙头股竞价监控快速脚本
直接加载 quant-agent 数据库中的龙头股池进行监控

使用方法:
    python quick_dragon_monitor.py
"""

import sys
import os
from pathlib import Path
from datetime import datetime

# 添加通达信路径
sys.path.insert(0, r'E:\tdx_test\PYPlugins\user')

# 添加 quant-agent 路径
quant_agent_path = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(quant_agent_path))

from auction_collector_tdx_v2 import AuctionCollectorTdxV2, load_dragon_pool


def main():
    print("=" * 70)
    print("龙头股竞价监控")
    print(f"当前时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)
    
    # 创建采集器
    collector = AuctionCollectorTdxV2()
    
    # 加载龙头股池
    stocks = load_dragon_pool()
    
    if not stocks:
        print("\n[错误] 无法从数据库加载龙头股池")
        print("请确保:")
        print("  1. 已经运行过 dragon_head_selector.py 生成股池")
        print("  2. 数据库路径正确: data/auction_monitor.db")
        return
    
    # 设置股票池
    collector.set_stock_pool(stocks, 'dragon_head')
    
    # 初始化通达信
    print("\n正在连接通达信...")
    if not collector.initialize_tdx():
        print("连接失败！请确保:")
        print("  1. 通达信客户端已启动")
        print("  2. 已登录账号")
        return
    
    # 单次采集测试
    print("\n执行单次采集测试...")
    result = collector.collect_once()
    
    if result['success']:
        print(f"\n✓ 采集成功！")
        print(f"  股票数量: {result['count']}")
        print(f"  信号数量: {result['signals']}")
        print(f"  耗时: {result['elapsed']:.2f}秒")
        
        # 显示详细数据
        df = result['df']
        if not df.empty:
            print(f"\n【数据统计】")
            print(f"  平均高开: {df['high_open_pct'].mean():.2f}%")
            print(f"  最高高开: {df['high_open_pct'].max():.2f}%")
            print(f"  平均买/卖比: {df['buy_sell_ratio'].mean():.2f}")
            
            # 显示强势股票（高开+买盘强）
            strong = df[(df['high_open_pct'] > 3) & (df['buy_sell_ratio'] > 3)]
            if not strong.empty:
                print(f"\n【强势股票】共 {len(strong)} 只:")
                for _, row in strong.head(10).iterrows():
                    print(f"  {row['ts_code']} {row['name']}: "
                          f"+{row['high_open_pct']:.2f}% 买/卖={row['buy_sell_ratio']:.1f}")
    
    # 询问是否启动持续监控
    try:
        print("\n" + "=" * 70)
        response = input("是否启动持续监控? (y/n): ").strip().lower()
        if response == 'y':
            print("\n启动竞价监控 (5秒/次)，按 Ctrl+C 停止...")
            collector.start_monitoring(duration_minutes=10, interval_seconds=5)
    except KeyboardInterrupt:
        print("\n已取消")
    except EOFError:
        pass


if __name__ == '__main__':
    main()
