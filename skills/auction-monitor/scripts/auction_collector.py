"""
开盘竞价数据采集器

功能：
1. 在9:15-9:25竞价时段采集盘口数据
2. 支持最多1000只股票的监控
3. 自动分批获取（每批50只）
4. 数据持久化到SQLite

使用示例：
    python auction_collector.py --pool limit_up --visualize
    python auction_collector.py --stocks "000001.SZ,000002.SZ" --duration 10
"""

import os
import sys
import time
import sqlite3
import argparse
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Optional, Callable
import threading
import json

import pandas as pd
import tushare as ts
from colorama import init, Fore, Style

# 初始化colorama
init(autoreset=True)


class AuctionDataStore:
    """竞价数据存储管理"""
    
    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            # 默认存储在项目根目录的 data/auction_data.db
            project_root = Path(__file__).parent.parent.parent.parent
            db_path = project_root / "data" / "auction_data.db"
        
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_database()
    
    def _init_database(self):
        """初始化数据库表结构"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # 原始tick数据表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS auction_tick (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts_code TEXT NOT NULL,
                    name TEXT,
                    trade_date TEXT NOT NULL,
                    trade_time TEXT NOT NULL,
                    open REAL,
                    pre_close REAL,
                    price REAL,
                    high REAL,
                    low REAL,
                    bid REAL,
                    ask REAL,
                    volume INTEGER,
                    amount REAL,
                    b1_v INTEGER, b1_p REAL,
                    b2_v INTEGER, b2_p REAL,
                    b3_v INTEGER, b3_p REAL,
                    b4_v INTEGER, b4_p REAL,
                    b5_v INTEGER, b5_p REAL,
                    a1_v INTEGER, a1_p REAL,
                    a2_v INTEGER, a2_p REAL,
                    a3_v INTEGER, a3_p REAL,
                    a4_v INTEGER, a4_p REAL,
                    a5_v INTEGER, a5_p REAL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # 每分钟汇总数据表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS auction_summary (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts_code TEXT NOT NULL,
                    name TEXT,
                    trade_date TEXT NOT NULL,
                    trade_time TEXT NOT NULL,
                    open REAL,
                    pre_close REAL,
                    current_price REAL,
                    auction_amount REAL,
                    bid_volume INTEGER,
                    ask_volume INTEGER,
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
            
            # 股票池表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS stock_pool (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts_code TEXT NOT NULL UNIQUE,
                    name TEXT,
                    pool_type TEXT,
                    add_date TEXT,
                    reason TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # 创建索引
            cursor.execute('''
                CREATE INDEX IF NOT EXISTS idx_auction_tick_ts_date 
                ON auction_tick(ts_code, trade_date)
            ''')
            cursor.execute('''
                CREATE INDEX IF NOT EXISTS idx_auction_summary_ts_date 
                ON auction_summary(ts_code, trade_date)
            ''')
            
            conn.commit()
    
    def save_tick_data(self, df: pd.DataFrame, trade_date: str, trade_time: str):
        """保存原始tick数据"""
        if df is None or df.empty:
            return 0
        
        # 添加交易日期和时间
        df_copy = df.copy()
        df_copy['trade_date'] = trade_date
        df_copy['trade_time'] = trade_time
        
        # 确保列名正确
        column_mapping = {
            'TS_CODE': 'ts_code', 'ts_code': 'ts_code',
            'NAME': 'name', 'name': 'name',
            'OPEN': 'open', 'open': 'open',
            'PRE_CLOSE': 'pre_close', 'pre_close': 'pre_close',
            'PRICE': 'price', 'price': 'price',
            'HIGH': 'high', 'high': 'high',
            'LOW': 'low', 'low': 'low',
            'BID': 'bid', 'bid': 'bid',
            'ASK': 'ask', 'ask': 'ask',
            'VOLUME': 'volume', 'volume': 'volume',
            'AMOUNT': 'amount', 'amount': 'amount',
        }
        df_copy = df_copy.rename(columns=column_mapping)
        
        # 选择需要保存的列
        columns_needed = [
            'ts_code', 'name', 'trade_date', 'trade_time', 'open', 'pre_close',
            'price', 'high', 'low', 'bid', 'ask', 'volume', 'amount',
            'b1_v', 'b1_p', 'b2_v', 'b2_p', 'b3_v', 'b3_p',
            'b4_v', 'b4_p', 'b5_v', 'b5_p',
            'a1_v', 'a1_p', 'a2_v', 'a2_p', 'a3_v', 'a3_p',
            'a4_v', 'a4_p', 'a5_v', 'a5_p'
        ]
        
        # 只保留存在的列
        columns_to_save = [c for c in columns_needed if c in df_copy.columns]
        df_to_save = df_copy[columns_to_save]
        
        with sqlite3.connect(self.db_path) as conn:
            df_to_save.to_sql('auction_tick', conn, if_exists='append', index=False)
        
        return len(df_to_save)
    
    def save_summary(self, summaries: List[Dict]):
        """保存汇总数据"""
        if not summaries:
            return 0
        
        df = pd.DataFrame(summaries)
        with sqlite3.connect(self.db_path) as conn:
            df.to_sql('auction_summary', conn, if_exists='append', index=False)
        return len(df)
    
    def save_alert(self, alert: Dict):
        """保存异常提醒"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO auction_alerts 
                (ts_code, name, trade_date, alert_time, alert_type, alert_msg, metrics)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (
                alert.get('ts_code'),
                alert.get('name'),
                alert.get('trade_date'),
                alert.get('alert_time'),
                alert.get('alert_type'),
                alert.get('alert_msg'),
                json.dumps(alert.get('metrics', {}))
            ))
            conn.commit()
    
    def get_latest_data(self, trade_date: str, minutes: int = 5) -> pd.DataFrame:
        """获取最近几分钟的数据"""
        with sqlite3.connect(self.db_path) as conn:
            query = '''
                SELECT * FROM auction_summary
                WHERE trade_date = ?
                AND trade_time >= time('now', '-{} minutes')
                ORDER BY trade_time DESC
            '''.format(minutes)
            return pd.read_sql_query(query, conn, params=(trade_date,))


class AuctionCollector:
    """开盘竞价数据采集器"""
    
    def __init__(self, token: Optional[str] = None, db_path: Optional[str] = None):
        """
        初始化采集器
        
        Args:
            token: Tushare token，默认从环境变量读取
            db_path: 数据库路径
        """
        # 初始化Tushare
        self.token = token or os.getenv('TUSHARE_TOKEN')
        if not self.token:
            raise ValueError(
                "请提供 Tushare Token！\n"
                "1. 在 .env 文件中设置 TUSHARE_TOKEN=your_token\n"
                "2. 或在初始化时传入 token 参数"
            )
        
        ts.set_token(self.token)
        self.pro = ts.pro_api()
        
        # 初始化数据存储
        self.data_store = AuctionDataStore(db_path)
        
        # 配置参数
        self.batch_size = 50  # Tushare限制每批最多50只
        self.interval = 30    # 默认采集间隔（秒）
        self.max_retries = 3  # 最大重试次数
        
        # 股票池
        self.stock_pool: List[str] = []
        self.pool_type: str = 'custom'
        
        # 事件回调
        self.event_handlers: Dict[str, List[Callable]] = {
            'tick_collected': [],
            'alert_triggered': [],
            'monitoring_started': [],
            'monitoring_stopped': []
        }
        
        # 运行状态
        self.is_running = False
        self.collected_count = 0
        
        print(f"{Fore.GREEN}[AuctionCollector] 初始化完成{Style.RESET_ALL}")
    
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
                # 自动添加后缀
                if s.startswith('6'):
                    s = f"{s}.SH"
                else:
                    s = f"{s}.SZ"
            formatted_stocks.append(s)
        
        self.stock_pool = formatted_stocks[:1000]  # 最多1000只
        self.pool_type = pool_type
        print(f"{Fore.CYAN}[AuctionCollector] 股票池设置: {len(self.stock_pool)} 只 ({pool_type}){Style.RESET_ALL}")
    
    def set_stock_pool_from_limit_up(self, trade_date: Optional[str] = None):
        """
        从昨日涨停股构建股票池
        
        Args:
            trade_date: 指定日期，默认昨天
        """
        if trade_date is None:
            trade_date = (datetime.now() - timedelta(days=1)).strftime('%Y%m%d')
        
        try:
            # 获取涨停榜单
            df = self.pro.limit_list_d(trade_date=trade_date, limit_type='U')
            if df is not None and not df.empty:
                stocks = df['ts_code'].tolist()
                self.set_stock_pool(stocks, f'limit_up_{trade_date}')
                print(f"{Fore.GREEN}[AuctionCollector] 从涨停榜加载 {len(stocks)} 只股票{Style.RESET_ALL}")
            else:
                print(f"{Fore.YELLOW}[AuctionCollector] 昨日无涨停数据，使用默认股票池{Style.RESET_ALL}")
                self._load_default_pool()
        except Exception as e:
            print(f"{Fore.RED}[AuctionCollector] 获取涨停榜失败: {e}{Style.RESET_ALL}")
            self._load_default_pool()
    
    def _load_default_pool(self):
        """加载默认股票池（指数成分股+热门股）"""
        default_stocks = [
            '000001.SZ', '000002.SZ', '000333.SZ', '000858.SZ', '002230.SZ',
            '002415.SZ', '002594.SZ', '300750.SZ', '300760.SZ', '600000.SH',
            '600009.SH', '600016.SH', '600028.SH', '600030.SH', '600031.SH',
            '600036.SH', '600048.SH', '600050.SH', '600104.SH', '600276.SH',
            '600309.SH', '600406.SH', '600436.SH', '600438.SH', '600519.SH',
            '600547.SH', '600570.SH', '600585.SH', '600588.SH', '600690.SH',
            '600745.SH', '600809.SH', '600887.SH', '600893.SH', '600900.SH',
            '601012.SH', '601066.SH', '601088.SH', '601138.SH', '601166.SH',
            '601211.SH', '601318.SH', '601336.SH', '601398.SH', '601601.SH',
            '601628.SH', '601668.SH', '601688.SH', '601888.SH', '601899.SH',
            '601919.SH', '601995.SH', '603259.SH', '603288.SH', '603501.SH',
            '603659.SH', '603986.SH', '688111.SH', '688981.SH'
        ]
        self.set_stock_pool(default_stocks, 'default')
    
    def _fetch_batch(self, stocks: List[str], retry: int = 0) -> Optional[pd.DataFrame]:
        """
        获取一批股票的实时行情
        
        Args:
            stocks: 股票代码列表（最多50只）
            retry: 当前重试次数
            
        Returns:
            DataFrame or None
        """
        if len(stocks) > self.batch_size:
            stocks = stocks[:self.batch_size]
        
        ts_codes = ','.join(stocks)
        
        try:
            df = ts.realtime_quote(ts_code=ts_codes, src='sina')
            return df
        except Exception as e:
            if retry < self.max_retries:
                print(f"{Fore.YELLOW}[AuctionCollector] 获取失败，重试 {retry+1}/{self.max_retries}: {e}{Style.RESET_ALL}")
                time.sleep(1)
                return self._fetch_batch(stocks, retry + 1)
            else:
                print(f"{Fore.RED}[AuctionCollector] 获取失败，已达最大重试次数: {e}{Style.RESET_ALL}")
                return None
    
    def fetch_all_stocks(self) -> pd.DataFrame:
        """
        获取所有股票池的实时行情
        
        Returns:
            合并后的DataFrame
        """
        all_data = []
        total_batches = (len(self.stock_pool) + self.batch_size - 1) // self.batch_size
        
        for i in range(0, len(self.stock_pool), self.batch_size):
            batch = self.stock_pool[i:i + self.batch_size]
            batch_num = i // self.batch_size + 1
            
            df = self._fetch_batch(batch)
            if df is not None and not df.empty:
                all_data.append(df)
                print(f"  [{batch_num}/{total_batches}] 获取 {len(df)} 只股票")
            else:
                print(f"  [{batch_num}/{total_batches}] 获取失败")
            
            # 批次间短暂延迟，避免触发限流
            if i + self.batch_size < len(self.stock_pool):
                time.sleep(0.5)
        
        if all_data:
            return pd.concat(all_data, ignore_index=True)
        return pd.DataFrame()
    
    def calculate_metrics(self, df: pd.DataFrame) -> List[Dict]:
        """
        计算竞价指标
        
        Args:
            df: 原始行情DataFrame
            
        Returns:
            指标列表
        """
        if df is None or df.empty:
            return []
        
        summaries = []
        
        for _, row in df.iterrows():
            try:
                # 基础数据
                ts_code = row.get('ts_code', row.get('TS_CODE', ''))
                name = row.get('name', row.get('NAME', ''))
                open_price = float(row.get('open', row.get('OPEN', 0)))
                pre_close = float(row.get('pre_close', row.get('PRE_CLOSE', 0)))
                current_price = float(row.get('price', row.get('PRICE', 0)))
                volume = int(row.get('volume', row.get('VOLUME', 0)))
                amount = float(row.get('amount', row.get('AMOUNT', 0)))
                
                # 计算买盘总量（买一~买五）
                bid_volume = sum([
                    int(row.get(f'b{i}_v', row.get(f'B{i}_V', 0)) or 0)
                    for i in range(1, 6)
                ])
                
                # 计算卖盘总量（卖一~卖五）
                ask_volume = sum([
                    int(row.get(f'a{i}_v', row.get(f'A{i}_V', 0)) or 0)
                    for i in range(1, 6)
                ])
                
                # 计算指标
                bid_ask_ratio = bid_volume / ask_volume if ask_volume > 0 else 999
                price_drift = ((current_price - open_price) / open_price * 100) if open_price > 0 else 0
                
                # 量比估算（基于前5日平均开盘量，这里简化为固定值）
                # 实际应该查询历史数据
                volume_ratio = 1.0
                
                summaries.append({
                    'ts_code': ts_code,
                    'name': name,
                    'trade_date': datetime.now().strftime('%Y%m%d'),
                    'trade_time': datetime.now().strftime('%H:%M:%S'),
                    'open': open_price,
                    'pre_close': pre_close,
                    'current_price': current_price,
                    'auction_amount': amount,
                    'bid_volume': bid_volume,
                    'ask_volume': ask_volume,
                    'bid_ask_ratio': round(bid_ask_ratio, 2),
                    'price_drift': round(price_drift, 2),
                    'volume_ratio': round(volume_ratio, 2)
                })
            except Exception as e:
                print(f"{Fore.YELLOW}[AuctionCollector] 计算指标失败 {row.get('ts_code', '?')}: {e}{Style.RESET_ALL}")
                continue
        
        return summaries
    
    def check_alerts(self, summaries: List[Dict]) -> List[Dict]:
        """
        检测异常并生成提醒
        
        Args:
            summaries: 指标列表
            
        Returns:
            提醒列表
        """
        alerts = []
        current_time = datetime.now().strftime('%H:%M:%S')
        current_date = datetime.now().strftime('%Y%m%d')
        
        for s in summaries:
            # 规则1: 竞价异动 - 价格漂移大且金额高
            if s['price_drift'] > 5 and s['auction_amount'] > 30000000:
                alerts.append({
                    'ts_code': s['ts_code'],
                    'name': s['name'],
                    'trade_date': current_date,
                    'alert_time': current_time,
                    'alert_type': 'price_surge',
                    'alert_msg': f"竞价异动: 价格+{s['price_drift']:.1f}%, 金额{s['auction_amount']/1e6:.0f}万",
                    'metrics': s
                })
            
            # 规则2: 强势竞价 - 买盘远大于卖盘
            if s['bid_ask_ratio'] > 3 and s['auction_amount'] > 10000000:
                alerts.append({
                    'ts_code': s['ts_code'],
                    'name': s['name'],
                    'trade_date': current_date,
                    'alert_time': current_time,
                    'alert_type': 'strong_bid',
                    'alert_msg': f"强势竞价: 买/卖比{s['bid_ask_ratio']:.1f}, 金额{s['auction_amount']/1e6:.0f}万",
                    'metrics': s
                })
            
            # 规则3: 竞价下跌 - 负向异动
            if s['price_drift'] < -5 and s['auction_amount'] > 10000000:
                alerts.append({
                    'ts_code': s['ts_code'],
                    'name': s['name'],
                    'trade_date': current_date,
                    'alert_time': current_time,
                    'alert_type': 'price_drop',
                    'alert_msg': f"竞价下跌: 价格{s['price_drift']:.1f}%, 金额{s['auction_amount']/1e6:.0f}万",
                    'metrics': s
                })
        
        return alerts
    
    def on_event(self, event_name: str, handler: Callable):
        """
        注册事件处理器
        
        Args:
            event_name: 事件名称
            handler: 回调函数
        """
        if event_name in self.event_handlers:
            self.event_handlers[event_name].append(handler)
    
    def _trigger_event(self, event_name: str, data=None):
        """触发事件"""
        for handler in self.event_handlers.get(event_name, []):
            try:
                handler(data)
            except Exception as e:
                print(f"{Fore.RED}[AuctionCollector] 事件处理错误: {e}{Style.RESET_ALL}")
    
    def collect_once(self) -> Dict:
        """
        执行一次数据采集
        
        Returns:
            采集统计信息
        """
        start_time = time.time()
        current_time = datetime.now().strftime('%H:%M:%S')
        
        print(f"\n{Fore.CYAN}[{current_time}] 开始采集...{Style.RESET_ALL}")
        
        # 获取数据
        df = self.fetch_all_stocks()
        if df.empty:
            print(f"{Fore.RED}[AuctionCollector] 未获取到数据{Style.RESET_ALL}")
            return {'success': False, 'count': 0}
        
        # 保存原始数据
        trade_date = datetime.now().strftime('%Y%m%d')
        saved_count = self.data_store.save_tick_data(df, trade_date, current_time)
        
        # 计算指标
        summaries = self.calculate_metrics(df)
        self.data_store.save_summary(summaries)
        
        # 检测异常
        alerts = self.check_alerts(summaries)
        for alert in alerts:
            self.data_store.save_alert(alert)
            print(f"{Fore.MAGENTA}⚠️ {alert['alert_msg']}{Style.RESET_ALL}")
        
        # 触发事件
        self._trigger_event('tick_collected', {
            'time': current_time,
            'count': len(df),
            'summaries': summaries,
            'alerts': alerts
        })
        
        elapsed = time.time() - start_time
        print(f"{Fore.GREEN}[AuctionCollector] 完成: {saved_count}只股票, {len(alerts)}条提醒, 耗时{elapsed:.1f}s{Style.RESET_ALL}")
        
        self.collected_count += 1
        
        return {
            'success': True,
            'count': len(df),
            'alerts': len(alerts),
            'elapsed': elapsed
        }
    
    def start_monitoring(self, duration_minutes: int = 10, interval_seconds: int = 30):
        """
        启动持续监控
        
        Args:
            duration_minutes: 监控时长（分钟）
            interval_seconds: 采集间隔（秒）
        """
        if not self.stock_pool:
            print(f"{Fore.YELLOW}[AuctionCollector] 股票池为空，加载默认池{Style.RESET_ALL}")
            self._load_default_pool()
        
        self.is_running = True
        self.interval = interval_seconds
        end_time = datetime.now() + timedelta(minutes=duration_minutes)
        
        print(f"\n{Fore.GREEN}{'='*60}{Style.RESET_ALL}")
        print(f"{Fore.GREEN}竞价监控启动{Style.RESET_ALL}")
        print(f"{Fore.GREEN}股票池: {len(self.stock_pool)} 只 ({self.pool_type}){Style.RESET_ALL}")
        print(f"{Fore.GREEN}采集间隔: {interval_seconds} 秒{Style.RESET_ALL}")
        print(f"{Fore.GREEN}预计结束: {end_time.strftime('%H:%M:%S')}{Style.RESET_ALL}")
        print(f"{Fore.GREEN}{'='*60}{Style.RESET_ALL}\n")
        
        self._trigger_event('monitoring_started', None)
        
        try:
            while self.is_running and datetime.now() < end_time:
                # 只在竞价时段采集（9:15-9:25）
                current_time = datetime.now()
                if current_time.hour == 9 and 15 <= current_time.minute <= 25:
                    self.collect_once()
                elif current_time.hour < 9 or (current_time.hour == 9 and current_time.minute < 15):
                    wait_seconds = (9 - current_time.hour) * 3600 + (15 - current_time.minute) * 60 - current_time.second
                    if wait_seconds > 0:
                        print(f"{Fore.YELLOW}等待竞价开始，还有 {wait_seconds} 秒...{Style.RESET_ALL}")
                        time.sleep(min(wait_seconds, 60))
                        continue
                else:
                    print(f"{Fore.YELLOW}竞价已结束，停止监控{Style.RESET_ALL}")
                    break
                
                # 等待下一次采集
                if self.is_running and datetime.now() < end_time:
                    time.sleep(interval_seconds)
                    
        except KeyboardInterrupt:
            print(f"\n{Fore.YELLOW}[AuctionCollector] 用户中断{Style.RESET_ALL}")
        finally:
            self.is_running = False
            self._trigger_event('monitoring_stopped', None)
            print(f"\n{Fore.GREEN}[AuctionCollector] 监控结束，共采集 {self.collected_count} 次{Style.RESET_ALL}")
    
    def stop_monitoring(self):
        """停止监控"""
        self.is_running = False


def main():
    """命令行入口"""
    parser = argparse.ArgumentParser(description='开盘竞价数据采集器')
    parser.add_argument('--pool', choices=['limit_up', 'default'], 
                        help='股票池类型: limit_up=昨日涨停, default=默认热门股')
    parser.add_argument('--pool-file', type=str, 
                        help='从文件加载股票池，每行一个股票代码')
    parser.add_argument('--stocks', type=str, 
                        help='指定股票代码，逗号分隔，如 "000001.SZ,000002.SZ"')
    parser.add_argument('--duration', type=int, default=10, 
                        help='监控时长（分钟），默认10')
    parser.add_argument('--interval', type=int, default=30, 
                        help='采集间隔（秒），默认30')
    parser.add_argument('--db-path', type=str, 
                        help='数据库路径，默认 data/auction_data.db')
    
    args = parser.parse_args()
    
    # 创建采集器
    collector = AuctionCollector(db_path=args.db_path)
    
    # 设置股票池
    if args.stocks:
        stocks = [s.strip() for s in args.stocks.split(',')]
        collector.set_stock_pool(stocks, 'custom')
    elif args.pool_file:
        with open(args.pool_file, 'r') as f:
            stocks = [line.strip() for line in f if line.strip()]
        collector.set_stock_pool(stocks, 'file')
    elif args.pool == 'limit_up':
        collector.set_stock_pool_from_limit_up()
    else:
        collector._load_default_pool()
    
    # 启动监控
    collector.start_monitoring(
        duration_minutes=args.duration,
        interval_seconds=args.interval
    )


if __name__ == '__main__':
    main()
