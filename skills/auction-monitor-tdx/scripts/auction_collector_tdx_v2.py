#!/usr/bin/env python3
"""
通达信开盘竞价数据采集器 V2
使用 tqcenter 新增批量接口，大幅提升采集效率

相比 V1 的改进：
1. 使用 get_batch_market_snapshots 批量获取（并发10线程）
2. 使用 get_auction_data 直接获取解析后的 DataFrame
3. 198只股票采集时间从 ~30秒 缩短到 ~5秒

使用方法:
    python auction_collector_tdx_v2.py --pool dragon
    python auction_collector_tdx_v2.py --stocks "000001.SZ,000002.SZ"
"""

import os
import sys
import time
import sqlite3
import argparse
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Optional, Callable

import pandas as pd
import numpy as np

# 添加通达信路径
TDX_DEFAULT_PATHS = [
    r'E:\tdx_test\PYPlugins\user',
    r'C:\new_tdx\PYPlugins\user',
    r'C:\tdx\PYPlugins\user',
    r'D:\tdx\PYPlugins\user',
]

# 尝试导入tqcenter
tq = None
for tdx_path in TDX_DEFAULT_PATHS:
    if os.path.exists(tdx_path):
        if tdx_path not in sys.path:
            sys.path.insert(0, tdx_path)
        try:
            from tqcenter import tq
            print(f"[INFO] 成功加载 tqcenter from: {tdx_path}")
            break
        except ImportError as e:
            continue

if tq is None:
    raise ImportError(
        "无法导入 tqcenter 模块。请确保通达信客户端已正确安装。\n"
        f"尝试过的路径: {TDX_DEFAULT_PATHS}"
    )


class AuctionDataStore:
    """竞价数据存储管理"""
    
    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            # 使用 quant-agent 的数据目录
            project_root = Path(__file__).parent.parent.parent.parent
            db_path = project_root / "data" / "auction_tdx_data.db"
        
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_database()
    
    def _init_database(self):
        """初始化数据库表结构"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS auction_snapshot (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts_code TEXT NOT NULL,
                    name TEXT,
                    trade_date TEXT NOT NULL,
                    trade_time TEXT NOT NULL,
                    open REAL,
                    now REAL,
                    pre_close REAL,
                    high_open_pct REAL,
                    change_pct REAL,
                    volume INTEGER,
                    amount REAL,
                    bid1 REAL, bid_vol1 INTEGER,
                    bid2 REAL, bid_vol2 INTEGER,
                    bid3 REAL, bid_vol3 INTEGER,
                    bid4 REAL, bid_vol4 INTEGER,
                    bid5 REAL, bid_vol5 INTEGER,
                    ask1 REAL, ask_vol1 INTEGER,
                    ask2 REAL, ask_vol2 INTEGER,
                    ask3 REAL, ask_vol3 INTEGER,
                    ask4 REAL, ask_vol4 INTEGER,
                    ask5 REAL, ask_vol5 INTEGER,
                    total_bid_vol INTEGER,
                    total_ask_vol INTEGER,
                    buy_sell_ratio REAL,
                    order_imbalance REAL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # 竞价指标汇总表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS auction_summary (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts_code TEXT NOT NULL,
                    name TEXT,
                    trade_date TEXT NOT NULL,
                    trade_time TEXT NOT NULL,
                    open REAL,
                    high_open_pct REAL,
                    auction_amount REAL,
                    bid_ask_ratio REAL,
                    buy_sell_ratio REAL,
                    signal_score INTEGER,
                    signal_level TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # 龙头战法信号表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS dragon_signals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts_code TEXT NOT NULL,
                    name TEXT,
                    trade_date TEXT NOT NULL,
                    signal_time TEXT NOT NULL,
                    signal_type TEXT,
                    priority INTEGER,
                    high_open_pct REAL,
                    buy_sell_ratio REAL,
                    amount REAL,
                    reason TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # 创建索引
            cursor.execute('''
                CREATE INDEX IF NOT EXISTS idx_snapshot_ts_date 
                ON auction_snapshot(ts_code, trade_date)
            ''')
            cursor.execute('''
                CREATE INDEX IF NOT EXISTS idx_summary_ts_date 
                ON auction_summary(ts_code, trade_date)
            ''')
            cursor.execute('''
                CREATE INDEX IF NOT EXISTS idx_dragon_time
                ON dragon_signals(trade_date, signal_time)
            ''')
            
            conn.commit()
    
    def save_auction_df(self, df: pd.DataFrame, trade_date: str, trade_time: str):
        """保存竞价DataFrame到数据库"""
        if df.empty:
            return
        
        # 添加时间字段
        df_copy = df.copy()
        df_copy['trade_date'] = trade_date
        df_copy['trade_time'] = trade_time
        
        with sqlite3.connect(self.db_path) as conn:
            # 保存到 auction_snapshot
            snapshot_cols = ['ts_code', 'name', 'trade_date', 'trade_time', 
                           'open', 'now', 'pre_close', 'high_open_pct', 'change_pct',
                           'volume', 'amount',
                           'bid1', 'bid_vol1', 'bid2', 'bid_vol2', 'bid3', 'bid_vol3', 'bid4', 'bid_vol4', 'bid5', 'bid_vol5',
                           'ask1', 'ask_vol1', 'ask2', 'ask_vol2', 'ask3', 'ask_vol3', 'ask4', 'ask_vol4', 'ask5', 'ask_vol5',
                           'total_bid_vol', 'total_ask_vol', 
                           'buy_sell_ratio', 'order_imbalance']
            
            # 只保留存在的列
            cols_to_save = [c for c in snapshot_cols if c in df_copy.columns]
            if cols_to_save:
                df_copy[cols_to_save].to_sql('auction_snapshot', conn, 
                                              if_exists='append', index=False)
    
    def save_signals(self, signals: List[Dict]):
        """保存龙头战法信号"""
        if not signals:
            return
        
        df = pd.DataFrame(signals)
        with sqlite3.connect(self.db_path) as conn:
            df.to_sql('dragon_signals', conn, if_exists='append', index=False)


class AuctionCollectorTdxV2:
    """通达信开盘竞价数据采集器 V2（批量优化版）"""
    
    def __init__(self, tdx_path: Optional[str] = None, db_path: Optional[str] = None):
        global tq
        if tq is None:
            raise RuntimeError("tqcenter未正确加载")
        
        self.data_store = AuctionDataStore(db_path)
        self.stock_pool: List[str] = []
        self.pool_type: str = 'custom'
        self.is_running = False
        self.collected_count = 0
        
        print("[AuctionCollectorTdxV2] 初始化完成")
    
    def initialize_tdx(self) -> bool:
        """初始化通达信连接"""
        try:
            tq.initialize(__file__)
            print("[AuctionCollectorTdxV2] 通达信连接成功")
            return True
        except Exception as e:
            print(f"[AuctionCollectorTdxV2] 通达信连接失败: {e}")
            return False
    
    def set_stock_pool(self, stocks: List[str], pool_type: str = 'custom'):
        """设置监控股票池"""
        formatted_stocks = []
        for s in stocks:
            s = s.strip()
            if '.' not in s:
                if s.startswith('6'):
                    s = f"{s}.SH"
                else:
                    s = f"{s}.SZ"
            formatted_stocks.append(s)
        
        self.stock_pool = formatted_stocks
        self.pool_type = pool_type
        print(f"[AuctionCollectorTdxV2] 股票池设置: {len(self.stock_pool)} 只 ({pool_type})")
    
    def get_tdx_sector_stocks(self, sector_name: str) -> List[str]:
        """获取通达信板块成分股"""
        try:
            stocks = tq.get_stock_list_in_sector(sector_name)
            print(f"[AuctionCollectorTdxV2] 板块 '{sector_name}' 包含 {len(stocks)} 只股票")
            return stocks
        except Exception as e:
            print(f"[AuctionCollectorTdxV2] 获取板块失败: {e}")
            return []
    
    def fetch_all_auction_data(self) -> pd.DataFrame:
        """
        批量获取所有股票的竞价数据（使用V2批量接口）
        
        Returns:
            pd.DataFrame: 竞价数据
        """
        if not self.stock_pool:
            return pd.DataFrame()
        
        print(f"开始批量采集 {len(self.stock_pool)} 只股票...")
        start_time = time.time()
        
        # 使用新的批量接口
        df = tq.get_auction_data(self.stock_pool, max_workers=10)
        
        elapsed = time.time() - start_time
        print(f"采集完成: {len(df)} 只股票, 耗时 {elapsed:.2f} 秒")
        
        return df
    
    def calculate_dragon_signals(self, df: pd.DataFrame) -> List[Dict]:
        """
        计算龙头战法信号
        
        信号类型：
        - 连板龙头: 高开 5-9%, 买/卖比 > 3, 金额 > 2000万
        - 首板突破: 高开 3-7%, 买/卖比 > 2, 金额 > 1000万
        - 强势反包: 高开 > 3%, 买/卖比 > 5
        """
        if df.empty:
            return []
        
        signals = []
        current_time = datetime.now().strftime('%H:%M:%S')
        current_date = datetime.now().strftime('%Y%m%d')
        
        for _, row in df.iterrows():
            ts_code = row['ts_code']
            name = row['name']
            ho_pct = row.get('high_open_pct', 0)
            bs_ratio = row.get('buy_sell_ratio', 0)
            amount = row.get('amount', 0)  # 万元
            
            signal_score = 0
            reasons = []
            
            # 高开评分
            if 5 <= ho_pct <= 9:
                signal_score += 40
                reasons.append(f"高开{ho_pct:.1f}%")
            elif 3 <= ho_pct < 5:
                signal_score += 25
                reasons.append(f"高开{ho_pct:.1f}%")
            
            # 买/卖比评分
            if bs_ratio >= 5:
                signal_score += 35
                reasons.append(f"买/卖比{bs_ratio:.1f}")
            elif bs_ratio >= 3:
                signal_score += 25
                reasons.append(f"买/卖比{bs_ratio:.1f}")
            elif bs_ratio >= 2:
                signal_score += 15
            
            # 金额评分
            if amount >= 5000:
                signal_score += 25
                reasons.append(f"金额{amount:.0f}万")
            elif amount >= 2000:
                signal_score += 15
                reasons.append(f"金额{amount:.0f}万")
            elif amount >= 1000:
                signal_score += 10
            
            # 信号级别
            if signal_score >= 70:
                level = 'strong'
            elif signal_score >= 50:
                level = 'medium'
            elif signal_score >= 30:
                level = 'weak'
            else:
                continue  # 不够强的不记录
            
            signals.append({
                'ts_code': ts_code,
                'name': name,
                'trade_date': current_date,
                'signal_time': current_time,
                'signal_type': 'dragon_head',
                'priority': signal_score,
                'high_open_pct': ho_pct,
                'buy_sell_ratio': bs_ratio,
                'amount': amount,
                'reason': ' | '.join(reasons)
            })
        
        # 按优先级排序
        signals.sort(key=lambda x: x['priority'], reverse=True)
        return signals
    
    def collect_once(self) -> Dict:
        """执行一次数据采集（纯数据收集，无信号计算）"""
        start_time = time.time()
        current_time = datetime.now().strftime('%H:%M:%S')
        current_date = datetime.now().strftime('%Y%m%d')
        
        print(f"\n[{current_time}] 采集 {len(self.stock_pool)} 只股票...")
        
        # 批量获取竞价数据
        df = self.fetch_all_auction_data()
        if df.empty:
            return {'success': False, 'count': 0}
        
        # 保存原始数据
        self.data_store.save_auction_df(df, current_date, current_time)
        
        # 显示实时涨跌幅TOP10（重点关注的活跃股）
        print(f"\n【实时涨跌幅TOP10】当前价格变动:")
        top10_change = df.nlargest(10, 'change_pct')
        for _, row in top10_change.iterrows():
            change_symbol = "+" if row['change_pct'] > 0 else ""
            print(f"  {row['ts_code']} {row['name']}: "
                  f"当前{row['now']:.2f} 昨收{row['pre_close']:.2f} "
                  f"{change_symbol}{row['change_pct']:.2f}% "
                  f"买/卖比{row['buy_sell_ratio']:.2f}")
        
        # 显示5档买卖盘详情（前5只股票）
        print(f"\n【5档买卖盘详情】前5只股票:")
        for _, row in df.head(5).iterrows():
            change_symbol = "+" if row['change_pct'] > 0 else ""
            print(f"\n  {row['ts_code']} {row['name']} | "
                  f"当前{row['now']:.2f} {change_symbol}{row['change_pct']:.2f}% | "
                  f"买/卖比{row['buy_sell_ratio']:.2f}")
            print(f"    买盘: {row['bid1']:.2f}({row['bid_vol1']}) | "
                  f"{row['bid2']:.2f}({row['bid_vol2']}) | "
                  f"{row['bid3']:.2f}({row['bid_vol3']}) | "
                  f"{row['bid4']:.2f}({row['bid_vol4']}) | "
                  f"{row['bid5']:.2f}({row['bid_vol5']})")
            print(f"    卖盘: {row['ask1']:.2f}({row['ask_vol1']}) | "
                  f"{row['ask2']:.2f}({row['ask_vol2']}) | "
                  f"{row['ask3']:.2f}({row['ask_vol3']}) | "
                  f"{row['ask4']:.2f}({row['ask_vol4']}) | "
                  f"{row['ask5']:.2f}({row['ask_vol5']})")
        
        # 显示买/卖比异常高的股票（可能有大单）
        high_ratio = df[df['buy_sell_ratio'] > 5]
        if not high_ratio.empty:
            print(f"\n【注意】买/卖比>5的股票（买盘强势）:")
            for _, row in high_ratio.head(5).iterrows():
                change_symbol = "+" if row['change_pct'] > 0 else ""
                print(f"  {row['ts_code']} {row['name']}: "
                      f"买/卖比{row['buy_sell_ratio']:.2f} "
                      f"{change_symbol}{row['change_pct']:.2f}% "
                      f"买1量{row['bid_vol1']} 卖1量{row['ask_vol1']}")
        
        elapsed = time.time() - start_time
        print(f"[{current_time}] 完成: {len(df)}只, 耗时{elapsed:.1f}s")
        
        self.collected_count += 1
        
        return {
            'success': True,
            'count': len(df),
            'elapsed': elapsed,
            'df': df
        }
    
    def start_monitoring(self, duration_minutes: int = 10, interval_seconds: int = 5):
        """启动持续监控"""
        if not self.initialize_tdx():
            return
        
        if not self.stock_pool:
            print("[AuctionCollectorTdxV2] 股票池为空")
            return
        
        self.is_running = True
        end_time = datetime.now() + timedelta(minutes=duration_minutes)
        
        print(f"\n{'='*60}")
        print("通达信竞价监控 V2 启动")
        print(f"股票池: {len(self.stock_pool)} 只 ({self.pool_type})")
        print(f"采集间隔: {interval_seconds} 秒")
        print(f"预计结束: {end_time.strftime('%H:%M:%S')}")
        print(f"{'='*60}\n")
        
        try:
            while self.is_running and datetime.now() < end_time:
                current_time = datetime.now()
                
                # 只在竞价时段采集
                if current_time.hour == 9 and 15 <= current_time.minute <= 25:
                    self.collect_once()
                elif current_time.hour < 9 or (current_time.hour == 9 and current_time.minute < 15):
                    wait_seconds = (9 - current_time.hour) * 3600 + (15 - current_time.minute) * 60 - current_time.second
                    if wait_seconds > 0:
                        print(f"等待竞价开始，还有 {wait_seconds} 秒...")
                        time.sleep(min(wait_seconds, 60))
                        continue
                else:
                    print("竞价已结束，停止监控")
                    break
                
                if self.is_running and datetime.now() < end_time:
                    time.sleep(interval_seconds)
                    
        except KeyboardInterrupt:
            print("\n用户中断")
        finally:
            self.is_running = False
            print(f"\n监控结束，共采集 {self.collected_count} 次")


def load_dragon_pool() -> List[str]:
    """从 quant-agent 数据库加载今日龙头股池"""
    try:
        project_root = Path(__file__).parent.parent.parent.parent
        db_path = project_root / "data" / "auction_monitor.db"
        
        if not db_path.exists():
            print(f"[WARN] 数据库不存在: {db_path}")
            return []
        
        import sqlite3
        conn = sqlite3.connect(db_path)
        
        # 获取今日日期
        today = datetime.now().strftime('%Y%m%d')
        
        # 查询今日龙头池
        query = f"""
            SELECT ts_code FROM dragon_pool 
            WHERE pool_date = '{today}'
            ORDER BY priority ASC, limit_times DESC
        """
        
        df = pd.read_sql_query(query, conn)
        conn.close()
        
        if not df.empty:
            stocks = df['ts_code'].tolist()
            print(f"[INFO] 从数据库加载龙头股池: {len(stocks)} 只")
            return stocks
        else:
            print(f"[WARN] 今日({today})暂无龙头股池数据")
            return []
            
    except Exception as e:
        print(f"[WARN] 加载龙头股池失败: {e}")
        return []


def main():
    """命令行入口"""
    parser = argparse.ArgumentParser(description='通达信开盘竞价数据采集器 V2')
    parser.add_argument('--pool', choices=['dragon', 'limit_up', 'all_a'],
                        help='股票池类型: dragon=龙头股池(从数据库加载)')
    parser.add_argument('--sector', type=str,
                        help='通达信板块名称')
    parser.add_argument('--stocks', type=str,
                        help='指定股票代码，逗号分隔')
    parser.add_argument('--duration', type=int, default=10,
                        help='监控时长（分钟）')
    parser.add_argument('--interval', type=int, default=30,
                        help='采集间隔（秒）')
    
    args = parser.parse_args()
    
    # 创建采集器
    collector = AuctionCollectorTdxV2()
    
    # 设置股票池
    if args.stocks:
        stocks = [s.strip() for s in args.stocks.split(',')]
        collector.set_stock_pool(stocks, 'custom')
    elif args.sector:
        if not collector.initialize_tdx():
            return
        stocks = collector.get_tdx_sector_stocks(args.sector)
        collector.set_stock_pool(stocks, args.sector)
    elif args.pool == 'dragon':
        # 从数据库加载龙头股池
        stocks = load_dragon_pool()
        if stocks:
            collector.set_stock_pool(stocks, 'dragon_head')
        else:
            print("无法加载龙头股池，使用默认测试股票")
            collector.set_stock_pool(['000001.SZ', '600000.SH'], 'default')
    elif args.pool == 'all_a':
        if not collector.initialize_tdx():
            return
        stocks = tq.get_stock_list('5')
        collector.set_stock_pool(stocks[:200], 'all_a')  # 限制200只
    else:
        # 默认使用测试股票
        collector.set_stock_pool(['000001.SZ', '600000.SH', '000858.SZ', '600519.SH'], 'default')
    
    # 启动监控
    collector.start_monitoring(
        duration_minutes=args.duration,
        interval_seconds=args.interval
    )


if __name__ == '__main__':
    main()
