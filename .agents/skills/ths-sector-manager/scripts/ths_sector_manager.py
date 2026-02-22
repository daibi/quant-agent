#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
同花顺特色指数管理模块

功能：
1. 获取并存储同花顺特色指数列表（ths_index, type='S'）
2. 获取并存储指数成分股（ths_member）
3. 提供查询接口

数据库：SQLite (ths_sectors.db)
- ths_sector_indices: 指数基本信息
- ths_sector_members: 指数成分股
"""

import sys
from pathlib import Path
from datetime import datetime
from typing import List, Optional
import logging

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent.parent.parent.parent
sys.path.insert(0, str(project_root))

import pandas as pd
import sqlite3

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# 加载 .env 文件
from dotenv import load_dotenv
load_dotenv(project_root / '.env')

# 默认数据库路径
DEFAULT_DB_PATH = Path(__file__).parent.parent / 'data' / 'ths_sectors.db'


class ThsSectorManager:
    """同花顺特色指数管理器"""
    
    def __init__(self, db_path: Optional[Path] = None, tushare_pro=None):
        """
        初始化管理器
        
        Args:
            db_path: 数据库路径，默认使用 skill 目录下的 ths_sectors.db
            tushare_pro: Tushare Pro API 实例，为 None 时自动创建
        """
        self.db_path = db_path or DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        
        # 初始化数据库
        self._init_db()
        
        # 初始化 Tushare
        if tushare_pro is None:
            try:
                # 使用 _shared 模块中的 TushareClient
                _shared_path = Path(__file__).parent.parent.parent / "_shared"
                sys.path.insert(0, str(_shared_path))
                from tushare_client import TushareClient
                client = TushareClient()
                self.pro = client.pro
            except Exception as e:
                logger.error(f"Failed to initialize TushareClient: {e}")
                self.pro = None
        else:
            self.pro = tushare_pro
        
        logger.info(f"[ThsSectorManager] Initialized with db: {self.db_path}")
    
    def _init_db(self):
        """初始化数据库表结构"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # 创建指数列表表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS ths_sector_indices (
                    ts_code TEXT PRIMARY KEY,
                    name TEXT,
                    count INTEGER,
                    exchange TEXT,
                    list_date TEXT,
                    type TEXT,
                    update_time TEXT
                )
            ''')
            
            # 创建成分股表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS ths_sector_members (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sector_code TEXT,
                    con_code TEXT,
                    con_name TEXT,
                    update_time TEXT,
                    UNIQUE(sector_code, con_code)
                )
            ''')
            
            # 创建索引
            cursor.execute('''
                CREATE INDEX IF NOT EXISTS idx_members_sector 
                ON ths_sector_members(sector_code)
            ''')
            cursor.execute('''
                CREATE INDEX IF NOT EXISTS idx_members_code 
                ON ths_sector_members(con_code)
            ''')
            
            conn.commit()
        logger.info("[ThsSectorManager] Database initialized")
    
    # 需要监控的板块筛选条件
    # 概念板块: 885xxx, 886xxx (type='N')
    # 行业板块: 881xxx (type='I')
    # 地区板块: 882xxx (type='R')
    # 排除: type='S' 特色指数（用于情绪监控，非选股板块）
    VALID_SECTOR_PREFIXES = ['885', '886', '881', '882']
    
    def _is_valid_sector(self, ts_code: str) -> bool:
        """检查板块代码是否符合监控条件"""
        return any(ts_code.startswith(prefix) for prefix in self.VALID_SECTOR_PREFIXES)
    
    def update_sectors(self) -> int:
        """
        更新指数列表（只保留概念、行业、地区板块）
        
        Returns:
            更新的指数数量
        """
        if self.pro is None:
            logger.error("[ThsSectorManager] Tushare not initialized")
            return 0
        
        try:
            logger.info("[ThsSectorManager] Fetching all sector indices...")
            
            # 获取所有类型的指数
            all_sectors = []
            for sector_type in ['N', 'I', 'R']:
                try:
                    df = self.pro.ths_index(type=sector_type)
                    if df is not None and not df.empty:
                        all_sectors.append(df)
                        logger.info(f"  Fetched type={sector_type}: {len(df)} sectors")
                except Exception as e:
                    logger.warning(f"  Failed to fetch type={sector_type}: {e}")
            
            if not all_sectors:
                logger.warning("[ThsSectorManager] No sectors returned")
                return 0
            
            # 合并所有数据
            df = pd.concat(all_sectors, ignore_index=True)
            
            # 筛选符合条件的板块（885, 886, 881, 882开头）
            df = df[df['ts_code'].apply(self._is_valid_sector)]
            
            # 添加更新时间
            df['update_time'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            
            # 写入数据库
            with sqlite3.connect(self.db_path) as conn:
                df.to_sql('ths_sector_indices', conn, if_exists='replace', index=False)
            
            # 统计
            stats = df.groupby('type').size()
            logger.info(f"[ThsSectorManager] Updated {len(df)} valid sectors")
            logger.info(f"  Stats by type: {stats.to_dict()}")
            
            return len(df)
            
        except Exception as e:
            logger.error(f"[ThsSectorManager] Failed to update sectors: {e}")
            return 0
    
    def update_members(self, sector_code: str) -> int:
        """
        更新指定指数的成分股
        
        Args:
            sector_code: 指数代码
            
        Returns:
            更新的成分股数量
        """
        if self.pro is None:
            logger.error("[ThsSectorManager] Tushare not initialized")
            return 0
        
        try:
            logger.info(f"[ThsSectorManager] Fetching members for {sector_code}...")
            df = self.pro.ths_member(ts_code=sector_code)
            
            if df is None or df.empty:
                logger.warning(f"[ThsSectorManager] No members returned for {sector_code}")
                return 0
            
            # 重命名列以匹配数据库
            df = df.rename(columns={'ts_code': 'sector_code'})
            df['update_time'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            
            # 先删除该指数的旧数据
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    'DELETE FROM ths_sector_members WHERE sector_code = ?',
                    (sector_code,)
                )
                conn.commit()
                
                # 插入新数据
                df.to_sql('ths_sector_members', conn, if_exists='append', index=False)
            
            logger.info(f"[ThsSectorManager] Updated {len(df)} members for {sector_code}")
            return len(df)
            
        except Exception as e:
            logger.error(f"[ThsSectorManager] Failed to update members for {sector_code}: {e}")
            return 0
    
    def update_all_members(self, delay: float = 0.3) -> dict:
        """
        更新所有指数的成分股
        
        Args:
            delay: 每次请求间隔（秒），避免API限流
            
        Returns:
            统计信息字典
        """
        import time
        
        # 获取所有特色指数
        sectors = self.get_sectors()
        if sectors.empty:
            logger.warning("[ThsSectorManager] No sectors found, please update sectors first")
            return {'total': 0, 'success': 0, 'failed': 0}
        
        total = len(sectors)
        success = 0
        failed = 0
        
        logger.info(f"[ThsSectorManager] Updating members for {total} sectors...")
        
        for _, row in sectors.iterrows():
            sector_code = row['ts_code']
            sector_name = row['name']
            
            count = self.update_members(sector_code)
            if count > 0:
                success += 1
            else:
                failed += 1
                logger.warning(f"[ThsSectorManager] Failed to update {sector_code} ({sector_name})")
            
            time.sleep(delay)
        
        result = {'total': total, 'success': success, 'failed': failed}
        logger.info(f"[ThsSectorManager] Update completed: {result}")
        return result
    
    def update_all(self) -> dict:
        """
        更新所有数据（指数列表 + 成分股）
        
        Returns:
            统计信息字典
        """
        logger.info("[ThsSectorManager] Starting full update...")
        
        # 1. 更新指数列表
        sector_count = self.update_sectors()
        
        # 2. 更新成分股
        member_stats = self.update_all_members()
        
        result = {
            'sectors_updated': sector_count,
            'members_stats': member_stats
        }
        
        logger.info(f"[ThsSectorManager] Full update completed: {result}")
        return result
    
    def get_sectors(self, sector_type: str = None) -> pd.DataFrame:
        """
        获取指数列表
        
        Args:
            sector_type: 类型筛选 (N=概念, I=行业, R=地区)，None表示所有
            
        Returns:
            DataFrame
        """
        with sqlite3.connect(self.db_path) as conn:
            if sector_type:
                query = "SELECT * FROM ths_sector_indices WHERE type = ? ORDER BY ts_code"
                df = pd.read_sql_query(query, conn, params=(sector_type,))
            else:
                query = "SELECT * FROM ths_sector_indices ORDER BY ts_code"
                df = pd.read_sql_query(query, conn)
        
        return df
    
    def get_members(self, sector_code: str) -> pd.DataFrame:
        """
        获取指定指数的成分股
        
        Args:
            sector_code: 指数代码
            
        Returns:
            DataFrame
        """
        with sqlite3.connect(self.db_path) as conn:
            query = '''
                SELECT * FROM ths_sector_members 
                WHERE sector_code = ? 
                ORDER BY con_code
            '''
            df = pd.read_sql_query(query, conn, params=(sector_code,))
        
        return df
    
    def get_member_codes(self, sector_code: str) -> List[str]:
        """
        获取成分股代码列表
        
        Args:
            sector_code: 指数代码
            
        Returns:
            代码列表
        """
        df = self.get_members(sector_code)
        if df.empty:
            return []
        return df['con_code'].tolist()
    
    def get_sectors_with_members(self) -> pd.DataFrame:
        """
        获取指数列表，包含实际成分股数量
        
        Returns:
            DataFrame
        """
        with sqlite3.connect(self.db_path) as conn:
            query = '''
                SELECT 
                    i.*,
                    COUNT(m.con_code) as actual_count
                FROM ths_sector_indices i
                LEFT JOIN ths_sector_members m ON i.ts_code = m.sector_code
                GROUP BY i.ts_code
                ORDER BY i.ts_code
            '''
            df = pd.read_sql_query(query, conn)
        
        return df
    
    def get_sector_stats(self) -> dict:
        """
        获取数据统计信息
        
        Returns:
            统计信息字典
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # 指数数量
            cursor.execute("SELECT COUNT(*) FROM ths_sector_indices")
            sector_count = cursor.fetchone()[0]
            
            # 成分股总数（去重）
            cursor.execute('''
                SELECT COUNT(DISTINCT con_code) 
                FROM ths_sector_members
            ''')
            unique_stocks = cursor.fetchone()[0]
            
            # 成分股记录总数
            cursor.execute("SELECT COUNT(*) FROM ths_sector_members")
            member_records = cursor.fetchone()[0]
            
            # 最近更新时间
            cursor.execute('''
                SELECT MAX(update_time) FROM ths_sector_indices
            ''')
            last_update = cursor.fetchone()[0]
        
        return {
            'sector_count': sector_count,
            'unique_stocks': unique_stocks,
            'member_records': member_records,
            'last_update': last_update
        }


def create_manager(db_path=None, tushare_pro=None) -> ThsSectorManager:
    """创建管理器的便捷函数"""
    return ThsSectorManager(db_path, tushare_pro)


if __name__ == "__main__":
    # 测试代码
    print("=" * 60)
    print("ThsSectorManager Test")
    print("=" * 60)
    
    try:
        # 创建管理器
        manager = create_manager()
        
        # 测试更新（可选）
        # result = manager.update_all()
        # print(f"Update result: {result}")
        
        # 获取统计信息
        stats = manager.get_sector_stats()
        print(f"\nStats: {stats}")
        
        # 获取指数列表
        sectors = manager.get_sectors()
        print(f"\nSectors count: {len(sectors)}")
        if not sectors.empty:
            print("\nFirst 5 sectors:")
            print(sectors.head()[['ts_code', 'name', 'count']].to_string(index=False))
        
        print("\nTest completed!")
        
    except Exception as e:
        logger.error(f"Test failed: {e}")
        import traceback
        traceback.print_exc()
