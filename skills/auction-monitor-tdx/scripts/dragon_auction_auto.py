#!/usr/bin/env python3
"""
龙头股竞价自动监控脚本
非交互式，自动进入持续监控模式直到09:25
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
    print("龙头股竞价自动监控")
    print(f"当前时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("监控时段: 09:15 - 09:25")
    print("=" * 70)
    
    # 创建采集器
    collector = AuctionCollectorTdxV2()
    
    # 加载龙头股池
    stocks = load_dragon_pool()
    
    if not stocks:
        print("\n[ERROR] 无法加载龙头股池")
        return 1
    
    # 设置股票池
    collector.set_stock_pool(stocks, 'dragon_head')
    
    # 初始化通达信
    print("\n正在连接通达信...")
    if not collector.initialize_tdx():
        print("连接失败！")
        return 1
    
    # 直接启动持续监控（非交互式）
    print("\n启动自动监控...")
    collector.start_monitoring(duration_minutes=15, interval_seconds=30)
    
    print("\n监控结束")
    return 0


if __name__ == '__main__':
    exit(main())
