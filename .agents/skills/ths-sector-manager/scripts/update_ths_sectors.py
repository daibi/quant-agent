#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
同花顺板块指数数据更新脚本

用法：
    python update_ths_sectors.py              # 更新所有数据（板块列表+成分股）
    python update_ths_sectors.py --indices-only   # 仅更新板块列表
    python update_ths_sectors.py --members-only   # 仅更新所有板块的成分股
    python update_ths_sectors.py --list           # 查看板块列表
    python update_ths_sectors.py --members CODE   # 查看指定板块成分股
    python update_ths_sectors.py --stats          # 查看统计信息
"""

import sys
from pathlib import Path
import argparse

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent.parent.parent.parent
sys.path.insert(0, str(project_root))

from ths_sector_manager import ThsSectorManager


def main():
    parser = argparse.ArgumentParser(description='更新同花顺板块指数数据')
    parser.add_argument('--indices-only', action='store_true', 
                        help='仅更新板块列表，不更新成分股')
    parser.add_argument('--members-only', action='store_true',
                        help='仅更新所有板块的成分股（不更新板块列表）')
    parser.add_argument('--list', action='store_true',
                        help='列出所有板块')
    parser.add_argument('--members', type=str, metavar='CODE',
                        help='查看指定板块的成分股（如：881140.TI）')
    parser.add_argument('--stats', action='store_true',
                        help='查看数据统计信息')
    parser.add_argument('--db-path', type=str,
                        help='指定数据库路径')
    
    args = parser.parse_args()
    
    # 创建管理器
    db_path = Path(args.db_path) if args.db_path else None
    manager = ThsSectorManager(db_path=db_path)
    
    if args.list:
        # 列出指数
        print("=" * 80)
        print("同花顺特色指数列表")
        print("=" * 80)
        
        sectors = manager.get_sectors_with_members()
        if sectors.empty:
            print("数据库为空，请先执行更新")
            return
        
        print(f"\n共 {len(sectors)} 个特色指数:\n")
        
        # 格式化输出
        for _, row in sectors.iterrows():
            code = row['ts_code']
            name = row['name']
            count = row['count'] if pd.notna(row['count']) else 0
            actual = row['actual_count']
            print(f"{code:12} | {name:30} | 官方:{count:4}只 | 实际:{actual:4}只")
    
    elif args.members:
        # 查看成分股
        sector_code = args.members
        print("=" * 80)
        print(f"指数 {sector_code} 的成分股")
        print("=" * 80)
        
        members = manager.get_members(sector_code)
        if members.empty:
            print("未找到成分股数据，请确保已执行更新")
            return
        
        # 获取指数名称
        sectors = manager.get_sectors()
        sector_name = sectors[sectors['ts_code'] == sector_code]['name'].values
        if len(sector_name) > 0:
            print(f"\n指数名称: {sector_name[0]}")
        
        print(f"成分股数量: {len(members)}\n")
        
        # 显示成分股
        for i, row in members.iterrows():
            print(f"  {row['con_code']:12} {row['con_name']}")
            if i >= 29 and len(members) > 30:
                print(f"  ... 还有 {len(members) - 30} 只")
                break
    
    elif args.stats:
        # 查看统计
        print("=" * 80)
        print("数据统计")
        print("=" * 80)
        
        stats = manager.get_sector_stats()
        print(f"\n特色指数数量: {stats['sector_count']}")
        print(f"成分股记录数: {stats['member_records']}")
        print(f"去重后股票数: {stats['unique_stocks']}")
        print(f"最近更新: {stats['last_update']}")
    
    elif args.indices_only:
        # 仅更新板块列表
        print("=" * 80)
        print("更新板块列表")
        print("=" * 80)
        
        count = manager.update_sectors()
        print(f"\n更新了 {count} 个板块")
    
    elif args.members_only:
        # 仅更新成分股
        print("=" * 80)
        print("更新板块成分股")
        print("=" * 80)
        print("\n开始更新成分股...")
        
        result = manager.update_all_members()
        
        print("\n" + "=" * 80)
        print("更新完成")
        print("=" * 80)
        print(f"板块总数: {result['total']} 个")
        print(f"成功: {result['success']} 个")
        print(f"失败: {result['failed']} 个")
    
    else:
        # 更新所有数据
        print("=" * 80)
        print("更新同花顺板块指数数据")
        print("=" * 80)
        print("\n开始更新...")
        
        result = manager.update_all()
        
        print("\n" + "=" * 80)
        print("更新完成")
        print("=" * 80)
        print(f"板块列表: 更新了 {result['sectors_updated']} 个")
        print(f"成分股: 总计 {result['members_stats']['total']} 个板块")
        print(f"        成功 {result['members_stats']['success']} 个")
        print(f"        失败 {result['members_stats']['failed']} 个")


if __name__ == "__main__":
    import pandas as pd  # noqa: F401 - 用于 args.list 中的 pd.notna
    main()
