#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Shared utilities for skills

提供所有 skill 共享的工具函数。
"""

import os
from pathlib import Path
from typing import Optional


def get_project_root() -> Path:
    """
    获取项目根目录路径
    
    基于 _shared 模块的位置计算项目根目录。
    假设 _shared 位于 .agents/skills/_shared/
    
    Returns:
        项目根目录的 Path 对象
    
    Example:
        >>> root = get_project_root()
        >>> print(root)  # /path/to/quant-agent
    """
    # _shared 的父目录是 skills，再父目录是 .agents，再父目录是项目根目录
    return Path(__file__).parent.parent.parent.parent


def get_data_dir() -> Path:
    """
    获取项目数据目录
    
    Returns:
        数据目录的 Path 对象 (项目根目录/data/)
    """
    return get_project_root() / "data"


def load_env_file(env_path: Optional[Path] = None) -> Optional[Path]:
    """
    加载环境变量文件
    
    Args:
        env_path: 指定的 .env 文件路径，None则自动搜索
    
    Returns:
        加载的 .env 文件路径，未找到则返回 None
    """
    from dotenv import load_dotenv
    
    if env_path is None:
        # 自动搜索
        env_paths = [
            Path('.env'),
            get_project_root() / '.env',
            Path(__file__).parent / '.env',
        ]
    else:
        env_paths = [env_path]
    
    for path in env_paths:
        if path.exists():
            load_dotenv(path)
            return path
    
    return None


def ensure_dir(path: Path) -> Path:
    """
    确保目录存在，不存在则创建
    
    Args:
        path: 目录路径
    
    Returns:
        Path 对象
    """
    path.mkdir(parents=True, exist_ok=True)
    return path


def format_stock_code(code: str) -> str:
    """
    格式化股票代码，确保带有交易所后缀
    
    Args:
        code: 股票代码，如 '000001' 或 '000001.SZ'
    
    Returns:
        带后缀的股票代码，如 '000001.SZ'
    
    Example:
        >>> format_stock_code('000001')
        '000001.SZ'
        >>> format_stock_code('600000')
        '600000.SH'
        >>> format_stock_code('000001.SZ')
        '000001.SZ'
    """
    if '.' in code:
        return code
    
    # 根据代码前缀判断交易所
    if code.startswith('6') or code.startswith('688'):
        return f"{code}.SH"
    elif code.startswith('0') or code.startswith('3') or code.startswith('00'):
        return f"{code}.SZ"
    elif code.startswith('8') or code.startswith('9'):
        return f"{code}.BJ"
    else:
        # 默认深交所
        return f"{code}.SZ"


def get_exchange(ts_code: str) -> str:
    """
    从股票代码获取交易所
    
    Args:
        ts_code: 带后缀的股票代码
    
    Returns:
        交易所代码 (SSE/SZSE/BJ/UNKNOWN)
    """
    if ts_code.endswith('.SH'):
        return 'SSE'
    elif ts_code.endswith('.SZ'):
        return 'SZSE'
    elif ts_code.endswith('.BJ'):
        return 'BJ'
    return 'UNKNOWN'


def get_market_type(ts_code: str) -> str:
    """
    从股票代码获取市场类型
    
    Args:
        ts_code: 股票代码
    
    Returns:
        市场类型 (主板/创业板/科创板/北交所/未知)
    """
    code = ts_code.split('.')[0]  # 去掉后缀
    
    if code.startswith('688'):
        return '科创板'
    elif code.startswith('3'):
        return '创业板'
    elif code.startswith('8') or code.startswith('9'):
        return '北交所'
    elif code.startswith('0') or code.startswith('6'):
        return '主板'
    return '未知'


if __name__ == "__main__":
    # 测试
    print("Utils Test")
    print("-" * 50)
    
    print(f"Project root: {get_project_root()}")
    print(f"Data dir: {get_data_dir()}")
    
    # 测试股票代码格式化
    test_codes = ['000001', '600000', '688001', '300001', '000001.SZ']
    for code in test_codes:
        formatted = format_stock_code(code)
        exchange = get_exchange(formatted)
        market = get_market_type(formatted)
        print(f"{code:12s} -> {formatted:12s} ({exchange}, {market})")
