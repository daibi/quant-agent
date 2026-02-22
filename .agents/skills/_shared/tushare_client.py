#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tushare 数据接口客户端 (Shared Module)

提供 Tushare Pro API 接口封装，供所有 skill 共享使用。

Usage:
    from _shared import TushareClient
    
    client = TushareClient()
    df = client.pro.daily(ts_code='000001.SZ')
"""

import os
import logging
from pathlib import Path
from typing import Optional

import pandas as pd
import tushare as ts

# 配置日志
logger = logging.getLogger(__name__)


def _load_env():
    """
    加载环境变量，尝试多个可能的位置
    
    搜索顺序：
    1. 当前工作目录
    2. 项目根目录（.agents/skills/../../）
    3. skill 目录
    """
    from dotenv import load_dotenv
    
    env_paths = [
        Path('.env'),
        Path(__file__).parent.parent.parent.parent / '.env',  # 项目根目录
        Path(__file__).parent / '.env',  # _shared 目录
    ]
    
    for env_path in env_paths:
        if env_path.exists():
            load_dotenv(env_path)
            logger.debug(f"Loaded env from: {env_path}")
            return env_path
    
    logger.warning("No .env file found")
    return None


# 模块加载时自动加载环境变量
_load_env()


class TushareClient:
    """
    Tushare 数据客户端
    
    封装 Tushare Pro API，自动处理 token 加载和初始化。
    
    Attributes:
        token: Tushare API Token
        pro: Tushare Pro API 实例
    
    Example:
        >>> client = TushareClient()
        >>> df = client.pro.daily(ts_code='000001.SZ', start_date='20240101')
    """
    
    def __init__(self, token: Optional[str] = None):
        """
        初始化 Tushare 客户端
        
        Args:
            token: Tushare API Token，如果不提供则从环境变量 TUSHARE_TOKEN 读取
        
        Raises:
            ValueError: 如果 token 未提供且环境变量也未设置
        """
        # 从参数或环境变量获取 token
        self.token = token or os.getenv('TUSHARE_TOKEN')
        
        if not self.token:
            raise ValueError(
                "请提供 Tushare Token！\n"
                "1. 在 .env 文件中设置 TUSHARE_TOKEN=your_token\n"
                "2. 或在初始化时传入 token 参数\n"
                "3. 确保 .env 文件位于项目根目录"
            )
        
        # 初始化 pro 接口
        self.pro = ts.pro_api(self.token)
        logger.info("[TushareClient] Initialized successfully")
    
    def __repr__(self) -> str:
        token_display = self.token[:10] + "..." if self.token else "None"
        return f"TushareClient(token={token_display})"


def create_client(token: Optional[str] = None) -> TushareClient:
    """
    创建 Tushare 客户端的便捷函数
    
    Args:
        token: Tushare API Token
    
    Returns:
        TushareClient 实例
    
    Example:
        >>> client = create_client()
        >>> df = client.pro.daily(ts_code='000001.SZ')
    """
    return TushareClient(token)


if __name__ == "__main__":
    # 测试代码
    print("=" * 50)
    print("Tushare Client Test (Shared Module)")
    print("=" * 50)
    
    try:
        client = create_client()
        print(f"客户端初始化成功！")
        print(f"Token: {client.token[:15]}...")
        print(f"Pro API: {client.pro}")
    except Exception as e:
        print(f"测试失败: {e}")
        import sys
        sys.exit(1)
