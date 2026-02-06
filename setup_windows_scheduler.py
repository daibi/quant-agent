#!/usr/bin/env python3
"""
Windows任务计划程序配置脚本

功能：
1. 创建收盘热榜采集任务（每天16:00和22:00）
2. 创建竞价监控任务（每天9:15-9:27运行）

使用：
    python setup_windows_scheduler.py --install    # 安装所有任务
    python setup_windows_scheduler.py --remove     # 移除所有任务
    python setup_windows_scheduler.py --list       # 列出已有任务

注意：需要以管理员权限运行
"""

import os
import sys
import subprocess
import argparse
from pathlib import Path
from datetime import datetime


def get_project_paths():
    """获取项目路径"""
    project_root = Path(__file__).parent.absolute()
    python_exe = sys.executable
    scheduler_script = project_root / "src" / "workflow" / "auction_monitor_scheduler.py"
    
    return {
        'project_root': str(project_root),
        'python_exe': python_exe,
        'scheduler_script': str(scheduler_script)
    }


def run_schtasks(args_list):
    """运行schtasks命令"""
    try:
        result = subprocess.run(
            ['schtasks'] + args_list,
            capture_output=True,
            text=True,
            encoding='gbk'  # Windows中文系统使用GBK编码
        )
        return result.returncode == 0, result.stdout, result.stderr
    except Exception as e:
        return False, "", str(e)


def create_hot_rank_task_16h():
    """创建收盘热榜采集任务（16:00）"""
    paths = get_project_paths()
    task_name = "AuctionMonitor_HotRank_16H"
    
    # 任务命令
    command = f'"{paths["python_exe"]}" "{paths["scheduler_script"]}" --mode collect'
    
    # 创建任务参数
    args = [
        '/Create',
        '/TN', task_name,
        '/TR', command,
        '/SC', 'DAILY',
        '/ST', '16:00',
        '/RU', 'SYSTEM',
        '/RL', 'HIGHEST',
        '/F'  # 强制覆盖
    ]
    
    success, stdout, stderr = run_schtasks(args)
    
    if success:
        print(f"✓ 任务创建成功: {task_name}")
        print(f"  执行时间: 每天 16:00")
        print(f"  执行命令: {command}")
    else:
        print(f"✗ 任务创建失败: {task_name}")
        print(f"  错误: {stderr}")
    
    return success


def create_hot_rank_task_22h():
    """创建晚间热榜采集任务（22:00）"""
    paths = get_project_paths()
    task_name = "AuctionMonitor_HotRank_22H"
    
    command = f'"{paths["python_exe"]}" "{paths["scheduler_script"]}" --mode collect'
    
    args = [
        '/Create',
        '/TN', task_name,
        '/TR', command,
        '/SC', 'DAILY',
        '/ST', '22:00',
        '/RU', 'SYSTEM',
        '/RL', 'HIGHEST',
        '/F'
    ]
    
    success, stdout, stderr = run_schtasks(args)
    
    if success:
        print(f"✓ 任务创建成功: {task_name}")
        print(f"  执行时间: 每天 22:00")
        print(f"  执行命令: {command}")
    else:
        print(f"✗ 任务创建失败: {task_name}")
        print(f"  错误: {stderr}")
    
    return success


def create_auction_monitor_task():
    """
    创建竞价监控任务（9:15）
    
    注意：这个任务会在9:15启动，运行约12分钟（到9:27）
    """
    paths = get_project_paths()
    task_name = "AuctionMonitor_Auction_915"
    
    command = f'"{paths["python_exe"]}" "{paths["scheduler_script"]}" --mode monitor'
    
    args = [
        '/Create',
        '/TN', task_name,
        '/TR', command,
        '/SC', 'DAILY',
        '/ST', '09:15',
        '/RU', 'SYSTEM',
        '/RL', 'HIGHEST',
        '/F'
    ]
    
    success, stdout, stderr = run_schtasks(args)
    
    if success:
        print(f"✓ 任务创建成功: {task_name}")
        print(f"  执行时间: 每天 09:15")
        print(f"  执行命令: {command}")
        print(f"  运行时长: 约12分钟（到09:27）")
    else:
        print(f"✗ 任务创建失败: {task_name}")
        print(f"  错误: {stderr}")
    
    return success


def create_continuous_monitor_task():
    """
    创建持续监控守护进程
    
    这个任务会在用户登录时启动，持续运行，自动在指定时间执行相应任务
    """
    paths = get_project_paths()
    task_name = "AuctionMonitor_Continuous"
    
    command = f'"{paths["python_exe"]}" "{paths["scheduler_script"]}" --mode continuous'
    
    args = [
        '/Create',
        '/TN', task_name,
        '/TR', command,
        '/SC', 'ONLOGON',  # 用户登录时启动
        '/RU', os.getlogin(),  # 当前用户
        '/RL', 'HIGHEST',
        '/F'
    ]
    
    success, stdout, stderr = run_schtasks(args)
    
    if success:
        print(f"✓ 任务创建成功: {task_name}")
        print(f"  触发条件: 用户登录时")
        print(f"  执行命令: {command}")
        print(f"  说明: 持续守护进程，自动执行所有定时任务")
    else:
        print(f"✗ 任务创建失败: {task_name}")
        print(f"  错误: {stderr}")
    
    return success


def remove_all_tasks():
    """移除所有相关任务"""
    task_names = [
        "AuctionMonitor_HotRank_16H",
        "AuctionMonitor_HotRank_22H",
        "AuctionMonitor_Auction_915",
        "AuctionMonitor_Continuous"
    ]
    
    print("\n移除任务...")
    for task_name in task_names:
        args = ['/Delete', '/TN', task_name, '/F']
        success, stdout, stderr = run_schtasks(args)
        
        if success:
            print(f"✓ 已移除: {task_name}")
        else:
            if "不存在" in stderr or "does not exist" in stderr:
                print(f"- 任务不存在: {task_name}")
            else:
                print(f"✗ 移除失败: {task_name} - {stderr}")


def list_tasks():
    """列出所有相关任务"""
    success, stdout, stderr = run_schtasks(['/Query', '/FO', 'LIST', '/V'])
    
    if success:
        # 过滤出我们的任务
        lines = stdout.split('\n')
        in_our_task = False
        task_info = []
        
        for line in lines:
            if 'AuctionMonitor' in line:
                in_our_task = True
            
            if in_our_task:
                task_info.append(line)
                
                if line.strip() == '':
                    in_our_task = False
        
        if task_info:
            print("\n已配置的竞价监控任务:")
            print("=" * 60)
            print('\n'.join(task_info))
        else:
            print("\n未找到竞价监控相关任务")
    else:
        print(f"查询失败: {stderr}")


def install_all_tasks():
    """安装所有任务"""
    print("=" * 60)
    print("安装竞价监控定时任务")
    print("=" * 60)
    print()
    
    paths = get_project_paths()
    print(f"项目路径: {paths['project_root']}")
    print(f"Python: {paths['python_exe']}")
    print(f"调度脚本: {paths['scheduler_script']}")
    print()
    
    # 检查脚本是否存在
    if not Path(paths['scheduler_script']).exists():
        print(f"错误: 调度脚本不存在: {paths['scheduler_script']}")
        print("请确保路径正确")
        return False
    
    results = []
    
    print("创建收盘热榜采集任务（16:00）...")
    results.append(create_hot_rank_task_16h())
    print()
    
    print("创建晚间热榜采集任务（22:00）...")
    results.append(create_hot_rank_task_22h())
    print()
    
    print("创建竞价监控任务（09:15）...")
    results.append(create_auction_monitor_task())
    print()
    
    # print("创建持续监控守护进程...")
    # results.append(create_continuous_monitor_task())
    # print()
    
    print("=" * 60)
    if all(results):
        print(f"✓ 所有任务安装成功！")
        print()
        print("任务列表:")
        print("  - 16:00: 收盘热榜采集")
        print("  - 22:00: 晚间热榜采集")
        print("  - 09:15: 开盘竞价监控")
        # print("  - ONLOGON: 持续监控守护进程")
    else:
        print(f"✗ 部分任务安装失败")
    print("=" * 60)
    
    return all(results)


def main():
    """命令行入口"""
    parser = argparse.ArgumentParser(description='Windows任务计划配置')
    parser.add_argument('--install', action='store_true',
                        help='安装所有定时任务')
    parser.add_argument('--remove', action='store_true',
                        help='移除所有定时任务')
    parser.add_argument('--list', action='store_true',
                        help='列出当前任务')
    
    args = parser.parse_args()
    
    if args.remove:
        remove_all_tasks()
    elif args.list:
        list_tasks()
    elif args.install:
        install_all_tasks()
    else:
        parser.print_help()
        print("\n示例:")
        print("  python setup_windows_scheduler.py --install")
        print("  python setup_windows_scheduler.py --remove")
        print("  python setup_windows_scheduler.py --list")


if __name__ == '__main__':
    main()
