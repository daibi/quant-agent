#!/usr/bin/env python3
"""
通达信竞价监控简化版
- 5秒采集一次
- 记录买一卖一价格
- 仅收集数据，不计算信号
"""

import os
import sys
import time
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Optional

import pandas as pd

# 添加通达信路径
sys.path.insert(0, r'E:\tdx_test\PYPlugins\user')
from tqcenter import tq


class SimpleAuctionMonitor:
    """简化版竞价监控器"""
    
    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            project_root = Path(__file__).parent.parent.parent.parent
            db_path = project_root / "data" / "auction_simple.db"
        
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.stock_pool: List[str] = []
        self._init_db()
        print(f"[SimpleAuctionMonitor] 初始化完成，数据库: {self.db_path}")
    
    def _init_db(self):
        """初始化数据库"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS auction_data (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts_code TEXT NOT NULL,
                    name TEXT,
                    trade_date TEXT NOT NULL,
                    trade_time TEXT NOT NULL,
                    open REAL,
                    now REAL,
                    pre_close REAL,
                    high_open_pct REAL,
                    volume INTEGER,
                    amount REAL,
                    bid1 REAL, ask1 REAL,
                    bid_vol1 INTEGER, ask_vol1 INTEGER,
                    bid_vol2 INTEGER, ask_vol2 INTEGER,
                    bid_vol3 INTEGER, ask_vol3 INTEGER,
                    total_bid_vol INTEGER,
                    total_ask_vol INTEGER,
                    buy_sell_ratio REAL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            cursor.execute('''
                CREATE INDEX IF NOT EXISTS idx_auction_ts_date 
                ON auction_data(ts_code, trade_date)
            ''')
            conn.commit()
    
    def init_tdx(self) -> bool:
        """初始化通达信"""
        try:
            tq.initialize(__file__)
            print("[SimpleAuctionMonitor] 通达信连接成功")
            return True
        except Exception as e:
            print(f"[SimpleAuctionMonitor] 连接失败: {e}")
            return False
    
    def set_stocks(self, stocks: List[str]):
        """设置股票池"""
        formatted = []
        for s in stocks:
            s = s.strip()
            if '.' not in s:
                s = f"{s}.SH" if s.startswith('6') else f"{s}.SZ"
            formatted.append(s)
        self.stock_pool = formatted
        print(f"[SimpleAuctionMonitor] 股票池: {len(self.stock_pool)} 只")
    
    def collect(self) -> pd.DataFrame:
        """采集一次数据"""
        if not self.stock_pool:
            return pd.DataFrame()
        
        current_time = datetime.now().strftime('%H:%M:%S')
        current_date = datetime.now().strftime('%Y%m%d')
        
        print(f"[{current_time}] 采集 {len(self.stock_pool)} 只股票...", end=' ')
        
        # 使用批量接口
        df = tq.get_auction_data(self.stock_pool, max_workers=10)
        
        if df.empty:
            print("无数据")
            return df
        
        # 添加时间字段
        df['trade_date'] = current_date
        df['trade_time'] = current_time
        
        # 保存到数据库
        with sqlite3.connect(self.db_path) as conn:
            cols = ['ts_code', 'name', 'trade_date', 'trade_time', 
                   'open', 'now', 'pre_close', 'high_open_pct',
                   'volume', 'amount', 'bid1', 'ask1',
                   'bid_vol1', 'ask_vol1', 'bid_vol2', 'ask_vol2',
                   'bid_vol3', 'ask_vol3',
                   'total_bid_vol', 'total_ask_vol', 'buy_sell_ratio']
            available = [c for c in cols if c in df.columns]
            df[available].to_sql('auction_data', conn, if_exists='append', index=False)
        
        print(f"OK ({len(df)}只)")
        return df
    
    def display_summary(self, df: pd.DataFrame):
        """显示数据摘要"""
        if df.empty:
            return
        
        print("\n【买/卖比TOP10】")
        top10 = df.nlargest(10, 'buy_sell_ratio')
        display = top10[['ts_code', 'name', 'now', 'high_open_pct', 
                        'bid1', 'ask1', 'bid_vol1', 'ask_vol1', 'buy_sell_ratio']]
        print(display.to_string(index=False))
        
        print("\n【高开TOP5】")
        top5 = df.nlargest(5, 'high_open_pct')
        display2 = top5[['ts_code', 'name', 'now', 'high_open_pct', 
                        'bid_vol1', 'ask_vol1', 'buy_sell_ratio']]
        print(display2.to_string(index=False))
        print()
    
    def monitor(self, duration_minutes: int = 10):
        """启动监控"""
        if not self.init_tdx():
            return
        
        print(f"\n{'='*60}")
        print("竞价监控启动 (5秒/次)")
        print(f"股票: {len(self.stock_pool)} 只")
        print(f"{'='*60}\n")
        
        end_time = datetime.now() + timedelta(minutes=duration_minutes)
        count = 0
        
        try:
            while datetime.now() < end_time:
                now = datetime.now()
                
                # 只在竞价时段采集
                if now.hour == 9 and 15 <= now.minute <= 25:
                    df = self.collect()
                    if not df.empty:
                        self.display_summary(df)
                        count += 1
                    time.sleep(5)
                elif now.hour < 9 or (now.hour == 9 and now.minute < 15):
                    wait = (9 - now.hour) * 3600 + (15 - now.minute) * 60 - now.second
                    print(f"等待竞价开始，还有 {wait} 秒...")
                    time.sleep(min(wait, 10))
                else:
                    print("竞价结束")
                    break
                    
        except KeyboardInterrupt:
            print("\n用户中断")
        
        print(f"\n监控结束，共采集 {count} 次")


def load_dragon_pool() -> List[str]:
    """加载龙头股池"""
    try:
        db_path = Path(__file__).parent.parent.parent.parent / "data" / "auction_monitor.db"
        conn = sqlite3.connect(db_path)
        today = datetime.now().strftime('%Y%m%d')
        query = f"SELECT ts_code FROM dragon_pool WHERE pool_date = '{today}'"
        df = pd.read_sql_query(query, conn)
        conn.close()
        if not df.empty:
            print(f"[INFO] 加载龙头股池: {len(df)} 只")
            return df['ts_code'].tolist()
    except Exception as e:
        print(f"[WARN] 加载失败: {e}")
    return []


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--pool', action='store_true', help='使用龙头股池')
    parser.add_argument('--duration', type=int, default=10, help='监控时长(分钟)')
    args = parser.parse_args()
    
    monitor = SimpleAuctionMonitor()
    
    if args.pool:
        stocks = load_dragon_pool()
        if stocks:
            monitor.set_stocks(stocks)
        else:
            print("龙头股池为空，使用默认测试股票")
            monitor.set_stocks(['000001.SZ', '600000.SH', '002830.SZ'])
    else:
        monitor.set_stocks(['000001.SZ', '600000.SH', '002830.SZ', '603618.SH'])
    
    monitor.monitor(duration_minutes=args.duration)


if __name__ == '__main__':
    main()
