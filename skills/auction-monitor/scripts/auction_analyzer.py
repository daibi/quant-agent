"""
竞价数据分析器

功能：
1. 分析历史竞价数据
2. 计算竞价指标统计
3. 检测竞价模式
4. 生成分析报告

使用示例：
    python auction_analyzer.py --date 20260204 --top 20
    python auction_analyzer.py --mode trend --stocks "000001.SZ,000002.SZ"
"""

import os
import sys
import sqlite3
import argparse
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Optional, Callable
import json

import pandas as pd
import numpy as np
from colorama import init, Fore, Style
from tabulate import tabulate

# 初始化colorama
init(autoreset=True)


class AuctionAnalyzer:
    """竞价数据分析器"""
    
    def __init__(self, db_path: Optional[str] = None):
        """
        初始化分析器
        
        Args:
            db_path: 数据库路径
        """
        if db_path is None:
            project_root = Path(__file__).parent.parent.parent.parent
            db_path = project_root / "data" / "auction_data.db"
        
        self.db_path = Path(db_path)
        
        # 自定义指标注册表
        self.custom_indicators: Dict[str, Callable] = {}
        
        # 提醒规则
        self.alert_rules: List[Dict] = []
        
        print(f"{Fore.GREEN}[AuctionAnalyzer] 初始化完成{Style.RESET_ALL}")
    
    def _get_connection(self):
        """获取数据库连接"""
        return sqlite3.connect(self.db_path)
    
    def load_auction_data(self, trade_date: str, ts_code: Optional[str] = None) -> pd.DataFrame:
        """
        加载竞价数据
        
        Args:
            trade_date: 交易日期 (YYYYMMDD)
            ts_code: 指定股票代码，None则加载全部
            
        Returns:
            DataFrame
        """
        with self._get_connection() as conn:
            if ts_code:
                query = '''
                    SELECT * FROM auction_summary
                    WHERE trade_date = ? AND ts_code = ?
                    ORDER BY trade_time
                '''
                df = pd.read_sql_query(query, conn, params=(trade_date, ts_code))
            else:
                query = '''
                    SELECT * FROM auction_summary
                    WHERE trade_date = ?
                    ORDER BY ts_code, trade_time
                '''
                df = pd.read_sql_query(query, conn, params=(trade_date,))
        
        return df
    
    def load_alerts(self, trade_date: str, alert_type: Optional[str] = None) -> pd.DataFrame:
        """
        加载异常提醒记录
        
        Args:
            trade_date: 交易日期
            alert_type: 提醒类型，None则加载全部
            
        Returns:
            DataFrame
        """
        with self._get_connection() as conn:
            if alert_type:
                query = '''
                    SELECT * FROM auction_alerts
                    WHERE trade_date = ? AND alert_type = ?
                    ORDER BY alert_time
                '''
                df = pd.read_sql_query(query, conn, params=(trade_date, alert_type))
            else:
                query = '''
                    SELECT * FROM auction_alerts
                    WHERE trade_date = ?
                    ORDER BY alert_time
                '''
                df = pd.read_sql_query(query, conn, params=(trade_date,))
        
        return df
    
    def get_top_by_amount(self, trade_date: str, top_n: int = 20) -> pd.DataFrame:
        """
        获取竞价金额TOP股票
        
        Args:
            trade_date: 交易日期
            top_n: 返回数量
            
        Returns:
            DataFrame
        """
        df = self.load_auction_data(trade_date)
        if df.empty:
            return df
        
        # 取每只股票最后一条记录（9:25的最终状态）
        latest = df.sort_values('trade_time').groupby('ts_code').last().reset_index()
        
        # 按竞价金额排序
        top = latest.nlargest(top_n, 'auction_amount')
        
        return top[['ts_code', 'name', 'auction_amount', 'bid_ask_ratio', 
                    'price_drift', 'current_price', 'open']]
    
    def get_strong_auction_stocks(self, trade_date: str, 
                                   min_amount: float = 10000000,
                                   min_ratio: float = 2.0) -> pd.DataFrame:
        """
        获取强势竞价股票
        
        Args:
            trade_date: 交易日期
            min_amount: 最小竞价金额
            min_ratio: 最小买/卖比
            
        Returns:
            DataFrame
        """
        df = self.load_auction_data(trade_date)
        if df.empty:
            return df
        
        # 取每只股票最后一条记录
        latest = df.sort_values('trade_time').groupby('ts_code').last().reset_index()
        
        # 筛选强势股票
        strong = latest[
            (latest['auction_amount'] >= min_amount) &
            (latest['bid_ask_ratio'] >= min_ratio) &
            (latest['price_drift'] > 0)
        ].copy()
        
        # 按竞价强度排序
        strong['strength_score'] = (
            strong['bid_ask_ratio'] * 0.4 +
            (strong['auction_amount'] / 1e7) * 0.3 +
            strong['price_drift'] * 0.3
        )
        
        return strong.sort_values('strength_score', ascending=False)
    
    def analyze_auction_trend(self, trade_date: str, ts_code: str) -> Dict:
        """
        分析单只股票的竞价走势
        
        Args:
            trade_date: 交易日期
            ts_code: 股票代码
            
        Returns:
            分析结果字典
        """
        df = self.load_auction_data(trade_date, ts_code)
        if df.empty:
            return {}
        
        df = df.sort_values('trade_time')
        
        # 基础统计
        result = {
            'ts_code': ts_code,
            'name': df['name'].iloc[0] if 'name' in df.columns else ts_code,
            'trade_date': trade_date,
            'data_points': len(df),
            'start_price': df['current_price'].iloc[0],
            'end_price': df['current_price'].iloc[-1],
            'max_price': df['current_price'].max(),
            'min_price': df['current_price'].min(),
            'total_amount': df['auction_amount'].max(),  # 累计金额
            'final_bid_ask_ratio': df['bid_ask_ratio'].iloc[-1],
            'final_price_drift': df['price_drift'].iloc[-1],
        }
        
        # 计算价格变化率
        result['price_change_pct'] = (
            (result['end_price'] - result['start_price']) / result['start_price'] * 100
            if result['start_price'] > 0 else 0
        )
        
        # 判断趋势类型
        if result['final_price_drift'] > 5:
            result['trend_type'] = '强势高开'
        elif result['final_price_drift'] > 2:
            result['trend_type'] = '温和高开'
        elif result['final_price_drift'] > -2:
            result['trend_type'] = '平开'
        elif result['final_price_drift'] > -5:
            result['trend_type'] = '温和低开'
        else:
            result['trend_type'] = '弱势低开'
        
        # 判断买盘强度
        if result['final_bid_ask_ratio'] > 5:
            result['strength'] = '极强'
        elif result['final_bid_ask_ratio'] > 2:
            result['strength'] = '较强'
        elif result['final_bid_ask_ratio'] > 1:
            result['strength'] = '平衡'
        else:
            result['strength'] = '弱势'
        
        return result
    
    def analyze_market_sentiment(self, trade_date: str) -> Dict:
        """
        分析市场整体竞价情绪
        
        Args:
            trade_date: 交易日期
            
        Returns:
            情绪分析结果
        """
        df = self.load_auction_data(trade_date)
        if df.empty:
            return {}
        
        # 取每只股票最后一条记录
        latest = df.sort_values('trade_time').groupby('ts_code').last().reset_index()
        
        total_stocks = len(latest)
        
        # 计算统计指标
        sentiment = {
            'trade_date': trade_date,
            'total_stocks': total_stocks,
            'avg_price_drift': latest['price_drift'].mean(),
            'avg_bid_ask_ratio': latest['bid_ask_ratio'].mean(),
            'total_auction_amount': latest['auction_amount'].sum(),
            
            # 涨跌分布
            'up_stocks': len(latest[latest['price_drift'] > 0]),
            'down_stocks': len(latest[latest['price_drift'] < 0]),
            'flat_stocks': len(latest[latest['price_drift'] == 0]),
            
            # 强度分布
            'strong_stocks': len(latest[
                (latest['bid_ask_ratio'] > 2) & (latest['price_drift'] > 2)
            ]),
            'weak_stocks': len(latest[
                (latest['bid_ask_ratio'] < 0.5) & (latest['price_drift'] < -2)
            ]),
        }
        
        # 计算市场情绪得分 (0-100)
        up_ratio = sentiment['up_stocks'] / total_stocks if total_stocks > 0 else 0
        strong_ratio = sentiment['strong_stocks'] / total_stocks if total_stocks > 0 else 0
        
        sentiment['sentiment_score'] = (
            up_ratio * 40 +
            strong_ratio * 40 +
            min(sentiment['avg_price_drift'] / 5, 10) * 2
        )
        
        # 情绪标签
        score = sentiment['sentiment_score']
        if score >= 70:
            sentiment['sentiment_label'] = '极度乐观'
        elif score >= 55:
            sentiment['sentiment_label'] = '乐观'
        elif score >= 45:
            sentiment['sentiment_label'] = '中性'
        elif score >= 30:
            sentiment['sentiment_label'] = '悲观'
        else:
            sentiment['sentiment_label'] = '极度悲观'
        
        return sentiment
    
    def find_auction_patterns(self, trade_date: str) -> List[Dict]:
        """
        发现竞价模式
        
        Args:
            trade_date: 交易日期
            
        Returns:
            模式列表
        """
        df = self.load_auction_data(trade_date)
        if df.empty:
            return []
        
        patterns = []
        
        # 按股票分组分析
        for ts_code, group in df.groupby('ts_code'):
            group = group.sort_values('trade_time')
            if len(group) < 3:
                continue
            
            prices = group['current_price'].values
            amounts = group['auction_amount'].values
            ratios = group['bid_ask_ratio'].values
            
            # 模式1: 竞价抢筹（最后1分钟价格跳升）
            if len(prices) >= 2 and prices[-1] > prices[-2] * 1.02:
                if amounts[-1] > amounts[-2] * 1.5:  # 放量
                    patterns.append({
                        'ts_code': ts_code,
                        'name': group['name'].iloc[-1] if 'name' in group.columns else ts_code,
                        'pattern': '竞价抢筹',
                        'desc': f"最后1分钟价格跳升{(prices[-1]/prices[-2]-1)*100:.1f}%，放量{(amounts[-1]/amounts[-2]-1)*100:.0f}%"
                    })
            
            # 模式2: 竞价打压（最后1分钟价格跳水）
            if len(prices) >= 2 and prices[-1] < prices[-2] * 0.98:
                patterns.append({
                    'ts_code': ts_code,
                    'name': group['name'].iloc[-1] if 'name' in group.columns else ts_code,
                    'pattern': '竞价打压',
                    'desc': f"最后1分钟价格下跌{(1-prices[-1]/prices[-2])*100:.1f}%"
                })
            
            # 模式3: 持续吸筹（买盘持续大于卖盘）
            if ratios.mean() > 3 and all(r > 2 for r in ratios[-3:]):
                patterns.append({
                    'ts_code': ts_code,
                    'name': group['name'].iloc[-1] if 'name' in group.columns else ts_code,
                    'pattern': '持续吸筹',
                    'desc': f"竞价全程买盘占优，平均买/卖比{ratios.mean():.1f}"
                })
            
            # 模式4: 对倒出货（买卖盘都很大但价格不涨）
            if ratios.iloc[-1] < 1.5 and ratios.iloc[-1] > 0.7 and amounts[-1] > 5000000:
                price_change = abs(prices[-1] - prices[0]) / prices[0]
                if price_change < 0.01:  # 价格几乎没变
                    patterns.append({
                        'ts_code': ts_code,
                        'name': group['name'].iloc[-1] if 'name' in group.columns else ts_code,
                        'pattern': '对倒出货嫌疑',
                        'desc': f"竞价放量但价格 stagnant，金额{amounts[-1]/1e6:.0f}万"
                    })
        
        return patterns
    
    def register_indicator(self, name: str, func: Callable):
        """
        注册自定义指标
        
        Args:
            name: 指标名称
            func: 计算函数
        """
        self.custom_indicators[name] = func
        print(f"{Fore.GREEN}[AuctionAnalyzer] 注册指标: {name}{Style.RESET_ALL}")
    
    def add_alert_rule(self, name: str, condition: Callable, callback: Callable):
        """
        添加自定义提醒规则
        
        Args:
            name: 规则名称
            condition: 条件函数，接收summary返回bool
            callback: 触发时的回调函数
        """
        self.alert_rules.append({
            'name': name,
            'condition': condition,
            'callback': callback
        })
        print(f"{Fore.GREEN}[AuctionAnalyzer] 添加规则: {name}{Style.RESET_ALL}")
    
    def run_analysis(self, trade_date: str):
        """
        执行完整分析流程
        
        Args:
            trade_date: 交易日期
        """
        print(f"\n{Fore.GREEN}{'='*60}{Style.RESET_ALL}")
        print(f"{Fore.GREEN}竞价数据分析报告 - {trade_date}{Style.RESET_ALL}")
        print(f"{Fore.GREEN}{'='*60}{Style.RESET_ALL}\n")
        
        # 1. 市场整体情绪
        print(f"{Fore.CYAN}【市场整体情绪】{Style.RESET_ALL}")
        sentiment = self.analyze_market_sentiment(trade_date)
        if sentiment:
            print(f"  情绪得分: {sentiment['sentiment_score']:.1f}/100 ({sentiment['sentiment_label']})")
            print(f"  上涨股票: {sentiment['up_stocks']}/{sentiment['total_stocks']}")
            print(f"  强势股票: {sentiment['strong_stocks']}")
            print(f"  弱势股票: {sentiment['weak_stocks']}")
            print(f"  总竞价金额: {sentiment['total_auction_amount']/1e8:.2f}亿")
            print(f"  平均价格漂移: {sentiment['avg_price_drift']:.2f}%")
        
        # 2. 竞价金额TOP20
        print(f"\n{Fore.CYAN}【竞价金额 TOP 20】{Style.RESET_ALL}")
        top_amount = self.get_top_by_amount(trade_date, 20)
        if not top_amount.empty:
            # 格式化金额显示
            top_amount['amount_wan'] = (top_amount['auction_amount'] / 10000).round(0).astype(int)
            display_df = top_amount[['ts_code', 'name', 'amount_wan', 'price_drift', 'bid_ask_ratio']]
            display_df.columns = ['股票代码', '名称', '竞价金额(万)', '价格漂移%', '买/卖比']
            print(tabulate(display_df, headers='keys', tablefmt='simple', showindex=False))
        
        # 3. 强势竞价股票
        print(f"\n{Fore.CYAN}【强势竞价股票】(金额>1000万, 买/卖比>2){Style.RESET_ALL}")
        strong = self.get_strong_auction_stocks(trade_date)
        if not strong.empty:
            strong['amount_wan'] = (strong['auction_amount'] / 10000).round(0).astype(int)
            display_df = strong[['ts_code', 'name', 'amount_wan', 'price_drift', 'bid_ask_ratio', 'strength_score']].head(15)
            display_df.columns = ['股票代码', '名称', '竞价金额(万)', '价格漂移%', '买/卖比', '强度分']
            print(tabulate(display_df, headers='keys', tablefmt='simple', showindex=False))
        
        # 4. 竞价模式识别
        print(f"\n{Fore.CYAN}【竞价模式识别】{Style.RESET_ALL}")
        patterns = self.find_auction_patterns(trade_date)
        if patterns:
            pattern_df = pd.DataFrame(patterns)
            # 按模式类型分组统计
            pattern_counts = pattern_df['pattern'].value_counts()
            print("模式分布:")
            for pattern, count in pattern_counts.items():
                print(f"  {pattern}: {count}只")
            
            # 显示具体股票
            print("\n详情:")
            for p in patterns[:10]:  # 只显示前10个
                print(f"  {p['ts_code']} {p['name']}: {p['pattern']} - {p['desc']}")
        else:
            print("  未发现明显模式")
        
        # 5. 异常提醒汇总
        print(f"\n{Fore.CYAN}【异常提醒汇总】{Style.RESET_ALL}")
        alerts = self.load_alerts(trade_date)
        if not alerts.empty:
            alert_counts = alerts['alert_type'].value_counts()
            print("提醒类型分布:")
            for alert_type, count in alert_counts.items():
                type_names = {
                    'price_surge': '价格异动',
                    'strong_bid': '强势竞价',
                    'price_drop': '竞价下跌'
                }
                print(f"  {type_names.get(alert_type, alert_type)}: {count}次")
            
            print("\n最新提醒:")
            recent = alerts.tail(10)
            for _, alert in recent.iterrows():
                print(f"  {alert['alert_time']} {alert['ts_code']}: {alert['alert_msg']}")
        else:
            print("  无异常提醒")
        
        print(f"\n{Fore.GREEN}{'='*60}{Style.RESET_ALL}\n")


def main():
    """命令行入口"""
    parser = argparse.ArgumentParser(description='竞价数据分析器')
    parser.add_argument('--date', type=str, 
                        default=datetime.now().strftime('%Y%m%d'),
                        help='分析日期 (YYYYMMDD)，默认今天')
    parser.add_argument('--db-path', type=str, 
                        help='数据库路径')
    parser.add_argument('--top', type=int, default=20,
                        help='显示TOP N，默认20')
    parser.add_argument('--mode', choices=['summary', 'trend', 'pattern'], 
                        default='summary',
                        help='分析模式')
    parser.add_argument('--stocks', type=str,
                        help='指定股票代码分析趋势，逗号分隔')
    
    args = parser.parse_args()
    
    # 创建分析器
    analyzer = AuctionAnalyzer(db_path=args.db_path)
    
    if args.mode == 'summary':
        # 完整分析报告
        analyzer.run_analysis(args.date)
    
    elif args.mode == 'trend' and args.stocks:
        # 单只股票趋势分析
        stocks = [s.strip() for s in args.stocks.split(',')]
        print(f"\n{Fore.CYAN}【单股竞价趋势分析】{Style.RESET_ALL}\n")
        for ts_code in stocks:
            result = analyzer.analyze_auction_trend(args.date, ts_code)
            if result:
                print(f"股票: {result['ts_code']} {result['name']}")
                print(f"  趋势类型: {result['trend_type']}")
                print(f"  买盘强度: {result['strength']}")
                print(f"  价格漂移: {result['final_price_drift']:.2f}%")
                print(f"  买/卖比: {result['final_bid_ask_ratio']:.2f}")
                print(f"  竞价金额: {result['total_amount']/1e6:.0f}万")
                print()
    
    elif args.mode == 'pattern':
        # 模式识别
        patterns = analyzer.find_auction_patterns(args.date)
        if patterns:
            print(f"\n{Fore.CYAN}发现 {len(patterns)} 个竞价模式:{Style.RESET_ALL}\n")
            for p in patterns:
                print(f"{p['ts_code']} {p['name']}: {p['pattern']}")
                print(f"  {p['desc']}\n")
        else:
            print("未发现明显模式")


if __name__ == '__main__':
    main()
