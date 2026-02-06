#!/usr/bin/env python3
"""
通达信开盘竞价数据采集器

功能：
1. 通过通达信PYPlugins API获取实时行情
2. 支持市场快照和实时订阅两种模式
3. 数据持久化到SQLite

前置条件：
- 通达信客户端已启动并登录
- 账号有TQ策略权限

使用示例：
    python auction_collector_tdx.py --pool limit_up
    python auction_collector_tdx.py --stocks "000001.SZ,000002.SZ"
    python auction_collector_tdx.py --sector "通达信88"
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

# 添加通达信路径（根据实际安装路径调整）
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
        "无法导入 tqcenter 模块。请确保：\n"
        "1. 通达信客户端已正确安装\n"
        "2. 指定正确的PYPlugins路径\n"
        f"尝试过的路径: {TDX_DEFAULT_PATHS}"
    )


class AuctionDataStore:
    """竞价数据存储管理"""
    
    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            project_root = Path(__file__).parent.parent.parent.parent
            db_path = project_root / "data" / "auction_tdx_data.db"
        
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_database()
    
    def _init_database(self):
        """初始化数据库表结构"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # 市场快照数据表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS auction_snapshot (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts_code TEXT NOT NULL,
                    name TEXT,
                    trade_date TEXT NOT NULL,
                    trade_time TEXT NOT NULL,
                    open REAL,
                    high REAL,
                    low REAL,
                    close REAL,
                    pre_close REAL,
                    volume INTEGER,
                    amount REAL,
                    bid1 REAL, ask1 REAL,
                    bid_vol1 INTEGER, ask_vol1 INTEGER,
                    bid2 REAL, ask2 REAL,
                    bid_vol2 INTEGER, ask_vol2 INTEGER,
                    bid3 REAL, ask3 REAL,
                    bid_vol3 INTEGER, ask_vol3 INTEGER,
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
                    current_price REAL,
                    auction_amount REAL,
                    bid_ask_ratio REAL,
                    price_drift REAL,
                    volume_ratio REAL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # 异常提醒记录表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS auction_alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts_code TEXT NOT NULL,
                    name TEXT,
                    trade_date TEXT NOT NULL,
                    alert_time TEXT NOT NULL,
                    alert_type TEXT NOT NULL,
                    alert_msg TEXT,
                    metrics TEXT,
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
            
            conn.commit()
    
    def save_snapshot(self, data: Dict, trade_date: str, trade_time: str):
        """保存市场快照数据"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO auction_snapshot 
                (ts_code, name, trade_date, trade_time, open, high, low, close, pre_close,
                 volume, amount, bid1, ask1, bid_vol1, ask_vol1,
                 bid2, ask2, bid_vol2, ask_vol2,
                 bid3, ask3, bid_vol3, ask_vol3)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                data.get('ts_code'), data.get('name'), trade_date, trade_time,
                data.get('open'), data.get('high'), data.get('low'),
                data.get('close'), data.get('pre_close'),
                data.get('volume'), data.get('amount'),
                data.get('bid1'), data.get('ask1'),
                data.get('bid_vol1'), data.get('ask_vol1'),
                data.get('bid2'), data.get('ask2'),
                data.get('bid_vol2'), data.get('ask_vol2'),
                data.get('bid3'), data.get('ask3'),
                data.get('bid_vol3'), data.get('ask_vol3')
            ))
            conn.commit()
    
    def save_summary(self, summaries: List[Dict]):
        """保存汇总数据"""
        if not summaries:
            return
        
        df = pd.DataFrame(summaries)
        with sqlite3.connect(self.db_path) as conn:
            df.to_sql('auction_summary', conn, if_exists='append', index=False)
    
    def save_alert(self, alert: Dict):
        """保存异常提醒"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO auction_alerts 
                (ts_code, name, trade_date, alert_time, alert_type, alert_msg, metrics)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (
                alert.get('ts_code'), alert.get('name'), alert.get('trade_date'),
                alert.get('alert_time'), alert.get('alert_type'),
                alert.get('alert_msg'), json.dumps(alert.get('metrics', {}))
            ))
            conn.commit()


class AuctionCollectorTdx:
    """通达信开盘竞价数据采集器"""
    
    def __init__(self, tdx_path: Optional[str] = None, db_path: Optional[str] = None):
        """
        初始化采集器
        
        Args:
            tdx_path: 通达信PYPlugins路径，默认自动查找
            db_path: 数据库路径
        """
        # 确保tq可用
        global tq
        if tq is None:
            raise RuntimeError("tqcenter未正确加载")
        
        # 初始化数据存储
        self.data_store = AuctionDataStore(db_path)
        
        # 股票池
        self.stock_pool: List[str] = []
        self.pool_type: str = 'custom'
        
        # 事件回调
        self.event_handlers: Dict[str, List[Callable]] = {
            'data_collected': [],
            'alert_triggered': [],
            'monitoring_started': [],
            'monitoring_stopped': []
        }
        
        # 运行状态
        self.is_running = False
        self.collected_count = 0
        
        print("[AuctionCollectorTdx] 初始化完成")
    
    def initialize_tdx(self) -> bool:
        """
        初始化通达信连接
        
        Returns:
            是否成功
        """
        try:
            tq.initialize(__file__)
            print("[AuctionCollectorTdx] 通达信连接成功")
            return True
        except Exception as e:
            print(f"[AuctionCollectorTdx] 通达信连接失败: {e}")
            print("请确保：")
            print("  1. 通达信客户端已启动")
            print("  2. 已登录账号")
            print("  3. 账号有TQ策略权限")
            return False
    
    def set_stock_pool(self, stocks: List[str], pool_type: str = 'custom'):
        """
        设置监控股票池
        
        Args:
            stocks: 股票代码列表（如 ['000001.SZ', '600000.SH']）
            pool_type: 股票池类型标识
        """
        # 确保格式正确
        formatted_stocks = []
        for s in stocks:
            s = s.strip()
            if '.' not in s:
                if s.startswith('6'):
                    s = f"{s}.SH"
                else:
                    s = f"{s}.SZ"
            formatted_stocks.append(s)
        
        self.stock_pool = formatted_stocks[:100]  # 通达信订阅限制100只
        self.pool_type = pool_type
        print(f"[AuctionCollectorTdx] 股票池设置: {len(self.stock_pool)} 只 ({pool_type})")
    
    def get_tdx_sector_stocks(self, sector_name: str) -> List[str]:
        """
        获取通达信板块成分股
        
        Args:
            sector_name: 板块名称或代码，如"通达信88"、"880880.SH"
            
        Returns:
            股票代码列表
        """
        try:
            stocks = tq.get_stock_list_in_sector(sector_name)
            print(f"[AuctionCollectorTdx] 板块 '{sector_name}' 包含 {len(stocks)} 只股票")
            return stocks
        except Exception as e:
            print(f"[AuctionCollectorTdx] 获取板块失败: {e}")
            return []
    
    def get_all_a_stocks(self) -> List[str]:
        """获取全部A股"""
        try:
            stocks = tq.get_stock_list('5')  # 5表示全部A股
            return stocks
        except Exception as e:
            print(f"[AuctionCollectorTdx] 获取股票列表失败: {e}")
            return []
    
    def get_market_snapshot(self, stock_code: str) -> Optional[Dict]:
        """
        获取市场快照
        
        Args:
            stock_code: 股票代码
            
        Returns:
            快照数据字典
        """
        try:
            data = tq.get_market_snapshot(stock_code=stock_code)
            if data:
                # 解析通达信返回的数据格式
                # 根据实际返回格式调整解析逻辑
                return self._parse_snapshot(data, stock_code)
            return None
        except Exception as e:
            print(f"[AuctionCollectorTdx] 获取快照失败 {stock_code}: {e}")
            return None
    
    def _parse_snapshot(self, data, stock_code: str) -> Dict:
        """
        解析市场快照数据
        
        通达信返回格式示例:
        {
            'Amount': '76010.77',      # 成交额（万元）
            'Average': '10.93',         # 均价
            'Before5MinNow': '10.98',   # 5分钟前价格
            'Buyp': ['10.97', '0.00', '0.00', '0.00', '0.00'],  # 买1-5价
            'Buyv': ['1300', '0', '0', '0', '0'],                # 买1-5量
            'LastClose': '10.84',       # 昨收
            'Max': '10.98',             # 最高
            'Min': '10.84',             # 最低
            'Now': '10.97',             # 当前价
            'Open': '10.85',            # 开盘价
            'Sellp': ['10.98', ...],    # 卖1-5价
            'Sellv': ['12691', ...],    # 卖1-5量
            'Volume': '695415',         # 成交量（股）
            'NowVol': '11046',          # 现手
            'ErrorId': '0',             # 错误码
        }
        """
        import json
        
        # 如果data是字符串，先解析JSON
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except:
                pass
        
        # 解析买卖档
        buyp = data.get('Buyp', ['0', '0', '0', '0', '0'])
        buyv = data.get('Buyv', ['0', '0', '0', '0', '0'])
        sellp = data.get('Sellp', ['0', '0', '0', '0', '0'])
        sellv = data.get('Sellv', ['0', '0', '0', '0', '0'])
        
        result = {
            'ts_code': stock_code,
            'name': stock_code,  # 快照不返回名称，用代码代替
            'open': float(data.get('Open', 0)),
            'high': float(data.get('Max', 0)),
            'low': float(data.get('Min', 0)),
            'close': float(data.get('Now', 0)),
            'pre_close': float(data.get('LastClose', 0)),
            'volume': int(data.get('Volume', 0)),
            'amount': float(data.get('Amount', 0)),  # 万元
            'now_vol': int(data.get('NowVol', 0)),
            'average': float(data.get('Average', 0)),
        }
        
        # 解析买卖档（最多3档）
        for i in range(1, 4):
            idx = i - 1
            result[f'bid{i}'] = float(buyp[idx]) if idx < len(buyp) else 0
            result[f'ask{i}'] = float(sellp[idx]) if idx < len(sellp) else 0
            result[f'bid_vol{i}'] = int(buyv[idx]) if idx < len(buyv) else 0
            result[f'ask_vol{i}'] = int(sellv[idx]) if idx < len(sellv) else 0
        
        return result
    
    def fetch_all_snapshots(self) -> List[Dict]:
        """
        获取所有股票的快照
        
        Returns:
            快照数据列表
        """
        results = []
        total = len(self.stock_pool)
        
        for i, stock_code in enumerate(self.stock_pool, 1):
            snapshot = self.get_market_snapshot(stock_code)
            if snapshot:
                results.append(snapshot)
            
            if i % 10 == 0:
                print(f"  [{i}/{total}] 已采集...")
            
            # 适当延迟，避免过快请求
            time.sleep(0.05)
        
        return results
    
    def calculate_metrics(self, snapshots: List[Dict]) -> List[Dict]:
        """计算竞价指标"""
        summaries = []
        
        for snap in snapshots:
            try:
                ts_code = snap['ts_code']
                name = snap['name']
                open_price = snap.get('open', 0)
                pre_close = snap.get('pre_close', 0)
                current_price = snap.get('close', 0)
                volume = snap.get('volume', 0)
                amount = snap.get('amount', 0)
                
                # 计算买盘/卖盘（使用一档数据）
                bid_vol = snap.get('bid_vol1', 0)
                ask_vol = snap.get('ask_vol1', 0)
                
                bid_ask_ratio = bid_vol / ask_vol if ask_vol > 0 else 999
                
                # 价格漂移（相对于开盘价）
                price_drift = ((current_price - open_price) / open_price * 100) if open_price > 0 else 0
                
                summaries.append({
                    'ts_code': ts_code,
                    'name': name,
                    'trade_date': datetime.now().strftime('%Y%m%d'),
                    'trade_time': datetime.now().strftime('%H:%M:%S'),
                    'current_price': current_price,
                    'auction_amount': amount * 10000,  # 万元转元
                    'bid_ask_ratio': round(bid_ask_ratio, 2),
                    'price_drift': round(price_drift, 2),
                    'volume_ratio': 1.0  # 需要历史数据计算
                })
            except Exception as e:
                print(f"[AuctionCollectorTdx] 计算指标失败: {e}")
                continue
        
        return summaries
    
    def check_alerts(self, summaries: List[Dict]) -> List[Dict]:
        """检测异常"""
        alerts = []
        current_time = datetime.now().strftime('%H:%M:%S')
        current_date = datetime.now().strftime('%Y%m%d')
        
        for s in summaries:
            # 价格异动
            if s['price_drift'] > 5:
                alerts.append({
                    'ts_code': s['ts_code'],
                    'name': s['name'],
                    'trade_date': current_date,
                    'alert_time': current_time,
                    'alert_type': 'price_surge',
                    'alert_msg': f"价格漂移 +{s['price_drift']:.1f}%",
                    'metrics': s
                })
            
            # 强势竞价
            if s['bid_ask_ratio'] > 3 and s['auction_amount'] > 1000000:
                alerts.append({
                    'ts_code': s['ts_code'],
                    'name': s['name'],
                    'trade_date': current_date,
                    'alert_time': current_time,
                    'alert_type': 'strong_bid',
                    'alert_msg': f"强势竞价 买/卖比 {s['bid_ask_ratio']:.1f}",
                    'metrics': s
                })
        
        return alerts
    
    def collect_once(self) -> Dict:
        """执行一次数据采集"""
        start_time = time.time()
        current_time = datetime.now().strftime('%H:%M:%S')
        
        print(f"\n[{current_time}] 开始采集...")
        
        # 获取快照
        snapshots = self.fetch_all_snapshots()
        if not snapshots:
            print("[AuctionCollectorTdx] 未获取到数据")
            return {'success': False, 'count': 0}
        
        # 保存原始数据
        trade_date = datetime.now().strftime('%Y%m%d')
        for snap in snapshots:
            self.data_store.save_snapshot(snap, trade_date, current_time)
        
        # 计算指标
        summaries = self.calculate_metrics(snapshots)
        self.data_store.save_summary(summaries)
        
        # 检测异常
        alerts = self.check_alerts(summaries)
        for alert in alerts:
            self.data_store.save_alert(alert)
            print(f"⚠️ {alert['alert_msg']} - {alert['ts_code']}")
        
        elapsed = time.time() - start_time
        print(f"[AuctionCollectorTdx] 完成: {len(snapshots)}只股票, {len(alerts)}条提醒, 耗时{elapsed:.1f}s")
        
        self.collected_count += 1
        
        return {
            'success': True,
            'count': len(snapshots),
            'alerts': len(alerts),
            'elapsed': elapsed
        }
    
    def start_monitoring(self, duration_minutes: int = 10, interval_seconds: int = 30):
        """
        启动持续监控（轮询模式）
        
        Args:
            duration_minutes: 监控时长
            interval_seconds: 采集间隔
        """
        if not self.initialize_tdx():
            return
        
        if not self.stock_pool:
            print("[AuctionCollectorTdx] 股票池为空")
            return
        
        self.is_running = True
        end_time = datetime.now() + timedelta(minutes=duration_minutes)
        
        print(f"\n{'='*60}")
        print("通达信竞价监控启动")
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
    
    def start_subscription_mode(self, callback: Callable = None, max_stocks: int = 100):
        """
        启动订阅模式（实时推送）
        
        Args:
            callback: 数据更新回调函数
            max_stocks: 最大订阅数量（通达信限制100）
        """
        if not self.initialize_tdx():
            return
        
        if not self.stock_pool:
            print("[AuctionCollectorTdx] 股票池为空")
            return
        
        subscribe_list = self.stock_pool[:max_stocks]
        
        def default_callback(data_str):
            """默认回调函数"""
            try:
                data = json.loads(data_str)
                stock_code = data.get('Code')
                print(f"收到更新: {stock_code}")
                
                # 获取最新快照
                snapshot = self.get_market_snapshot(stock_code)
                if snapshot:
                    # 保存数据
                    trade_date = datetime.now().strftime('%Y%m%d')
                    trade_time = datetime.now().strftime('%H:%M:%S')
                    self.data_store.save_snapshot(snapshot, trade_date, trade_time)
                    
                    # 调用用户回调
                    if callback:
                        callback(snapshot)
                        
            except Exception as e:
                print(f"回调处理错误: {e}")
        
        print(f"\n{'='*60}")
        print("通达信竞价订阅模式启动")
        print(f"订阅股票: {len(subscribe_list)} 只")
        print(f"{'='*60}\n")
        
        try:
            # 订阅行情更新
            tq.subscribe_hq(stock_list=subscribe_list, callback=default_callback)
            print("已订阅，等待数据推送...（按Ctrl+C停止）")
            
            # 保持运行
            while True:
                time.sleep(1)
                
        except KeyboardInterrupt:
            print("\n停止订阅")
            # 取消订阅
            tq.unsubscribe_hq(stock_list=subscribe_list)


def main():
    """命令行入口"""
    parser = argparse.ArgumentParser(description='通达信开盘竞价数据采集器')
    parser.add_argument('--pool', choices=['all_a', 'limit_up'],
                        help='股票池类型: all_a=全部A股')
    parser.add_argument('--sector', type=str,
                        help='通达信板块名称，如"通达信88"')
    parser.add_argument('--stocks', type=str,
                        help='指定股票代码，逗号分隔')
    parser.add_argument('--tdx-path', type=str,
                        help='通达信PYPlugins路径')
    parser.add_argument('--duration', type=int, default=10,
                        help='监控时长（分钟），默认10')
    parser.add_argument('--interval', type=int, default=30,
                        help='采集间隔（秒），默认30')
    parser.add_argument('--subscribe', action='store_true',
                        help='使用订阅模式而非轮询')
    
    args = parser.parse_args()
    
    # 创建采集器
    collector = AuctionCollectorTdx(tdx_path=args.tdx_path)
    
    # 设置股票池
    if args.stocks:
        stocks = [s.strip() for s in args.stocks.split(',')]
        collector.set_stock_pool(stocks, 'custom')
    elif args.sector:
        stocks = collector.get_tdx_sector_stocks(args.sector)
        collector.set_stock_pool(stocks, args.sector)
    elif args.pool == 'all_a':
        stocks = collector.get_all_a_stocks()
        collector.set_stock_pool(stocks[:500], 'all_a')  # 限制数量
    else:
        # 默认使用平安银行和浦发银行测试
        collector.set_stock_pool(['000001.SZ', '600000.SH'], 'default')
    
    # 启动监控
    if args.subscribe:
        collector.start_subscription_mode()
    else:
        collector.start_monitoring(
            duration_minutes=args.duration,
            interval_seconds=args.interval
        )


if __name__ == '__main__':
    main()
