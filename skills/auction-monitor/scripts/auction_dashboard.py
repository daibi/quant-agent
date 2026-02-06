"""
竞价实时监控面板

功能：
1. 实时显示竞价关键指标
2. TOP股票滚动展示
3. 异常提醒实时推送
4. 市场情绪仪表盘

使用示例：
    python auction_dashboard.py --refresh 5
    python auction_dashboard.py --mode compact
"""

import os
import sys
import sqlite3
import argparse
import time
from datetime import datetime
from pathlib import Path
from typing import Optional, List

import pandas as pd
from colorama import init, Fore, Style, Back
from tabulate import tabulate

# 初始化colorama
init(autoreset=True)


class AuctionDashboard:
    """竞价实时监控面板"""
    
    def __init__(self, db_path: Optional[str] = None, refresh_interval: int = 5):
        """
        初始化仪表盘
        
        Args:
            db_path: 数据库路径
            refresh_interval: 刷新间隔（秒）
        """
        if db_path is None:
            project_root = Path(__file__).parent.parent.parent.parent
            db_path = project_root / "data" / "auction_data.db"
        
        self.db_path = Path(db_path)
        self.refresh_interval = refresh_interval
        self.running = False
        
        # 显示配置
        self.show_metrics = ['amount', 'bid_ask_ratio', 'price_drift']
        self.top_n = 15
        
        print(f"{Fore.GREEN}[AuctionDashboard] 初始化完成{Style.RESET_ALL}")
    
    def _clear_screen(self):
        """清屏"""
        os.system('cls' if os.name == 'nt' else 'clear')
    
    def _get_connection(self):
        """获取数据库连接"""
        return sqlite3.connect(self.db_path)
    
    def get_latest_summary(self, trade_date: str, minutes: int = 2) -> pd.DataFrame:
        """
        获取最新汇总数据
        
        Args:
            trade_date: 交易日期
            minutes: 最近几分钟
            
        Returns:
            DataFrame
        """
        try:
            with self._get_connection() as conn:
                # 获取每个股票最新的记录
                query = '''
                    SELECT ts_code, name, trade_time, auction_amount, 
                           bid_ask_ratio, price_drift, current_price, open
                    FROM auction_summary
                    WHERE trade_date = ?
                    AND trade_time >= (
                        SELECT MAX(trade_time) FROM auction_summary 
                        WHERE trade_date = ?
                    )
                    ORDER BY auction_amount DESC
                '''
                df = pd.read_sql_query(query, conn, params=(trade_date, trade_date))
                return df
        except Exception as e:
            print(f"{Fore.RED}读取数据失败: {e}{Style.RESET_ALL}")
            return pd.DataFrame()
    
    def get_market_overview(self, trade_date: str) -> dict:
        """
        获取市场概览
        
        Args:
            trade_date: 交易日期
            
        Returns:
            概览数据字典
        """
        try:
            with self._get_connection() as conn:
                # 最新状态
                query = '''
                    SELECT ts_code, price_drift, bid_ask_ratio, auction_amount
                    FROM auction_summary
                    WHERE trade_date = ?
                    AND trade_time = (
                        SELECT MAX(trade_time) FROM auction_summary 
                        WHERE trade_date = ?
                    )
                '''
                df = pd.read_sql_query(query, conn, params=(trade_date, trade_date))
                
                if df.empty:
                    return {}
                
                total = len(df)
                up = len(df[df['price_drift'] > 0])
                down = len(df[df['price_drift'] < 0])
                strong = len(df[(df['bid_ask_ratio'] > 2) & (df['price_drift'] > 2)])
                weak = len(df[(df['bid_ask_ratio'] < 0.5) & (df['price_drift'] < -2)])
                
                return {
                    'total_stocks': total,
                    'up_stocks': up,
                    'down_stocks': down,
                    'flat_stocks': total - up - down,
                    'strong_stocks': strong,
                    'weak_stocks': weak,
                    'avg_drift': df['price_drift'].mean(),
                    'total_amount': df['auction_amount'].sum(),
                    'sentiment': '乐观' if up > down else '悲观' if down > up else '中性'
                }
        except Exception as e:
            return {}
    
    def get_recent_alerts(self, trade_date: str, limit: int = 10) -> pd.DataFrame:
        """
        获取最近提醒
        
        Args:
            trade_date: 交易日期
            limit: 返回数量
            
        Returns:
            DataFrame
        """
        try:
            with self._get_connection() as conn:
                query = '''
                    SELECT alert_time, ts_code, name, alert_type, alert_msg
                    FROM auction_alerts
                    WHERE trade_date = ?
                    ORDER BY alert_time DESC
                    LIMIT ?
                '''
                return pd.read_sql_query(query, conn, params=(trade_date, limit))
        except Exception as e:
            return pd.DataFrame()
    
    def get_time_series(self, trade_date: str, ts_code: str) -> pd.DataFrame:
        """
        获取单只股票的时间序列
        
        Args:
            trade_date: 交易日期
            ts_code: 股票代码
            
        Returns:
            DataFrame
        """
        try:
            with self._get_connection() as conn:
                query = '''
                    SELECT trade_time, current_price, auction_amount, 
                           bid_ask_ratio, price_drift
                    FROM auction_summary
                    WHERE trade_date = ? AND ts_code = ?
                    ORDER BY trade_time
                '''
                return pd.read_sql_query(query, conn, params=(trade_date, ts_code))
        except Exception as e:
            return pd.DataFrame()
    
    def _format_amount(self, amount: float) -> str:
        """格式化金额显示"""
        if amount >= 1e8:
            return f"{amount/1e8:.1f}亿"
        elif amount >= 1e6:
            return f"{amount/1e6:.0f}万"
        elif amount >= 1e4:
            return f"{amount/1e4:.0f}万"
        else:
            return f"{amount:.0f}"
    
    def _color_value(self, value: float, threshold_high: float = 5, threshold_low: float = -5) -> str:
        """根据数值返回带颜色的字符串"""
        if value > threshold_high:
            return f"{Fore.RED}{value:+.2f}{Style.RESET_ALL}"
        elif value < threshold_low:
            return f"{Fore.GREEN}{value:+.2f}{Style.RESET_ALL}"
        else:
            return f"{value:+.2f}"
    
    def _color_ratio(self, ratio: float) -> str:
        """根据买/卖比返回带颜色的字符串"""
        if ratio > 3:
            return f"{Fore.RED}{ratio:.2f}{Style.RESET_ALL}"
        elif ratio < 0.5:
            return f"{Fore.GREEN}{ratio:.2f}{Style.RESET_ALL}"
        else:
            return f"{ratio:.2f}"
    
    def render_header(self, trade_date: str):
        """渲染头部"""
        current_time = datetime.now().strftime('%H:%M:%S')
        print(f"{Back.BLUE}{Fore.WHITE}{'='*70}{Style.RESET_ALL}")
        print(f"{Back.BLUE}{Fore.WHITE}  开盘竞价实时监控 Dashboard{' '*35}{current_time}{Style.RESET_ALL}")
        print(f"{Back.BLUE}{Fore.WHITE}{'='*70}{Style.RESET_ALL}")
    
    def render_market_overview(self, trade_date: str):
        """渲染市场概览"""
        overview = self.get_market_overview(trade_date)
        
        if not overview:
            print(f"\n{Fore.YELLOW}暂无数据，等待采集...{Style.RESET_ALL}\n")
            return
        
        print(f"\n{Fore.CYAN}【市场概览】{Style.RESET_ALL}")
        
        # 情绪指示器
        sentiment_color = Fore.RED if overview['sentiment'] == '乐观' else Fore.GREEN if overview['sentiment'] == '悲观' else Fore.YELLOW
        print(f"  市场情绪: {sentiment_color}{overview['sentiment']}{Style.RESET_ALL}")
        print(f"  监控股票: {overview['total_stocks']} 只")
        
        # 涨跌分布
        up_pct = overview['up_stocks'] / overview['total_stocks'] * 100 if overview['total_stocks'] > 0 else 0
        down_pct = overview['down_stocks'] / overview['total_stocks'] * 100 if overview['total_stocks'] > 0 else 0
        
        print(f"  上涨: {Fore.RED}{overview['up_stocks']} ({up_pct:.1f}%){Style.RESET_ALL}  "
              f"下跌: {Fore.GREEN}{overview['down_stocks']} ({down_pct:.1f}%){Style.RESET_ALL}  "
              f"平盘: {overview['flat_stocks']}")
        
        print(f"  强势: {Fore.RED}{overview['strong_stocks']}{Style.RESET_ALL}  "
              f"弱势: {Fore.GREEN}{overview['weak_stocks']}{Style.RESET_ALL}")
        
        print(f"  总竞价金额: {Fore.YELLOW}{self._format_amount(overview['total_amount'])}{Style.RESET_ALL}")
        print(f"  平均漂移: {self._color_value(overview['avg_drift'])}%")
    
    def render_top_stocks(self, trade_date: str):
        """渲染TOP股票"""
        df = self.get_latest_summary(trade_date)
        
        if df.empty:
            return
        
        print(f"\n{Fore.CYAN}【竞价金额 TOP {self.top_n}】{Style.RESET_ALL}")
        
        # 格式化数据
        top_df = df.head(self.top_n).copy()
        
        # 创建显示表格
        display_data = []
        for _, row in top_df.iterrows():
            display_data.append({
                '股票': f"{row['ts_code'][:6]}",
                '名称': row['name'][:4] if len(row['name']) <= 4 else row['name'][:3] + '..',
                '金额': self._format_amount(row['auction_amount']),
                '漂移%': self._color_value(row['price_drift']),
                '买/卖': self._color_ratio(row['bid_ask_ratio'])
            })
        
        if display_data:
            print(tabulate(display_data, headers='keys', tablefmt='simple', showindex=False))
    
    def render_recent_alerts(self, trade_date: str):
        """渲染最近提醒"""
        alerts = self.get_recent_alerts(trade_date, limit=8)
        
        if alerts.empty:
            print(f"\n{Fore.CYAN}【异常提醒】{Style.RESET_ALL}")
            print("  暂无提醒")
            return
        
        print(f"\n{Fore.CYAN}【异常提醒 - 最近8条】{Style.RESET_ALL}")
        
        for _, alert in alerts.iterrows():
            alert_type = alert['alert_type']
            icon = '🚀' if 'surge' in alert_type or 'strong' in alert_type else '📉'
            print(f"  {icon} {alert['alert_time']} {alert['ts_code'][:6]}: {alert['alert_msg'][:40]}")
    
    def render_time_status(self):
        """渲染时间状态"""
        now = datetime.now()
        current_time = now.strftime('%H:%M:%S')
        
        # 判断竞价阶段
        if now.hour == 9 and 15 <= now.minute < 20:
            phase = "可撤单阶段"
            phase_color = Fore.YELLOW
        elif now.hour == 9 and 20 <= now.minute < 25:
            phase = "不可撤单阶段（关键）"
            phase_color = Fore.RED
        elif now.hour == 9 and now.minute == 25:
            phase = "竞价结束"
            phase_color = Fore.GREEN
        elif now.hour < 9 or (now.hour == 9 and now.minute < 15):
            phase = "等待竞价开始"
            phase_color = Fore.CYAN
        else:
            phase = "竞价已结束"
            phase_color = Fore.WHITE
        
        print(f"\n{Fore.CYAN}【时间状态】{Style.RESET_ALL}")
        print(f"  当前时间: {current_time}")
        print(f"  竞价阶段: {phase_color}{phase}{Style.RESET_ALL}")
    
    def render_compact(self, trade_date: str):
        """紧凑模式渲染"""
        self._clear_screen()
        
        current_time = datetime.now().strftime('%H:%M:%S')
        print(f"{Fore.CYAN}竞价监控 {trade_date} {current_time}{Style.RESET_ALL}")
        print("-" * 60)
        
        # 市场概览
        overview = self.get_market_overview(trade_date)
        if overview:
            sentiment = "🟢" if overview['sentiment'] == '乐观' else "🔴" if overview['sentiment'] == '悲观' else "⚪"
            print(f"{sentiment} 市场: {overview['up_stocks']}↑ {overview['down_stocks']}↓ | "
                  f"金额: {self._format_amount(overview['total_amount'])}")
        
        # TOP5
        df = self.get_latest_summary(trade_date)
        if not df.empty:
            print("\nTOP5 竞价金额:")
            for _, row in df.head(5).iterrows():
                drift = row['price_drift']
                drift_str = f"{drift:+.1f}%"
                if drift > 5:
                    drift_str = f"{Fore.RED}{drift_str}{Style.RESET_ALL}"
                elif drift < -5:
                    drift_str = f"{Fore.GREEN}{drift_str}{Style.RESET_ALL}"
                
                print(f"  {row['ts_code'][:6]} {row['name'][:4]}: "
                      f"{self._format_amount(row['auction_amount'])} "
                      f"{drift_str}")
        
        # 最新提醒
        alerts = self.get_recent_alerts(trade_date, limit=3)
        if not alerts.empty:
            print("\n最新提醒:")
            for _, alert in alerts.iterrows():
                print(f"  {alert['alert_time']} {alert['ts_code'][:6]}: {alert['alert_msg'][:30]}")
        
        print(f"\n刷新间隔: {self.refresh_interval}秒 | 按Ctrl+C退出")
    
    def render_full(self, trade_date: str):
        """完整模式渲染"""
        self._clear_screen()
        
        self.render_header(trade_date)
        self.render_time_status()
        self.render_market_overview(trade_date)
        self.render_top_stocks(trade_date)
        self.render_recent_alerts(trade_date)
        
        print(f"\n{Fore.GREEN}{'='*70}{Style.RESET_ALL}")
        print(f"  刷新间隔: {self.refresh_interval}秒 | 按 Ctrl+C 退出")
        print(f"{Fore.GREEN}{'='*70}{Style.RESET_ALL}")
    
    def run(self, mode: str = 'full'):
        """
        运行仪表盘
        
        Args:
            mode: 显示模式 ('full' 或 'compact')
        """
        trade_date = datetime.now().strftime('%Y%m%d')
        self.running = True
        
        print(f"\n{Fore.GREEN}启动竞价监控面板...{Style.RESET_ALL}")
        print(f"{Fore.GREEN}模式: {mode}{Style.RESET_ALL}")
        print(f"{Fore.GREEN}按 Ctrl+C 退出{Style.RESET_ALL}\n")
        
        try:
            while self.running:
                if mode == 'compact':
                    self.render_compact(trade_date)
                else:
                    self.render_full(trade_date)
                
                time.sleep(self.refresh_interval)
                
        except KeyboardInterrupt:
            self.running = False
            print(f"\n{Fore.YELLOW}已退出监控面板{Style.RESET_ALL}")
    
    def show_metrics(self, metrics: List[str]):
        """
        设置显示的指标
        
        Args:
            metrics: 指标名称列表
        """
        self.show_metrics = metrics
    
    def stop(self):
        """停止仪表盘"""
        self.running = False


def main():
    """命令行入口"""
    parser = argparse.ArgumentParser(description='竞价实时监控面板')
    parser.add_argument('--db-path', type=str,
                        help='数据库路径')
    parser.add_argument('--refresh', type=int, default=5,
                        help='刷新间隔（秒），默认5')
    parser.add_argument('--mode', choices=['full', 'compact'], default='full',
                        help='显示模式: full=完整, compact=紧凑')
    parser.add_argument('--top', type=int, default=15,
                        help='显示TOP N股票，默认15')
    
    args = parser.parse_args()
    
    # 创建仪表盘
    dashboard = AuctionDashboard(
        db_path=args.db_path,
        refresh_interval=args.refresh
    )
    dashboard.top_n = args.top
    
    # 运行
    dashboard.run(mode=args.mode)


if __name__ == '__main__':
    main()
