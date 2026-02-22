#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tushare 数据接口客户端

本文件为兼容层，实际实现位于 _shared 模块。
保留此文件以维持向后兼容性。

推荐直接使用 _shared 模块:
    from _shared import TushareClient
"""

import sys
from pathlib import Path

# 添加 _shared 到路径
_shared_path = Path(__file__).parent.parent.parent / "_shared"
if str(_shared_path) not in sys.path:
    sys.path.insert(0, str(_shared_path))

# 从 _shared 导入所有内容（使用 import 语句避免循环导入）
import importlib.util
spec = importlib.util.spec_from_file_location("_shared_tushare", _shared_path / "tushare_client.py")
_shared_module = importlib.util.module_from_spec(spec)
sys.modules["_shared_tushare"] = _shared_module
spec.loader.exec_module(_shared_module)

TushareClient = _shared_module.TushareClient
create_client = _shared_module.create_client

__all__ = ['TushareClient', 'create_client']


if __name__ == "__main__":
    # 测试代码
    print("Tushare Client Test (via compatibility layer)")
    print("-" * 50)
    
    try:
        client = create_client()
        print(f"客户端初始化成功！")
        print(f"Token: {client.token[:10]}...")
    except Exception as e:
        print(f"测试失败: {e}")
