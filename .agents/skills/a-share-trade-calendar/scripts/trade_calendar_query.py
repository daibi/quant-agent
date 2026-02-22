#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
A 股交易日历查询脚本

功能:
- 判断某日是否为交易日
- 获取最近 N 个交易日
- 获取日期范围内的交易日
- 获取前/后一个交易日
- 查看数据库信息

使用方法:
    python trade_calendar_query.py <command> [args]

Commands:
    is-trading-day <date>     判断指定日期是否为交易日 (YYYYMMDD)
    last-n <n> [date]         获取最近 N 个交易日，可选参考日期
    range <start> <end>       获取日期范围内的交易日列表
    prev <date>               获取前一个交易日
    next <date>               获取后一个交易日
    pair [date]               获取最近的交易日对 (today, yesterday)
    info                      显示数据库信息

Examples:
    python trade_calendar_query.py is-trading-day 20250214
    python trade_calendar_query.py last-n 5
    python trade_calendar_query.py range 20250101 20250214
    python trade_calendar_query.py prev 20250214
    python trade_calendar_query.py next 20250214
    python trade_calendar_query.py pair 20250214
    python trade_calendar_query.py info
"""

import sys
import os
from pathlib import Path
from datetime import datetime

# 设置 Windows 控制台 UTF-8 编码
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

# 获取脚本所在目录
SCRIPT_DIR = Path(__file__).parent

# 导入本地模块
from tushare_client import TushareClient
from trade_calendar_manager import TradeCalendarManager


def get_calendar_manager():
    """获取交易日历管理器"""
    client = TushareClient()
    # 数据库保存在 skill 目录下的 data 文件夹
    db_path = SCRIPT_DIR.parent / "data" / "trade_calendar.db"
    return TradeCalendarManager(db_path=db_path, tushare_pro=client.pro)


def cmd_is_trading_day(date: str):
    """判断是否为交易日"""
    cal = get_calendar_manager()
    result = cal.is_trading_day(date)
    status = "是交易日" if result else "不是交易日"
    print(f"{date}: {status}")
    return result


def cmd_last_n(n: int, reference_date: str = None):
    """获取最近 N 个交易日"""
    cal = get_calendar_manager()
    if reference_date is None:
        reference_date = datetime.now().strftime('%Y%m%d')
    result = cal.get_last_n_trading_days(n, reference_date=reference_date)
    print(f"从 {reference_date} 往前最近 {n} 个交易日:")
    for i, date in enumerate(result, 1):
        # 转换为可读格式
        dt = datetime.strptime(date, '%Y%m%d')
        weekday = ['周一', '周二', '周三', '周四', '周五', '周六', '周日'][dt.weekday()]
        print(f"  {i}. {date} ({weekday})")
    return result


def cmd_range(start_date: str, end_date: str):
    """获取日期范围内的交易日"""
    cal = get_calendar_manager()
    result = cal.get_trading_days_between(start_date, end_date)
    print(f"{start_date} 到 {end_date} 之间的交易日:")
    print(f"  共 {len(result)} 个交易日")
    if len(result) <= 20:
        for date in result:
            dt = datetime.strptime(date, '%Y%m%d')
            weekday = ['周一', '周二', '周三', '周四', '周五', '周六', '周日'][dt.weekday()]
            print(f"    {date} ({weekday})")
    else:
        print(f"    前 5 个: {', '.join(result[:5])}")
        print(f"    ...")
        print(f"    后 5 个: {', '.join(result[-5:])}")
    return result


def cmd_prev(date: str):
    """获取前一个交易日"""
    cal = get_calendar_manager()
    result = cal.get_previous_trading_day(date)
    if result:
        dt = datetime.strptime(result, '%Y%m%d')
        weekday = ['周一', '周二', '周三', '周四', '周五', '周六', '周日'][dt.weekday()]
        print(f"{date} 的前一个交易日是: {result} ({weekday})")
    else:
        print(f"未找到 {date} 的前一个交易日")
    return result


def cmd_next(date: str):
    """获取后一个交易日"""
    cal = get_calendar_manager()
    result = cal.get_next_trading_day(date)
    if result:
        dt = datetime.strptime(result, '%Y%m%d')
        weekday = ['周一', '周二', '周三', '周四', '周五', '周六', '周日'][dt.weekday()]
        print(f"{date} 的后一个交易日是: {result} ({weekday})")
    else:
        print(f"未找到 {date} 的后一个交易日")
    return result


def cmd_pair(reference_date: str = None):
    """获取最近的交易日对"""
    cal = get_calendar_manager()
    today, yesterday = cal.get_recent_trading_days_pair(reference_date)
    ref = reference_date or datetime.now().strftime('%Y%m%d')
    print(f"参考日期: {ref}")
    print(f"  最近交易日 (today):     {today}")
    print(f"  前一个交易日 (yesterday): {yesterday}")
    return today, yesterday


def cmd_info():
    """显示数据库信息"""
    cal = get_calendar_manager()
    info = cal.get_database_info()
    print("=" * 50)
    print("交易日历数据库信息")
    print("=" * 50)
    print(f"数据库路径: {info['db_path']}")
    print(f"总记录数:   {info['total_records']}")
    print(f"交易日数量: {info['trading_days']}")
    if info['date_range']:
        print(f"日期范围:   {info['date_range']['start']} ~ {info['date_range']['end']}")
    print("=" * 50)
    return info


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    
    command = sys.argv[1]
    
    try:
        if command == 'is-trading-day':
            if len(sys.argv) < 3:
                print("错误: 需要提供日期参数 (YYYYMMDD)")
                sys.exit(1)
            cmd_is_trading_day(sys.argv[2])
        
        elif command == 'last-n':
            if len(sys.argv) < 3:
                print("错误: 需要提供 N 参数")
                sys.exit(1)
            n = int(sys.argv[2])
            ref_date = sys.argv[3] if len(sys.argv) > 3 else None
            cmd_last_n(n, ref_date)
        
        elif command == 'range':
            if len(sys.argv) < 4:
                print("错误: 需要提供开始日期和结束日期")
                sys.exit(1)
            cmd_range(sys.argv[2], sys.argv[3])
        
        elif command == 'prev':
            if len(sys.argv) < 3:
                print("错误: 需要提供日期参数")
                sys.exit(1)
            cmd_prev(sys.argv[2])
        
        elif command == 'next':
            if len(sys.argv) < 3:
                print("错误: 需要提供日期参数")
                sys.exit(1)
            cmd_next(sys.argv[2])
        
        elif command == 'pair':
            ref_date = sys.argv[2] if len(sys.argv) > 2 else None
            cmd_pair(ref_date)
        
        elif command == 'info':
            cmd_info()
        
        else:
            print(f"未知命令: {command}")
            print(__doc__)
            sys.exit(1)
    
    except Exception as e:
        print(f"错误: {e}")
        sys.exit(1)


if __name__ == '__main__':
    main()
