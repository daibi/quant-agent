"""
情绪周期三线图绘制 - V4 (实时计算百日新高)
整合大盘系数 + 超短情绪(涨停数+百日新高92%/2+昨日涨停表现×10) + 亏钱效应
"""

import os
import sys
import pandas as pd
import numpy as np
import sqlite3
import seaborn as sns
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from datetime import datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv
load_dotenv()

try:
    from ..api.tushare_client import TushareClient
    from .trade_calendar import TradeCalendarManager
except ImportError:
    from api.tushare_client import TushareClient
    from data.trade_calendar import TradeCalendarManager

# 自动检测项目根目录
def _get_project_root() -> Path:
    """从当前文件位置推算项目根目录"""
    current_file = Path(__file__).resolve()
    # src/data/three_line_sentiment.py -> 项目根目录
    return current_file.parent.parent.parent

# 数据库路径 (项目根目录下的 data/daily_data.db)
PROJECT_ROOT = _get_project_root()
DB_PATH = str(PROJECT_ROOT / "data" / "daily_data.db")
# 百日新高阈值
NEW_HIGH_THRESHOLD = 0.92


class MajorCoefficientCalculator:
    """大盘系数计算器"""
    
    def __init__(self, client: TushareClient):
        self.client = client
    
    def get_trading_dates(self, start_date: str, end_date: str) -> list:
        """获取交易日列表"""
        df = self.client.pro.trade_cal(
            exchange='SSE',
            start_date=start_date,
            end_date=end_date,
            is_open='1'
        )
        return df['cal_date'].tolist() if df is not None else []
    
    def calculate_for_date(self, trade_date: str) -> dict:
        """计算单日大盘系数"""
        try:
            df = self.client.pro.daily(trade_date=trade_date)
            if df is not None and not df.empty:
                up_count = len(df[df['pct_chg'] > 0])
                down_count = len(df[df['pct_chg'] < 0])
                total = len(df)
                major_coefficient = up_count / 20.0
                
                return {
                    'trade_date': trade_date,
                    'up_count': up_count,
                    'down_count': down_count,
                    'total': total,
                    'major_coefficient': round(major_coefficient, 2)
                }
        except Exception as e:
            print(f"  [MajorCoeff] Error fetching {trade_date}: {e}")
        return None
    
    def calculate_series(self, start_date: str, end_date: str) -> pd.DataFrame:
        """计算时间序列的大盘系数"""
        trading_dates = self.get_trading_dates(start_date, end_date)
        results = []
        
        print(f"\n[大盘系数计算] 交易日范围: {start_date} ~ {end_date}")
        print(f"  共 {len(trading_dates)} 个交易日")
        
        for i, date in enumerate(trading_dates, 1):
            print(f"  [{i}/{len(trading_dates)}] 计算 {date}...", end=' ')
            data = self.calculate_for_date(date)
            if data:
                results.append(data)
                print(f"上涨: {data['up_count']:4d}, 系数: {data['major_coefficient']:.2f}")
            else:
                print("失败")
        
        return pd.DataFrame(results)


class NewHigh92Calculator:
    """百日新高(92%阈值)实时计算器 - 从SQLite数据库计算"""
    
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
    
    def check_stock_new_high(self, conn, ts_code: str, trade_date: str, 
                             last_5d_dates: list, prev_100d_dates: list) -> dict:
        """
        检查单个股票是否满足百日新高(92%阈值)条件
        
        参数:
            conn: SQLite连接
            ts_code: 股票代码
            trade_date: 交易日 (YYYYMMDD)
            last_5d_dates: 最近5个交易日列表 [date1, date2, ..., trade_date]
            prev_100d_dates: 这5天之前的100个交易日列表
        
        条件:
        1. 最近5天最高价 >= 这5天之前100天最高价 * 0.999
        2. 当日收盘价 >= 最近5天最高价 * 0.92
        """
        try:
            # 查询最近5个交易日的数据
            placeholders_5d = ','.join(['?' for _ in last_5d_dates])
            df5 = pd.read_sql_query(
                f"""SELECT trade_date, high, close FROM daily_data 
                    WHERE ts_code=? AND trade_date IN ({placeholders_5d})
                    ORDER BY trade_date DESC""",
                conn, params=[ts_code] + last_5d_dates
            )
            
            if df5.empty or trade_date not in df5['trade_date'].values:
                return None
            
            # 必须至少有5个交易日的数据才计算
            if len(df5) < 5:
                return None
            
            close = df5[df5['trade_date'] == trade_date]['close'].iloc[0]
            high_5d = df5['high'].max()
            
            # 查询这5天之前100个交易日的最高价
            if prev_100d_dates:
                placeholders_100d = ','.join(['?' for _ in prev_100d_dates])
                df100 = pd.read_sql_query(
                    f"""SELECT MAX(high) as max_high FROM daily_data 
                        WHERE ts_code=? AND trade_date IN ({placeholders_100d})""",
                    conn, params=[ts_code] + prev_100d_dates
                )
                high_100d_before = df100['max_high'].iloc[0] if not df100.empty and pd.notna(df100['max_high'].iloc[0]) else high_5d * 0.99
            else:
                # 如果没有历史数据，使用一个较小的值作为基准
                high_100d_before = high_5d * 0.99
            
            # 判断是否满足条件
            is_new_high = high_5d >= high_100d_before * 0.999
            no_pullback = close >= high_5d * NEW_HIGH_THRESHOLD
            
            if is_new_high and no_pullback:
                return {
                    'ts_code': ts_code,
                    'trade_date': trade_date,
                    'close': close,
                    'high_5d': high_5d,
                    'high_100d_before': high_100d_before,
                    'pullback_ratio': round((high_5d - close) / high_5d * 100, 2)
                }
            return None
            
        except Exception as e:
            return None
    
    def calculate_for_date(self, conn, trade_date: str, stocks: list,
                           cal: TradeCalendarManager) -> pd.DataFrame:
        """计算单日所有股票的百日新高 - 使用严格交易日逻辑"""
        results = []
        total = len(stocks)
        
        # 获取最近5个交易日（包含当前日）
        last_5d_dates = cal.get_last_n_trading_days(5, trade_date)
        if len(last_5d_dates) < 5:
            print(f"    警告: {trade_date} 前5个交易日数据不足")
            return pd.DataFrame()
        last_5d_dates = last_5d_dates[::-1]  # 转为升序 [ oldest, ..., trade_date ]
        
        # 获取这5天之前的100个交易日
        earliest_5d = last_5d_dates[0]  # 5天中最早的
        prev_100d_dates = cal.get_last_n_trading_days(100, earliest_5d)
        # 排除 earliest_5d 本身，取它之前的100天
        if prev_100d_dates and prev_100d_dates[-1] == earliest_5d:
            prev_100d_dates = prev_100d_dates[:-1]
        prev_100d_dates = prev_100d_dates[::-1]  # 转为升序
        
        print(f"    5个交易日: {last_5d_dates}")
        print(f"    前100个交易日: {prev_100d_dates[:5]}...{prev_100d_dates[-5:] if len(prev_100d_dates) >= 5 else prev_100d_dates} ({len(prev_100d_dates)}天)")
        
        for i, ts_code in enumerate(stocks):
            result = self.check_stock_new_high(conn, ts_code, trade_date, 
                                               last_5d_dates, prev_100d_dates)
            if result:
                results.append(result)
            
            # 每1000只股票打印一次进度
            if (i + 1) % 1000 == 0:
                print(f"    进度: {i+1}/{total}, 已找到 {len(results)} 只")
        
        if results:
            print(f"    完成: 共 {len(results)} 只股票满足条件")
            return pd.DataFrame(results)
        
        print(f"    完成: 无股票满足条件")
        return pd.DataFrame()
    
    def calculate_series(self, start_date: str, end_date: str, cal: TradeCalendarManager) -> pd.DataFrame:
        """计算时间序列的百日新高"""
        # 获取交易日列表
        trading_dates = cal.get_trading_days_between(start_date, end_date)
        if not trading_dates:
            print("  错误: 无法获取交易日列表")
            return pd.DataFrame()
        
        # 需要多取一天作为基准
        first_date = trading_dates[0]
        prev_date = cal.get_previous_trading_day(first_date)
        all_dates = [prev_date] + trading_dates
        
        print(f"\n[百日新高92%计算] 交易日范围: {start_date} ~ {end_date}")
        print(f"  基准日: {prev_date}")
        print(f"  分析日: {trading_dates}")
        
        with sqlite3.connect(self.db_path) as conn:
            # 获取所有股票列表
            stocks = [r[0] for r in conn.execute('SELECT DISTINCT ts_code FROM daily_data').fetchall()]
            print(f"  股票总数: {len(stocks)}")
            
            all_results = []
            prev_stocks = set()
            
            for i, date in enumerate(all_dates, 1):
                print(f"\n  [{i}/{len(all_dates)}] 计算 {date}:")
                df = self.calculate_for_date(conn, date, stocks, cal)
                
                if not df.empty:
                    curr_stocks = set(df['ts_code'])
                    
                    # 如果不是基准日，标记新增股票
                    if i > 1:
                        new_add = curr_stocks - prev_stocks
                        df['is_new_add'] = df['ts_code'].apply(lambda x: 1 if x in new_add else 0)
                        all_results.append(df)
                        print(f"    新增: {len(new_add)}, 持续: {len(curr_stocks & prev_stocks)}, 总计: {len(curr_stocks)}")
                    else:
                        # 基准日，全部标记为0
                        df['is_new_add'] = 0
                        print(f"    基准日共 {len(curr_stocks)} 只")
                    
                    prev_stocks = curr_stocks
                else:
                    print(f"    无满足条件的股票")
                    prev_stocks = set()
        
        if all_results:
            combined = pd.concat(all_results, ignore_index=True)
            print(f"\n  总计: {len(combined)} 条记录")
            return combined
        
        return pd.DataFrame()


class ShortTermSentimentCalculator:
    """
    超短情绪计算器 - V4
    Formula: 超短情绪 = 涨停数 + 新增百日新高(92%)/2 + 昨日涨停表现 × 10
    """
    
    def __init__(self, client: TushareClient):
        self.client = client
        self.new_high_calc = NewHigh92Calculator()
        # 缓存百日新高数据
        self.new_high_data = None
    
    def get_limit_up_count(self, trade_date: str) -> int:
        """获取今日涨停数"""
        try:
            df = self.client.pro.limit_list_d(trade_date=trade_date)
            if df is not None and not df.empty and 'limit' in df.columns:
                return len(df[df['limit'] == 'U'])
            return 0
        except Exception as e:
            print(f"  [LimitUp] Error: {e}")
            return 0
    
    def get_yesterday_limit_performance(self, trade_date: str) -> float:
        """获取昨日涨停表现 (883900板块)"""
        try:
            df = self.client.pro.ths_daily(ts_code='883900.TI', trade_date=trade_date)
            if df is not None and not df.empty:
                if 'pct_change' in df.columns:
                    return float(df['pct_change'].iloc[0])
                elif 'close' in df.columns and 'pre_close' in df.columns:
                    return (df['close'].iloc[0] / df['pre_close'].iloc[0] - 1) * 100
            return 0.0
        except Exception as e:
            print(f"  [YestLimitPerf] Error: {e}")
            return 0.0
    
    def get_new_highs_count(self, trade_date: str) -> int:
        """获取新增百日新高数（92%阈值，仅计算is_new_add=1的）"""
        if self.new_high_data is None or self.new_high_data.empty:
            return 0
        
        # 筛选当日新增的股票 (is_new_add == 1)
        day_data = self.new_high_data[
            (self.new_high_data['trade_date'] == trade_date) & 
            (self.new_high_data['is_new_add'] == 1)
        ]
        return len(day_data)
    
    def calculate_for_date(self, trade_date: str) -> dict:
        """计算单日超短情绪"""
        print(f"    获取涨停数...")
        limit_up = self.get_limit_up_count(trade_date)
        
        print(f"    获取昨日涨停表现(883900)...")
        yest_limit_perf = self.get_yesterday_limit_performance(trade_date)
        
        print(f"    获取新增百日新高(92%)...")
        new_highs = self.get_new_highs_count(trade_date)
        
        # 公式：涨停数 + 百日新高/2 + 昨日涨停表现 × 10
        sentiment = limit_up + (new_highs / 2) + (yest_limit_perf * 10)
        
        print(f"    结果: 涨停{limit_up} + 新高{new_highs}/2 + 昨涨停表现{yest_limit_perf:.2f}×10 = {sentiment:.2f}")
        
        return {
            'trade_date': trade_date,
            'limit_up': limit_up,
            'new_highs': new_highs,
            'yest_limit_perf': round(yest_limit_perf, 2),
            'short_term_sentiment': round(sentiment, 2)
        }
    
    def calculate_series(self, start_date: str, end_date: str) -> pd.DataFrame:
        """计算时间序列的超短情绪"""
        cal = TradeCalendarManager(tushare_pro=self.client.pro)
        trading_dates = cal.get_trading_days_between(start_date, end_date)
        
        # 首先计算百日新高数据
        print(f"\n[超短情绪计算] 交易日范围: {start_date} ~ {end_date}")
        print(f"  Formula: 涨停数 + 新增百日新高(92%)/2 + 昨日涨停表现×10")
        print(f"\n  步骤1: 计算百日新高(92%阈值)...")
        self.new_high_data = self.new_high_calc.calculate_series(start_date, end_date, cal)
        
        # 然后计算每日情绪
        print(f"\n  步骤2: 计算每日超短情绪...")
        results = []
        
        for i, date in enumerate(trading_dates, 1):
            print(f"\n  [{i}/{len(trading_dates)}] 计算 {date}:")
            data = self.calculate_for_date(date)
            if data:
                results.append(data)
        
        return pd.DataFrame(results)


class LossEffectCalculator:
    """
    亏钱效应计算器 - 最终版
    
    公式: loss_effect = 炸板率 + 2 * (跌停数 + 大幅回撤)
    大幅回撤 = 昨天涨停股今天回撤>7%的占比 * 50
    """
    
    def __init__(self, client: TushareClient, db_path: str = None):
        self.client = client
        if db_path is None:
            self.db_path = Path(__file__).parent.parent.parent / 'data' / 'daily_data.db'
        else:
            self.db_path = db_path
    
    def get_limit_down_count(self, trade_date: str) -> int:
        """获取跌停数"""
        try:
            df = self.client.pro.limit_list_d(trade_date=trade_date)
            if df is not None and not df.empty and 'limit' in df.columns:
                return len(df[df['limit'] == 'D'])
            return 0
        except Exception as e:
            print(f"  [LimitDown] Error: {e}")
            return 0
    
    def calculate_broken_rate(self, trade_date: str) -> tuple:
        """
        计算炸板率 - 使用 limit='Z' 定义炸板
        Returns: (炸板率, 炸板数, 涨停数, 触及涨停总数)
        """
        try:
            df = self.client.pro.limit_list_d(trade_date=trade_date)
            if df is None or df.empty or 'limit' not in df.columns:
                return 0.0, 0, 0, 0
            
            limit_up = len(df[df['limit'] == 'U'])
            broken = len(df[df['limit'] == 'Z'])
            touched = limit_up + broken
            
            if touched == 0:
                return 0.0, broken, limit_up, touched
            
            broken_rate = round((broken / touched) * 100, 2)
            return broken_rate, broken, limit_up, touched
            
        except Exception as e:
            print(f"  [BrokenRate] Error: {e}")
            return 0.0, 0, 0, 0
    
    def calculate_big_pullback(self, trade_date: str, cal: TradeCalendarManager) -> dict:
        """
        计算大幅回撤 - 最终方案
        大幅回撤 = 昨天涨停股今天回撤>7%的占比 * 50
        
        逻辑: 昨天打板买入的资金，今天如果大幅回撤，说明追龙头资金亏钱
        """
        try:
            # 获取昨天日期
            yesterday = cal.get_previous_trading_day(trade_date)
            
            # 1. 获取昨天涨停的股票列表 (U=涨停, Z=炸板)
            df_yesterday = self.client.pro.limit_list_d(trade_date=yesterday)
            if df_yesterday is None or df_yesterday.empty or 'limit' not in df_yesterday.columns:
                return {'big_pullback': 0, 'yesterday_limit': 0, 'pullback_7pct_count': 0, 'pullback_7pct_ratio': 0}
            
            yesterday_limit_stocks = df_yesterday[df_yesterday['limit'].isin(['U', 'Z'])]['ts_code'].tolist()
            yesterday_limit_count = len(yesterday_limit_stocks)
            
            if yesterday_limit_count == 0:
                return {'big_pullback': 0, 'yesterday_limit': 0, 'pullback_7pct_count': 0, 'pullback_7pct_ratio': 0}
            
            # 2. 获取这些股票今天的价格数据
            with sqlite3.connect(self.db_path) as conn:
                placeholders = ','.join(['?' for _ in yesterday_limit_stocks])
                query = f"""
                    SELECT ts_code, pre_close, low, close
                    FROM daily_data 
                    WHERE trade_date = ? AND ts_code IN ({placeholders})
                """
                df_today = pd.read_sql_query(query, conn, params=[trade_date] + yesterday_limit_stocks)
            
            if df_today.empty:
                return {'big_pullback': 0, 'yesterday_limit': yesterday_limit_count, 'pullback_7pct_count': 0, 'pullback_7pct_ratio': 0}
            
            # 3. 计算每只股票的回撤 (从昨天涨停价到今天最低价)
            max_pullbacks = []
            for _, row in df_today.iterrows():
                yesterday_close = row['pre_close']  # 昨天收盘价（涨停价）
                today_low = row['low']
                max_pullback = (yesterday_close - today_low) / yesterday_close * 100
                max_pullbacks.append(max_pullback)
            
            # 4. 统计回撤>7%的股票
            total_with_data = len(max_pullbacks)
            count_7pct = sum(1 for p in max_pullbacks if p >= 7)
            ratio_7pct = (count_7pct / total_with_data * 100) if total_with_data > 0 else 0
            
            # 5. 计算大幅回撤值 = 占比 * 50
            big_pullback = round(ratio_7pct * 50 / 100, 2)
            
            return {
                'big_pullback': big_pullback,
                'yesterday_limit': yesterday_limit_count,
                'today_with_data': total_with_data,
                'pullback_7pct_count': count_7pct,
                'pullback_7pct_ratio': round(ratio_7pct, 2),
            }
            
        except Exception as e:
            print(f"  [BigPullback] Error: {e}")
            return {'big_pullback': 0, 'yesterday_limit': 0, 'pullback_7pct_count': 0, 'pullback_7pct_ratio': 0}
    
    def calculate_for_date(self, trade_date: str, cal: TradeCalendarManager = None) -> dict:
        """计算单日亏钱效应 - 最终方案"""
        if cal is None:
            cal = TradeCalendarManager(tushare_pro=self.client.pro)
        
        print(f"    获取跌停数...")
        limit_down = self.get_limit_down_count(trade_date)
        
        print(f"    计算炸板率...")
        broken_rate, broken_count, limit_up, touched = self.calculate_broken_rate(trade_date)
        
        print(f"    计算大幅回撤(昨天涨停股今天回撤>7%占比*50)...")
        pullback_data = self.calculate_big_pullback(trade_date, cal)
        big_pullback = pullback_data['big_pullback']
        
        # 最终公式: loss_effect = 炸板率 + 2 * (跌停数 + 大幅回撤)
        loss_effect = broken_rate + 2 * (limit_down + big_pullback)
        
        print(f"    结果: 炸板率{broken_rate:.1f}% + 2*(跌停{limit_down} + 大幅回撤{big_pullback}) = {loss_effect:.2f}")
        
        return {
            'trade_date': trade_date,
            'broken_rate': broken_rate,
            'broken_count': broken_count,
            'limit_up': limit_up,
            'touched_limit': touched,
            'limit_down': limit_down,
            'yesterday_limit': pullback_data['yesterday_limit'],
            'pullback_7pct_count': pullback_data['pullback_7pct_count'],
            'pullback_7pct_ratio': pullback_data['pullback_7pct_ratio'],
            'big_pullback': big_pullback,
            'loss_effect': round(loss_effect, 2)
        }
    
    def calculate_series(self, start_date: str, end_date: str) -> pd.DataFrame:
        """计算时间序列的亏钱效应"""
        cal = TradeCalendarManager(tushare_pro=self.client.pro)
        trading_dates = cal.get_trading_days_between(start_date, end_date)
        
        results = []
        print(f"\n[亏钱效应计算] 交易日范围: {start_date} ~ {end_date}")
        print(f"  共 {len(trading_dates)} 个交易日")
        print(f"  Formula: 炸板率 + 2*(跌停数 + 大幅回撤)")
        print(f"  大幅回撤 = 昨天涨停股今天回撤>7%占比 * 50")
        
        for i, date in enumerate(trading_dates, 1):
            print(f"\n  [{i}/{len(trading_dates)}] 计算 {date}:")
            data = self.calculate_for_date(date, cal)
            if data:
                results.append(data)
        
        return pd.DataFrame(results)


class ThreeLineSentimentPlotter:
    """三线情绪图绘制器"""
    
    def __init__(self, output_dir: str = None):
        if output_dir is None:
            self.output_dir = Path(__file__).parent / 'output'
        else:
            self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)
        
        sns.set_style("whitegrid")
        sns.set_context("notebook", font_scale=1.1)
        plt.rcParams['font.sans-serif'] = ['SimHei', 'DejaVu Sans', 'Arial Unicode MS']
        plt.rcParams['axes.unicode_minus'] = False
    
    def prepare_data(self, df_major: pd.DataFrame, 
                     df_short: pd.DataFrame = None, 
                     df_loss: pd.DataFrame = None) -> pd.DataFrame:
        """合并三条线的数据"""
        if df_major.empty:
            raise ValueError("大盘系数数据不能为空")
        
        df = df_major.copy()
        df['date'] = pd.to_datetime(df['trade_date'], format='%Y%m%d')
        
        if df_short is not None and not df_short.empty:
            df_short['date'] = pd.to_datetime(df_short['trade_date'], format='%Y%m%d')
            df = df.merge(df_short[['date', 'short_term_sentiment', 'limit_up', 'new_highs', 'yest_limit_perf']], 
                         on='date', how='left')
        else:
            df['short_term_sentiment'] = 0
            df['limit_up'] = 0
            df['new_highs'] = 0
            df['yest_limit_perf'] = 0
        
        if df_loss is not None and not df_loss.empty:
            df_loss['date'] = pd.to_datetime(df_loss['trade_date'], format='%Y%m%d')
            df = df.merge(df_loss[['date', 'loss_effect', 'limit_down', 'broken_rate', 'big_pullback']], 
                         on='date', how='left')
        else:
            df['loss_effect'] = 0
            df['limit_down'] = 0
            df['broken_rate'] = 0
            df['big_pullback'] = 0
        
        return df.sort_values('date')
    
    def plot_three_lines(self, df: pd.DataFrame, title: str = None, 
                         save_path: str = None, show: bool = False):
        """绘制情绪周期三线图 - 横轴只显示有数据的交易日"""
        if df.empty:
            print("[Plotter] 无数据可绘制")
            return
        
        fig, axes = plt.subplots(3, 1, figsize=(14, 12), 
                                  gridspec_kw={'height_ratios': [1, 1, 1]})
        
        if title:
            fig.suptitle(title, fontsize=16, fontweight='bold', y=0.995)
        
        # 创建整数索引作为x轴，只显示有数据的点
        x_pos = np.arange(len(df))
        date_labels = [d.strftime('%m-%d') for d in df['date']]
        
        # ========== 子图1: 大盘系数 (红线) ==========
        ax1 = axes[0]
        ax1.plot(x_pos, df['major_coefficient'], 
                color='#e74c3c', linewidth=2.5, marker='o', markersize=6,
                label='Major Coefficient (Up/20)', markerfacecolor='white', 
                markeredgewidth=2)
        ax1.axhline(y=100, color='red', linestyle='--', alpha=0.5, label='参考线(100)')
        
        ax1.set_ylabel('大盘系数', fontsize=11, fontweight='bold', color='#e74c3c')
        ax1.set_title('大盘系数(红线) = 上涨家数 / 20', fontsize=12, fontweight='bold')
        ax1.grid(True, alpha=0.3)
        ax1.set_xticks(x_pos)
        ax1.set_xticklabels([])  # 第一个子图不显示x标签
        
        # 添加数值标签
        for i, (_, row) in enumerate(df.iterrows()):
            ax1.annotate(f"{row['major_coefficient']:.1f}", 
                        xy=(i, row['major_coefficient']),
                        xytext=(0, 12), textcoords='offset points',
                        ha='center', fontsize=9, color='#e74c3c', fontweight='bold',
                        bbox=dict(boxstyle='round,pad=0.3', facecolor='white', 
                                 edgecolor='#e74c3c', alpha=0.8))
        
        # ========== 子图2: 超短情绪 (紫线) ==========
        ax2 = axes[1]
        ax2.plot(x_pos, df['short_term_sentiment'], 
                color='purple', linewidth=2.5, marker='s', markersize=6,
                label='Short-term Sentiment', markerfacecolor='white')
        
        # 添加0线参考
        ax2.axhline(y=0, color='gray', linestyle='--', alpha=0.3)
        
        # 自动调整Y轴范围，确保所有数据点都能显示
        sentiment_min = df['short_term_sentiment'].min()
        sentiment_max = df['short_term_sentiment'].max()
        ax2.set_ylim(sentiment_min * 0.9, sentiment_max * 1.1)
        
        # 添加数值标签
        for i, (_, row) in enumerate(df.iterrows()):
            ax2.annotate(f"{row['short_term_sentiment']:.1f}", 
                        xy=(i, row['short_term_sentiment']),
                        xytext=(0, 10), textcoords='offset points',
                        ha='center', fontsize=8, color='purple', fontweight='bold',
                        bbox=dict(boxstyle='round,pad=0.2', facecolor='white', 
                                 edgecolor='purple', alpha=0.8))
        
        ax2.set_ylabel('情绪分数', fontsize=11, fontweight='bold', color='purple')
        ax2.set_title('超短情绪(紫线) = 涨停数 + 百日新高数/2 + 昨日涨停表现×10', 
                     fontsize=12, fontweight='bold')
        ax2.grid(True, alpha=0.3)
        ax2.set_xticks(x_pos)
        ax2.set_xticklabels([])  # 第二个子图不显示x标签
        
        # ========== 子图3: 亏钱效应 (绿线) ==========
        ax3 = axes[2]
        ax3.plot(x_pos, df['loss_effect'], 
                color='green', linewidth=2.5, marker='^', markersize=6,
                label='Loss Effect', markerfacecolor='white')
        
        ax3.set_ylabel('亏钱效应', fontsize=11, fontweight='bold', color='green')
        ax3.set_title('亏钱效应(绿线) = 炸板率 + 2×(跌停数 + 大幅回撤)', 
                     fontsize=12, fontweight='bold')
        ax3.grid(True, alpha=0.3)
        ax3.set_xticks(x_pos)
        ax3.set_xticklabels(date_labels, rotation=45, ha='right')
        ax3.set_xlabel('日期', fontsize=11, fontweight='bold')
        
        # 添加数值标签
        for i, (_, row) in enumerate(df.iterrows()):
            ax3.annotate(f"{row['loss_effect']:.1f}", 
                        xy=(i, row['loss_effect']),
                        xytext=(0, 10), textcoords='offset points',
                        ha='center', fontsize=8, color='green', fontweight='bold',
                        bbox=dict(boxstyle='round,pad=0.2', facecolor='white', 
                                 edgecolor='green', alpha=0.8))
        
        plt.tight_layout()
        plt.subplots_adjust(top=0.95)
        
        if save_path:
            full_path = self.output_dir / save_path
            plt.savefig(full_path, dpi=150, bbox_inches='tight')
            print(f"\n[Plotter] 图表已保存: {full_path}")
        
        if show:
            plt.show()
        
        plt.close()
    
    def plot_combined_lines(self, df: pd.DataFrame, title: str = None, 
                            save_path: str = None, show: bool = False):
        """
        绘制情绪周期三线合并图 - 三条线在同一个坐标系中
        
        参数:
            df: 包含三条线数据的DataFrame
            title: 图表标题
            save_path: 保存路径
            show: 是否显示图表
        """
        if df.empty:
            print("[Plotter] 无数据可绘制")
            return
        
        fig, ax = plt.subplots(1, 1, figsize=(14, 8))
        
        if title:
            ax.set_title(title, fontsize=16, fontweight='bold', pad=20)
        
        # 创建整数索引作为x轴，只显示有数据的点
        x_pos = np.arange(len(df))
        date_labels = [d.strftime('%m-%d') for d in df['date']]
        
        # ========== 绘制三条线 ==========
        # 红线: 大盘系数
        line1, = ax.plot(x_pos, df['major_coefficient'], 
                         color='#e74c3c', linewidth=2.5, marker='o', markersize=7,
                         label='大盘系数', markerfacecolor='white', 
                         markeredgewidth=2)
        
        # 紫线: 超短情绪
        line2, = ax.plot(x_pos, df['short_term_sentiment'], 
                         color='purple', linewidth=2.5, marker='s', markersize=7,
                         label='超短情绪', markerfacecolor='white',
                         markeredgewidth=2)
        
        # 绿线: 亏钱效应
        line3, = ax.plot(x_pos, df['loss_effect'], 
                         color='green', linewidth=2.5, marker='^', markersize=7,
                         label='亏钱效应', markerfacecolor='white',
                         markeredgewidth=2)
        
        # 添加水平参考线
        ax.axhline(y=100, color='#e74c3c', linestyle='--', alpha=0.3, linewidth=1)
        ax.axhline(y=0, color='purple', linestyle='--', alpha=0.3, linewidth=1)
        
        # 设置X轴
        ax.set_xticks(x_pos)
        ax.set_xticklabels(date_labels, rotation=45, ha='right', fontsize=10)
        ax.set_xlabel('日期', fontsize=12, fontweight='bold')
        ax.set_ylabel('数值', fontsize=12, fontweight='bold')
        
        # 设置网格
        ax.grid(True, alpha=0.3, linestyle='--')
        
        # 添加图例
        ax.legend(loc='upper left', fontsize=11, framealpha=0.9)
        
        # ========== 添加数值标签 ==========
        # 大盘系数标签
        for i, (_, row) in enumerate(df.iterrows()):
            ax.annotate(f"{row['major_coefficient']:.1f}", 
                       xy=(i, row['major_coefficient']),
                       xytext=(0, 15), textcoords='offset points',
                       ha='center', fontsize=9, color='#e74c3c', fontweight='bold',
                       bbox=dict(boxstyle='round,pad=0.3', facecolor='white', 
                                edgecolor='#e74c3c', alpha=0.8))
        
        # 超短情绪标签
        for i, (_, row) in enumerate(df.iterrows()):
            ax.annotate(f"{row['short_term_sentiment']:.1f}", 
                       xy=(i, row['short_term_sentiment']),
                       xytext=(0, -20), textcoords='offset points',
                       ha='center', fontsize=8, color='purple', fontweight='bold',
                       bbox=dict(boxstyle='round,pad=0.2', facecolor='white', 
                                edgecolor='purple', alpha=0.8))
        
        # 亏钱效应标签
        for i, (_, row) in enumerate(df.iterrows()):
            ax.annotate(f"{row['loss_effect']:.1f}", 
                       xy=(i, row['loss_effect']),
                       xytext=(0, 15), textcoords='offset points',
                       ha='center', fontsize=8, color='green', fontweight='bold',
                       bbox=dict(boxstyle='round,pad=0.2', facecolor='white', 
                                edgecolor='green', alpha=0.8))
        
        # 调整布局
        plt.tight_layout()
        plt.subplots_adjust(top=0.93, bottom=0.15)
        
        # 添加公式说明
        formula_text = '红线=大盘系数(上涨/20)  紫线=涨停数+新高/2+昨涨停×10  绿线=炸板率+2×(跌停+回撤)'
        fig.text(0.5, 0.02, formula_text, ha='center', fontsize=9, 
                style='italic', color='gray')
        
        if save_path:
            full_path = self.output_dir / save_path
            plt.savefig(full_path, dpi=150, bbox_inches='tight')
            print(f"\n[Plotter] 合并图表已保存: {full_path}")
        
        if show:
            plt.show()
        
        plt.close()


def main():
    print("=" * 70)
    print("情绪周期三线图绘制 - V4 (实时计算百日新高)")
    print("=" * 70)
    
    client = TushareClient()
    start_date = '20260113'
    end_date = '20260130'
    
    print(f"\n[配置] 分析期间: {start_date} ~ {end_date}")
    print(f"[配置] 百日新高阈值: {NEW_HIGH_THRESHOLD * 100}%")
    
    # Step 1: 大盘系数
    print("\n" + "-" * 70)
    print("Step 1: 计算大盘系数 (红线)")
    print("-" * 70)
    major_calc = MajorCoefficientCalculator(client)
    df_major = major_calc.calculate_series(start_date, end_date)
    
    # Step 2: 超短情绪
    print("\n" + "-" * 70)
    print("Step 2: 计算超短情绪 (紫线)")
    print("Formula: 涨停数 + 新增百日新高(92%)/2 + 昨日涨停表现(883900)×10")
    print("-" * 70)
    short_calc = ShortTermSentimentCalculator(client)
    df_short = short_calc.calculate_series(start_date, end_date)
    
    # Step 3: 亏钱效应
    print("\n" + "-" * 70)
    print("Step 3: 计算亏钱效应 (绿线)")
    print("Formula: 炸板率 + 跌停数 + 大幅回撤数")
    print("-" * 70)
    loss_calc = LossEffectCalculator(client)
    df_loss = loss_calc.calculate_series(start_date, end_date)
    
    # Step 4: 绘制
    print("\n" + "-" * 70)
    print("Step 4: 绘制三线图")
    print("-" * 70)
    
    plotter = ThreeLineSentimentPlotter()
    df_combined = plotter.prepare_data(df_major, df_short, df_loss)
    
    print("\n数据预览:")
    print(df_combined[['trade_date', 'major_coefficient', 'short_term_sentiment', 
                       'loss_effect', 'limit_up', 'new_highs', 'yest_limit_perf']].to_string(index=False))
    
    timestamp = datetime.now().strftime('%Y%m%d_%H%M')
    plotter.plot_three_lines(
        df_combined,
        title=f"Three-Line Sentiment Cycle (V4)\n({start_date} ~ {end_date})",
        save_path=plotter.output_dir / f"three_line_v4_{timestamp}.png",
        show=False
    )
    
    # 导出数据
    output_path = plotter.output_dir / f"three_line_v4_{timestamp}.xlsx"
    with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
        df_combined.to_excel(writer, sheet_name='Data', index=False)
    print(f"\n数据已导出: {output_path}")
    
    print("\n" + "=" * 70)
    print("分析完成!")
    print("=" * 70)


if __name__ == "__main__":
    main()
