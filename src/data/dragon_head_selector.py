#!/usr/bin/env python3
"""
龙头战法选股器

选股逻辑（按优先级排序）：
1. 【核心龙头】昨日连板股（2板及以上）
2. 【潜力龙头】昨日首板股（1板，非一字板）
3. 【趋势龙头】近5日涨幅TOP，且今日强势
4. 【人气龙头】同花顺热榜TOP
5. 【炸板反包】昨日炸板但今日竞价强势
6. 【板块龙头】各热点板块涨幅第一

使用：
    from data.dragon_head_selector import DragonHeadSelector
    
    selector = DragonHeadSelector()
    pool = selector.select_dragon_pool(trade_date='20260205')
    print(f"今日龙头股票池: {len(pool)} 只")
"""

import os
import sys
import sqlite3
import pandas as pd
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Optional, Set, Tuple
import tushare as ts


class DragonHeadDataStore:
    """龙头股数据存储"""
    
    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            project_root = Path(__file__).parent.parent.parent
            db_path = project_root / "data" / "auction_monitor.db"
        
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_database()
    
    def _init_database(self):
        """初始化表结构"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # 龙头股池表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS dragon_pool (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    pool_date TEXT NOT NULL,
                    ts_code TEXT NOT NULL,
                    ts_name TEXT,
                    dragon_type TEXT,      -- 龙头类型: 连板/首板/趋势/热榜/炸板反包/板块龙
                    priority INTEGER,      -- 优先级(1-10, 数字越小越优先)
                    limit_times INTEGER, -- 连板天数
                    hot_value REAL,        -- 热度值
                    concept TEXT,          -- 所属概念
                    select_reason TEXT,    -- 选股理由
                    is_monitor INTEGER DEFAULT 1,  -- 是否监控
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(pool_date, ts_code, dragon_type)
                )
            ''')
            
            # 连板梯队表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS limit_up_stats (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    trade_date TEXT NOT NULL,
                    ts_code TEXT NOT NULL,
                    ts_name TEXT,
                    limit_times INTEGER,  -- 连板天数
                    is_continous INTEGER,   -- 是否连续涨停
                    first_limit_time TEXT,  -- 首次涨停时间
                    last_limit_time TEXT,   -- 最后涨停时间
                    open_times INTEGER,     -- 开板次数
                    limit_up_type TEXT,     -- 涨停类型: T字板/一字板/实体板
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(trade_date, ts_code)
                )
            ''')
            
            conn.commit()
    
    def save_dragon_pool(self, pool_date: str, stocks: List[Dict]):
        """保存龙头股池"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # 先清空今日已有的数据
            cursor.execute('DELETE FROM dragon_pool WHERE pool_date = ?', (pool_date,))
            
            for stock in stocks:
                cursor.execute('''
                    INSERT INTO dragon_pool 
                    (pool_date, ts_code, ts_name, dragon_type, priority, 
                     limit_times, hot_value, concept, select_reason)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    pool_date,
                    stock.get('ts_code'),
                    stock.get('ts_name'),
                    stock.get('dragon_type'),
                    stock.get('priority', 99),
                    stock.get('limit_times', 0),
                    stock.get('hot_value', 0),
                    stock.get('concept', ''),
                    stock.get('select_reason', '')
                ))
            
            conn.commit()
    
    def get_dragon_pool(self, pool_date: str) -> pd.DataFrame:
        """获取龙头股池"""
        with sqlite3.connect(self.db_path) as conn:
            query = '''
                SELECT DISTINCT ts_code, ts_name, dragon_type, priority, 
                                limit_times, hot_value, concept, select_reason
                FROM dragon_pool
                WHERE pool_date = ? AND is_monitor = 1
                ORDER BY priority ASC, hot_value DESC
            '''
            return pd.read_sql_query(query, conn, params=(pool_date,))
    
    def save_limit_up_stats(self, trade_date: str, stocks: List[Dict]):
        """保存涨停统计数据"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            for stock in stocks:
                cursor.execute('''
                    INSERT OR REPLACE INTO limit_up_stats
                    (trade_date, ts_code, ts_name, limit_times, is_continous,
                     first_limit_time, last_limit_time, open_times, limit_up_type)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    trade_date,
                    stock.get('ts_code'),
                    stock.get('ts_name'),
                    stock.get('limit_times'),
                    stock.get('is_continous', 1),
                    stock.get('first_time'),
                    stock.get('last_time'),
                    stock.get('open_times', 0),
                    stock.get('limit_type', '实体板')
                ))
            
            conn.commit()


class DragonHeadSelector:
    """龙头战法选股器"""
    
    def __init__(self, token: Optional[str] = None):
        """初始化"""
        self.token = token or os.getenv('TUSHARE_TOKEN')
        if not self.token:
            raise ValueError("请提供 Tushare Token！")
        
        ts.set_token(self.token)
        self.pro = ts.pro_api()
        self.data_store = DragonHeadDataStore()
        
        # 初始化交易日历管理器
        try:
            from data.trade_calendar import TradeCalendarManager
            self.cal_manager = TradeCalendarManager(tushare_pro=self.pro)
        except Exception as e:
            print(f"[DragonHeadSelector] 交易日历初始化失败: {e}")
            self.cal_manager = None
        
        print("[DragonHeadSelector] 初始化完成")
    
    def get_previous_trading_day(self, trade_date: str) -> str:
        """获取前一个交易日（使用交易日历）"""
        if self.cal_manager:
            try:
                return self.cal_manager.get_previous_trading_day(trade_date)
            except Exception as e:
                print(f"  获取前一交易日失败: {e}, 使用日历日")
        
        # 降级：使用日历日减1
        return (datetime.strptime(trade_date, '%Y%m%d') - timedelta(days=1)).strftime('%Y%m%d')
    
    def get_limit_up_stocks(self, trade_date: str, use_previous_day: bool = False) -> Tuple[pd.DataFrame, pd.DataFrame]:
        """
        获取涨停数据
        
        Args:
            trade_date: 交易日期
            use_previous_day: 是否使用前一交易日数据（默认使用当日）
        
        Returns:
            (连板股DataFrame, 首板股DataFrame)
        """
        if use_previous_day:
            target_date = self.get_previous_trading_day(trade_date)
            print(f"[DragonHeadSelector] 获取前一交易日({target_date})涨停数据...")
        else:
            target_date = trade_date
            print(f"[DragonHeadSelector] 获取当日({target_date})涨停数据...")
        
        try:
            # 获取涨停榜单
            df_limit = self.pro.limit_list_d(trade_date=target_date, limit_type='U')
            
            if df_limit is None or df_limit.empty:
                print(f"  无涨停数据")
                return pd.DataFrame(), pd.DataFrame()
            
            print(f"  涨停总数: {len(df_limit)} 只")
            
            # 区分连板股和首板股
            # 连板天数 > 1 的是连板股
            lianban = df_limit[df_limit['limit_times'] > 1].copy()
            shouban = df_limit[df_limit['limit_times'] == 1].copy()
            
            # 过滤一字板（可选，视策略而定）
            # shouban = shouban[shouban['limit_up_type'] != '一字板']
            
            print(f"  连板股: {len(lianban)} 只")
            print(f"  首板股: {len(shouban)} 只")
            
            return lianban, shouban
            
        except Exception as e:
            print(f"  获取失败: {e}")
            return pd.DataFrame(), pd.DataFrame()
    
    def get_hot_rank_stocks(self, trade_date: str, top_n: int = 100, use_previous_day: bool = False) -> pd.DataFrame:
        """获取热榜股票"""
        if use_previous_day:
            target_date = self.get_previous_trading_day(trade_date)
        else:
            target_date = trade_date
        
        print(f"[DragonHeadSelector] 获取热榜TOP{top_n} ({target_date})...")
        
        try:
            df_hot = self.pro.ths_hot(trade_date=target_date, market='热股', is_new='N')
            
            if df_hot is None or df_hot.empty:
                print(f"  无热榜数据")
                return pd.DataFrame()
            
            # 去重，取热度最高的记录
            df_hot = df_hot.sort_values('hot', ascending=False)
            df_hot = df_hot.drop_duplicates(subset=['ts_code'], keep='first')
            df_hot = df_hot.head(top_n)
            
            print(f"  热榜股票: {len(df_hot)} 只")
            return df_hot
            
        except Exception as e:
            print(f"  获取失败: {e}")
            return pd.DataFrame()
    
    def get_top_performers(self, trade_date: str, days: int = 5, top_n: int = 50) -> pd.DataFrame:
        """
        获取近期涨幅TOP股票
        
        Args:
            trade_date: 交易日期
            days: 统计天数
            top_n: 取前N名
        """
        end_date = (datetime.strptime(trade_date, '%Y%m%d') - timedelta(days=1)).strftime('%Y%m%d')
        start_date = (datetime.strptime(trade_date, '%Y%m%d') - timedelta(days=days+1)).strftime('%Y%m%d')
        
        print(f"[DragonHeadSelector] 获取近{days}日涨幅TOP{top_n}...")
        
        try:
            # 获取所有股票列表（只取主板和创业板）
            df_basic = self.pro.stock_basic(exchange='', list_status='L')
            stocks = df_basic[df_basic['ts_code'].str.endswith(('.SZ', '.SH'))]['ts_code'].tolist()
            
            # 分批获取日线数据（避免接口限制）
            all_data = []
            batch_size = 100
            
            for i in range(0, len(stocks), batch_size):
                batch = stocks[i:i+batch_size]
                try:
                    df_daily = self.pro.daily(ts_code=','.join(batch), 
                                             start_date=start_date, 
                                             end_date=end_date)
                    if df_daily is not None and not df_daily.empty:
                        all_data.append(df_daily)
                except Exception as e:
                    continue
                
                # 控制频率
                import time
                time.sleep(0.3)
            
            if not all_data:
                print(f"  无数据")
                return pd.DataFrame()
            
            df_all = pd.concat(all_data, ignore_index=True)
            
            # 计算区间涨幅
            df_first = df_all.groupby('ts_code').first().reset_index()
            df_last = df_all.groupby('ts_code').last().reset_index()
            
            df_perf = pd.merge(
                df_first[['ts_code', 'close']].rename(columns={'close': 'start_close'}),
                df_last[['ts_code', 'close']].rename(columns={'close': 'end_close'}),
                on='ts_code'
            )
            df_perf['pct_change'] = (df_perf['end_close'] - df_perf['start_close']) / df_perf['start_close'] * 100
            df_perf = df_perf.sort_values('pct_change', ascending=False).head(top_n)
            
            print(f"  强势股: {len(df_perf)} 只")
            return df_perf
            
        except Exception as e:
            print(f"  获取失败: {e}")
            return pd.DataFrame()
    
    def get_broken_limit_stocks(self, trade_date: str) -> pd.DataFrame:
        """
        获取昨日炸板股票（涨停后开板）
        """
        yesterday = (datetime.strptime(trade_date, '%Y%m%d') - timedelta(days=1)).strftime('%Y%m%d')
        
        print(f"[DragonHeadSelector] 获取昨日炸板股票...")
        
        try:
            # 使用 limit_list 接口，获取开板次数>0的
            df_limit = self.pro.limit_list_d(trade_date=yesterday, limit_type='U')
            
            if df_limit is None or df_limit.empty:
                return pd.DataFrame()
            
            # 开板次数>0 或 涨停类型不是一字板/实体板
            broken = df_limit[df_limit['open_times'] > 0].copy()
            
            print(f"  炸板股: {len(broken)} 只")
            return broken
            
        except Exception as e:
            print(f"  获取失败: {e}")
            return pd.DataFrame()
    
    def select_dragon_pool(self, trade_date: Optional[str] = None, 
                          max_pool_size: int = 200,
                          use_previous_day: bool = False) -> List[Dict]:
        """
        综合选股，生成龙头股池
        
        Args:
            trade_date: 交易日期，默认今天
            max_pool_size: 最大股票池数量
            use_previous_day: 是否使用前一交易日数据（默认使用当日，盘后应设为False使用当日数据）
            
        Returns:
            股票池列表
        """
        if trade_date is None:
            trade_date = datetime.now().strftime('%Y%m%d')
        
        data_source = "前一交易日" if use_previous_day else "当日"
        print(f"\n{'='*60}")
        print(f"龙头战法选股 - {trade_date} (使用{data_source}数据)")
        print(f"{'='*60}\n")
        
        pool = []
        seen_codes: Set[str] = set()
        
        # 1. 连板股（优先级1，最高）
        lianban, shouban = self.get_limit_up_stocks(trade_date, use_previous_day=use_previous_day)
        
        if not lianban.empty:
            print(f"\n>>> 加入连板股（优先级1）<<<")
            for _, row in lianban.iterrows():
                ts_code = row['ts_code']
                if ts_code not in seen_codes:
                    seen_codes.add(ts_code)
                    pool.append({
                        'ts_code': ts_code,
                        'ts_name': row.get('name', ''),
                        'dragon_type': '连板龙头',
                        'priority': 1,
                        'limit_times': row.get('limit_times', 1),
                        'hot_value': 0,
                        'concept': '',
                        'select_reason': f"{row.get('limit_times', 1)}连板"
                    })
            print(f"  已加入: {len(lianban)} 只连板股")
        
        # 2. 首板股（优先级2）
        if not shouban.empty:
            print(f"\n>>> 加入首板股（优先级2）<<<")
            count = 0
            for _, row in shouban.iterrows():
                ts_code = row['ts_code']
                if ts_code not in seen_codes:
                    seen_codes.add(ts_code)
                    pool.append({
                        'ts_code': ts_code,
                        'ts_name': row.get('name', ''),
                        'dragon_type': '首板潜力',
                        'priority': 2,
                        'limit_times': 1,
                        'hot_value': 0,
                        'concept': '',
                        'select_reason': f"首板({row.get('limit_up_type', '')})"
                    })
                    count += 1
            print(f"  已加入: {count} 只首板股")
        
        # 3. 热榜股（优先级3）
        df_hot = self.get_hot_rank_stocks(trade_date, top_n=100, use_previous_day=use_previous_day)
        if not df_hot.empty:
            print(f"\n>>> 加入热榜股（优先级3）<<<")
            count = 0
            for _, row in df_hot.iterrows():
                ts_code = row['ts_code']
                if ts_code not in seen_codes:
                    seen_codes.add(ts_code)
                    
                    # 解析概念
                    concept = row.get('concept', '')
                    try:
                        import json
                        concepts = json.loads(concept) if concept else []
                        concept_str = ','.join(concepts[:3]) if concepts else ''
                    except:
                        concept_str = str(concept)[:30]
                    
                    pool.append({
                        'ts_code': ts_code,
                        'ts_name': row.get('ts_name', ''),
                        'dragon_type': '人气龙头',
                        'priority': 3,
                        'limit_times': 0,
                        'hot_value': row.get('hot', 0),
                        'concept': concept_str,
                        'select_reason': f"热榜排名{row.get('rank', 0)}, 热度{row.get('hot', 0):.0f}"
                    })
                    count += 1
            print(f"  已加入: {count} 只热榜股")
        
        # 4. 近期强势股（优先级4）
        df_perf = self.get_top_performers(trade_date, days=5, top_n=50)
        if not df_perf.empty:
            print(f"\n>>> 加入趋势股（优先级4）<<<")
            count = 0
            for _, row in df_perf.iterrows():
                ts_code = row['ts_code']
                if ts_code not in seen_codes and len(pool) < max_pool_size:
                    seen_codes.add(ts_code)
                    
                    # 获取股票名称
                    try:
                        df_name = self.pro.stock_basic(ts_code=ts_code, fields='name')
                        name = df_name['name'].iloc[0] if not df_name.empty else ''
                    except:
                        name = ''
                    
                    pool.append({
                        'ts_code': ts_code,
                        'ts_name': name,
                        'dragon_type': '趋势龙头',
                        'priority': 4,
                        'limit_times': 0,
                        'hot_value': 0,
                        'concept': '',
                        'select_reason': f"近5日涨幅{row['pct_change']:+.2f}%"
                    })
                    count += 1
                    
                    if len(pool) >= max_pool_size:
                        break
            print(f"  已加入: {count} 只趋势股")
        
        # 保存到数据库
        self.data_store.save_dragon_pool(trade_date, pool)
        
        print(f"\n{'='*60}")
        print(f"选股完成: 共 {len(pool)} 只龙头股")
        print(f"{'='*60}\n")
        
        return pool
    
    def get_monitor_pool(self, trade_date: Optional[str] = None) -> pd.DataFrame:
        """获取今日监控股票池（用于竞价监控）"""
        if trade_date is None:
            trade_date = datetime.now().strftime('%Y%m%d')
        
        return self.data_store.get_dragon_pool(trade_date)


def main():
    """命令行入口"""
    import argparse
    
    parser = argparse.ArgumentParser(description='龙头战法选股')
    parser.add_argument('--date', type=str, 
                        default=datetime.now().strftime('%Y%m%d'),
                        help='交易日期 (YYYYMMDD)')
    parser.add_argument('--max', type=int, default=200,
                        help='最大股票池数量，默认200')
    
    args = parser.parse_args()
    
    selector = DragonHeadSelector()
    pool = selector.select_dragon_pool(args.date, max_pool_size=args.max)
    
    # 显示结果
    if pool:
        print("\n龙头股池（按优先级排序）:")
        print(f"{'优先级':<8} {'类型':<12} {'代码':<12} {'名称':<10} {'理由'}")
        print("-" * 80)
        for stock in pool[:30]:  # 只显示前30
            print(f"{stock['priority']:<8} {stock['dragon_type']:<12} "
                  f"{stock['ts_code']:<12} {stock['ts_name']:<10} {stock['select_reason']}")


if __name__ == '__main__':
    main()
