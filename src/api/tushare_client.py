"""
Tushare 数据接口客户端
提供指数/个股日K线和个股分钟K线数据获取
"""

import os
import pandas as pd
import tushare as ts
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any


class TushareClient:
    """Tushare 数据客户端"""
    
    def __init__(self, token: Optional[str] = None):
        """
        初始化 Tushare 客户端
        
        Args:
            token: Tushare API Token，如果不提供则从环境变量读取
        """
        # 从参数或环境变量获取 token
        self.token = token or os.getenv('TUSHARE_TOKEN')
        
        if not self.token:
            raise ValueError(
                "请提供 Tushare Token！\n"
                "1. 在 .env 文件中设置 TUSHARE_TOKEN=your_token\n"
                "2. 或在初始化时传入 token 参数"
            )
        
        # 初始化 pro 接口
        self.pro = ts.pro_api(self.token)
        print("[TushareClient] Initialized successfully")
    
    def get_daily_kline(
        self,
        ts_code: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        trade_date: Optional[str] = None
    ) -> Optional[pd.DataFrame]:
        """
        获取日线行情数据（指数/个股）
        
        Args:
            ts_code: 股票代码（如 '000001.SH' 上证指数，'000001.SZ' 平安银行）
            start_date: 开始日期 (YYYYMMDD)
            end_date: 结束日期 (YYYYMMDD)
            trade_date: 特定交易日期 (YYYYMMDD)，与 start_date/end_date 互斥
            
        Returns:
            DataFrame: 包含以下字段
                - ts_code: 股票代码
                - trade_date: 交易日期
                - open: 开盘价
                - high: 最高价
                - low: 最低价
                - close: 收盘价
                - pre_close: 昨收价
                - change: 涨跌额
                - pct_chg: 涨跌幅 (%)
                - vol: 成交量（手）
                - amount: 成交额（千元）
        """
        try:
            params = {'ts_code': ts_code}
            
            if trade_date:
                params['trade_date'] = trade_date
            else:
                if start_date:
                    params['start_date'] = start_date
                if end_date:
                    params['end_date'] = end_date
            
            df = self.pro.daily(**params)
            
            if df is not None and not df.empty:
                df = df.sort_values('trade_date')
                print(f"[Daily] {ts_code}: {len(df)} records")
                return df
            else:
                print(f"[Daily] {ts_code}: No data returned")
                return None
                
        except Exception as e:
            print(f"[Daily] Error: {e}")
            return None
    
    def get_minute_kline(
        self,
        ts_code: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        freq: str = '1min'
    ) -> Optional[pd.DataFrame]:
        """
        获取个股分钟级 K 线数据
        
        注意：需要 Tushare 积分权限，具体请参考官方文档
        
        Args:
            ts_code: 股票代码（如 '000001.SZ'）
            start_date: 开始日期时间 (YYYYMMDDHHMMSS)
            end_date: 结束日期时间 (YYYYMMDDHHMMSS)
            freq: 分钟频率，可选 '1min', '5min', '15min', '30min', '60min'
            
        Returns:
            DataFrame: 分钟级行情数据
        """
        try:
            # 使用 pro_bar 获取分钟数据（需要相应权限）
            freq_map = {
                '1min': '1MIN',
                '5min': '5MIN', 
                '15min': '15MIN',
                '30min': '30MIN',
                '60min': '60MIN'
            }
            
            freq_value = freq_map.get(freq, '1MIN')
            
            df = ts.pro_bar(
                pro_api=self.pro,
                ts_code=ts_code,
                freq=freq_value,
                start_date=start_date,
                end_date=end_date
            )
            
            if df is not None and not df.empty:
                df = df.sort_values('trade_time' if 'trade_time' in df.columns else 'trade_date')
                print(f"[Minute] {ts_code} {freq}: {len(df)} records")
                return df
            else:
                print(f"[Minute] {ts_code}: No data (may need higher permission)")
                return None
                
        except Exception as e:
            print(f"[Minute] Error: {e}")
            return None
    
    def get_index_daily(
        self,
        ts_code: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> Optional[pd.DataFrame]:
        """
        获取指数日线行情（专用接口）
        
        Args:
            ts_code: 指数代码（如 '000001.SH' 上证指数，'399001.SZ' 深证成指）
            start_date: 开始日期 (YYYYMMDD)
            end_date: 结束日期 (YYYYMMDD)
            
        Returns:
            DataFrame: 指数日线数据
        """
        try:
            params = {'ts_code': ts_code}
            
            if start_date:
                params['start_date'] = start_date
            if end_date:
                params['end_date'] = end_date
            
            df = self.pro.index_daily(**params)
            
            if df is not None and not df.empty:
                df = df.sort_values('trade_date')
                print(f"[Index] {ts_code}: {len(df)} records")
                return df
            else:
                print(f"[Index] {ts_code}: No data returned")
                return None
                
        except Exception as e:
            print(f"[Index] Error: {e}")
            return None
    
    def get_stock_list(self, exchange: str = '', list_status: str = 'L') -> Optional[pd.DataFrame]:
        """
        获取股票基础列表
        
        Args:
            exchange: 交易所代码（SSE/SZSE）
            list_status: 上市状态（L-上市，D-退市，P-暂停上市）
            
        Returns:
            DataFrame: 股票列表
        """
        try:
            df = self.pro.stock_basic(
                exchange=exchange,
                list_status=list_status,
                fields='ts_code,symbol,name,area,industry,list_date'
            )
            print(f"[StockList] {len(df)} stocks")
            return df
        except Exception as e:
            print(f"[StockList] Error: {e}")
            return None


# 便捷函数
def create_client(token: Optional[str] = None) -> TushareClient:
    """创建 Tushare 客户端的便捷函数"""
    return TushareClient(token)


if __name__ == "__main__":
    # 加载环境变量
    from dotenv import load_dotenv
    load_dotenv()
    
    # 测试代码
    print("Tushare Client Test")
    print("-" * 50)
    
    try:
        client = create_client()
        
        # 测试获取上证指数日线
        print("\n[Test 1] Get Index Daily:")
        df_index = client.get_index_daily(
            ts_code='000001.SH',
            start_date='20260101',
            end_date='20260131'
        )
        if df_index is not None:
            print(df_index.head())
        
        # 测试获取个股日线
        print("\n[Test 2] Get Stock Daily:")
        df_stock = client.get_daily_kline(
            ts_code='000001.SZ',
            start_date='20260101',
            end_date='20260131'
        )
        if df_stock is not None:
            print(df_stock.head())
            
    except Exception as e:
        print(f"Test failed: {e}")
