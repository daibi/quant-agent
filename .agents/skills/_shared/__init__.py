#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Shared utilities for .agents/skills

This module provides shared functionality across all skills in the .agents/skills directory.
Import from here to avoid code duplication.

Example:
    from _shared import TushareClient, get_project_root
"""

from .tushare_client import TushareClient, create_client
from .utils import get_project_root, load_env_file

__all__ = [
    'TushareClient',
    'create_client', 
    'get_project_root',
    'load_env_file',
]
