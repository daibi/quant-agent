#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
查看本地数据库中的板块和成分股信息

用法：
    python show_sectors.py                    # 显示板块统计信息
    python show_sectors.py --list             # 列出所有板块
    python show_sectors.py --list --type N    # 只列出概念板块
    python show_sectors.py --search 机器人    # 搜索板块名称
    python show_sectors.py --members 885943   # 查看指定板块成分股
    python show_sectors.py --top 20           # 显示成分股最多的20个板块
"""

import sys
from pathlib import Path
import argparse

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent.parent.parent.parent
sys.path.insert(0, str(project_root))

from ths_sector_manager import ThsSectorManager


def format_number(n):
    """格式化数字"""
    if n is None or (isinstance(n, float) and (n != n)):  # NaN check
        return "-"
    return f"{int(n):,}"


def show_stats(manager):
    """显示统计信息"""
    stats = manager.get_sector_stats()
    
    print("=" * 80)
    print("数据库统计信息")
    print("=" * 80)
    print(f"\n板块总数: {stats['sector_count']} 个")
    print(f"成分股记录: {format_number(stats['member_records'])} 条")
    print(f"去重后股票: {format_number(stats['unique_stocks'])} 只")
    print(f"最近更新: {stats['last_update']}")
    
    # 按类型统计
    sectors = manager.get_sectors()
    if not sectors.empty:
        print("\n板块类型分布:")
        type_names = {'N': '概念板块', 'I': '行业板块', 'R': '地区板块'}
        for t, count in sectors.groupby('type').size().items():
            name = type_names.get(t, t)
            print(f"  {name:12} ({t}): {count:4} 个")
        
        # 按前缀统计
        print("\n板块前缀分布:")
        sectors['prefix'] = sectors['ts_code'].str[:3]
        for prefix, count in sectors.groupby('prefix').size().sort_index().items():
            print(f"  {prefix}xxx: {count:4} 个")


def show_list(manager, sector_type=None, search=None, top=None):
    """显示板块列表"""
    sectors = manager.get_sectors_with_members()
    
    if sectors.empty:
        print("数据库为空")
        return
    
    # 筛选
    if sector_type:
        sectors = sectors[sectors['type'] == sector_type]
    
    if search:
        sectors = sectors[sectors['name'].str.contains(search, na=False, case=False)]
    
    # 排序
    if top:
        sectors = sectors.nlargest(top, 'actual_count')
    else:
        sectors = sectors.sort_values('ts_code')
    
    print("=" * 80)
    title = "板块列表"
    if sector_type:
        type_names = {'N': '概念板块', 'I': '行业板块', 'R': '地区板块'}
        title = type_names.get(sector_type, sector_type) + "列表"
    if search:
        title += f" (搜索: {search})"
    if top:
        title = f"成分股最多的{top}个板块"
    print(title)
    print("=" * 80)
    
    print(f"\n共 {len(sectors)} 个板块:\n")
    
    # 表头
    print(f"{'代码':<15} {'类型':<6} {'名称':<30} {'官方成分数':>10} {'实际成分数':>10}")
    print("-" * 80)
    
    # 内容
    for _, row in sectors.iterrows():
        code = row['ts_code']
        type_abbr = row['type']
        name = row['name'][:28]  # 截断名称
        count_official = format_number(row['count'])
        count_actual = format_number(row['actual_count'])
        print(f"{code:<15} {type_abbr:<6} {name:<30} {count_official:>10} {count_actual:>10}")


def show_members(manager, sector_code, no_wait=False):
    """显示板块成分股"""
    # 自动补全代码
    if not sector_code.endswith('.TI'):
        sector_code = sector_code + '.TI'
    
    # 获取板块信息
    sectors = manager.get_sectors()
    sector_info = sectors[sectors['ts_code'] == sector_code]
    
    if sector_info.empty:
        print(f"未找到板块: {sector_code}")
        return
    
    sector_name = sector_info.iloc[0]['name']
    sector_type = sector_info.iloc[0]['type']
    
    # 获取成分股
    members = manager.get_members(sector_code)
    
    print("=" * 80)
    type_names = {'N': '概念板块', 'I': '行业板块', 'R': '地区板块'}
    type_name = type_names.get(sector_type, sector_type)
    print(f"{type_name}: {sector_name} ({sector_code})")
    print("=" * 80)
    
    if members.empty:
        print("\n该板块暂无成分股数据")
        return
    
    print(f"\n成分股数量: {len(members)} 只\n")
    
    # 分页显示
    page_size = 50 if not no_wait else 9999  # 非交互模式显示全部
    total_pages = (len(members) + page_size - 1) // page_size
    
    for page in range(total_pages):
        start = page * page_size
        end = min(start + page_size, len(members))
        
        if not no_wait:
            print(f"\n--- 第 {page + 1}/{total_pages} 页 (共 {len(members)} 只) ---\n")
        
        for i in range(start, end):
            row = members.iloc[i]
            print(f"  {i+1:4}. {row['con_code']:12} {row['con_name']}")
        
        if not no_wait and page < total_pages - 1:
            try:
                input("\n按 Enter 键查看下一页，或 Ctrl+C 退出...")
            except KeyboardInterrupt:
                print("\n\n已退出")
                return


def main():
    parser = argparse.ArgumentParser(description='查看本地数据库中的板块和成分股信息')
    parser.add_argument('--list', action='store_true', help='列出所有板块')
    parser.add_argument('--type', type=str, choices=['N', 'I', 'R'], help='筛选板块类型 (N=概念, I=行业, R=地区)')
    parser.add_argument('--search', type=str, help='按名称搜索板块（支持模糊匹配）')
    parser.add_argument('--members', type=str, metavar='CODE', help='查看指定板块的成分股（如: 885943 或 885943.TI）')
    parser.add_argument('--no-wait', action='store_true', help='非交互模式（查看成分股时不暂停）')
    parser.add_argument('--top', type=int, help='显示成分股最多的N个板块')
    parser.add_argument('--db-path', type=str, help='指定数据库路径')
    
    args = parser.parse_args()
    
    # 创建管理器
    db_path = Path(args.db_path) if args.db_path else None
    manager = ThsSectorManager(db_path=db_path)
    
    if args.members:
        show_members(manager, args.members, args.no_wait)
    elif args.list or args.type or args.search or args.top:
        show_list(manager, args.type, args.search, args.top)
    else:
        show_stats(manager)


if __name__ == "__main__":
    main()
