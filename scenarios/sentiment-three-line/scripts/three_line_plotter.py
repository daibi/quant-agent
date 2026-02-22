#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
情绪周期三线图绘制模块 (场景层)

功能：
1. 绘制三线分开图（大盘系数、超短情绪、亏钱效应分别显示）
2. 绘制三线合并图（三条线在同一坐标系）

依赖：matplotlib, seaborn, pandas
"""

import sys
from pathlib import Path
from typing import Optional, Dict
from datetime import datetime

import pandas as pd
import numpy as np

# 设置 matplotlib 中文字体 - 必须在导入 seaborn 之前设置
import matplotlib
matplotlib.use('Agg')  # 非交互式后端
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm

# 设置字体（与 src/data/three_line_sentiment.py 相同配置）
plt.rcParams['font.sans-serif'] = ['SimHei', 'DejaVu Sans', 'Arial Unicode MS']
plt.rcParams['axes.unicode_minus'] = False

# 导入 seaborn 并在设置字体之后
import seaborn as sns
sns.set_style("whitegrid")
sns.set_context("notebook", font_scale=1.1)

# 再次设置字体（防止 seaborn 覆盖）
plt.rcParams['font.sans-serif'] = ['SimHei', 'DejaVu Sans', 'Arial Unicode MS']
plt.rcParams['axes.unicode_minus'] = False


class ThreeLinePlotter:
    """
    情绪周期三线图绘制器
    
    绘制情绪周期三线图，支持分开显示和合并显示两种模式。
    """
    
    def __init__(self, output_dir: Optional[str] = None):
        """
        初始化
        
        Args:
            output_dir: 输出目录，默认使用场景目录下的 output/
        """
        if output_dir is None:
            self.output_dir = Path(__file__).parent.parent / "output"
        else:
            self.output_dir = Path(output_dir)
        
        self.output_dir.mkdir(parents=True, exist_ok=True)
    
    def _prepare_data(self, df: pd.DataFrame) -> pd.DataFrame:
        """准备绘图数据"""
        df = df.copy()
        
        # 确保日期列存在
        if 'date' not in df.columns and 'trade_date' in df.columns:
            df['date'] = pd.to_datetime(df['trade_date'], format='%Y%m%d')
        
        # 确保数值列为float类型
        numeric_cols = ['major_coefficient', 'short_term_sentiment', 'loss_effect']
        for col in numeric_cols:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors='coerce')
        
        return df.sort_values('date')
    
    def plot_three_lines_separate(
        self,
        df: pd.DataFrame,
        title: Optional[str] = None,
        save_path: Optional[str] = None,
        show: bool = False
    ) -> Path:
        """
        绘制三线分开图
        
        Args:
            df: 包含三线数据的DataFrame
            title: 图表标题
            save_path: 保存路径（相对于output_dir）
            show: 是否显示图表
            
        Returns:
            保存的文件路径
        """
        df = self._prepare_data(df)
        
        if df.empty:
            print("[Plotter] No data to plot")
            return None
        
        # 创建三个子图
        fig, axes = plt.subplots(3, 1, figsize=(14, 12), 
                                  gridspec_kw={'height_ratios': [1, 1, 1]})
        
        # 准备X轴数据
        x_pos = np.arange(len(df))
        date_labels = [d.strftime('%m-%d') for d in df['date']]
        
        # ========== 子图1: 大盘系数 (红线) ==========
        ax1 = axes[0]
        ax1.plot(x_pos, df['major_coefficient'], 
                color='#e74c3c', linewidth=2.5, marker='o', markersize=6,
                label='大盘系数', markerfacecolor='white', markeredgewidth=2)
        ax1.axhline(y=100, color='red', linestyle='--', alpha=0.5, linewidth=1)
        
        ax1.set_ylabel('大盘系数', fontsize=12, fontweight='bold', color='#e74c3c')
        ax1.set_title('大盘系数(红线) = 上涨家数 / 20', fontsize=13, fontweight='bold')
        ax1.grid(True, alpha=0.3)
        ax1.set_xticks(x_pos)
        ax1.set_xticklabels([])
        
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
                label='超短情绪', markerfacecolor='white', markeredgewidth=2)
        ax2.axhline(y=0, color='gray', linestyle='--', alpha=0.3, linewidth=1)
        
        # 自动调整Y轴范围
        if not df['short_term_sentiment'].isna().all():
            y_min = df['short_term_sentiment'].min()
            y_max = df['short_term_sentiment'].max()
            margin = (y_max - y_min) * 0.1 if y_max != y_min else 10
            ax2.set_ylim(y_min - margin, y_max + margin)
        
        ax2.set_ylabel('超短情绪', fontsize=12, fontweight='bold', color='purple')
        ax2.set_title('超短情绪(紫线) = 涨停数 + 百日新高/2 + 昨日涨停表现×10', fontsize=13, fontweight='bold')
        ax2.grid(True, alpha=0.3)
        ax2.set_xticks(x_pos)
        ax2.set_xticklabels([])
        
        # 添加数值标签
        for i, (_, row) in enumerate(df.iterrows()):
            ax2.annotate(f"{row['short_term_sentiment']:.1f}", 
                        xy=(i, row['short_term_sentiment']),
                        xytext=(0, 10), textcoords='offset points',
                        ha='center', fontsize=9, color='purple', fontweight='bold',
                        bbox=dict(boxstyle='round,pad=0.3', facecolor='white', 
                                 edgecolor='purple', alpha=0.8))
        
        # ========== 子图3: 亏钱效应 (绿线) ==========
        ax3 = axes[2]
        ax3.plot(x_pos, df['loss_effect'], 
                color='green', linewidth=2.5, marker='^', markersize=6,
                label='亏钱效应', markerfacecolor='white', markeredgewidth=2)
        
        ax3.set_ylabel('亏钱效应', fontsize=12, fontweight='bold', color='green')
        ax3.set_title('亏钱效应(绿线) = 炸板率 + 2×(跌停数 + 大幅回撤)', fontsize=13, fontweight='bold')
        ax3.grid(True, alpha=0.3)
        ax3.set_xticks(x_pos)
        ax3.set_xticklabels(date_labels, rotation=45, ha='right')
        ax3.set_xlabel('日期', fontsize=12, fontweight='bold')
        
        # 添加数值标签
        for i, (_, row) in enumerate(df.iterrows()):
            ax3.annotate(f"{row['loss_effect']:.1f}", 
                        xy=(i, row['loss_effect']),
                        xytext=(0, 10), textcoords='offset points',
                        ha='center', fontsize=9, color='green', fontweight='bold',
                        bbox=dict(boxstyle='round,pad=0.3', facecolor='white', 
                                 edgecolor='green', alpha=0.8))
        
        # 设置总标题
        if title:
            fig.suptitle(title, fontsize=16, fontweight='bold', y=0.995)
        
        plt.tight_layout()
        plt.subplots_adjust(top=0.95)
        
        # 保存图表
        if save_path is None:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            save_path = self.output_dir / f"three_line_separate_{timestamp}.png"
        else:
            save_path = self.output_dir / save_path
        
        plt.savefig(save_path, dpi=150, bbox_inches='tight', facecolor='white')
        print(f"[Plotter] Separate chart saved: {save_path}")
        
        if show:
            plt.show()
        
        plt.close()
        return Path(save_path)
    
    def plot_three_lines_combined(
        self,
        df: pd.DataFrame,
        title: Optional[str] = None,
        save_path: Optional[str] = None,
        show: bool = False,
        show_sh_index: bool = True
    ) -> Path:
        """
        绘制三线合并图（支持上证指数副坐标系）
        
        Args:
            df: 包含三线数据的DataFrame
            title: 图表标题
            save_path: 保存路径（相对于output_dir）
            show: 是否显示图表
            show_sh_index: 是否显示上证指数
            
        Returns:
            保存的文件路径
        """
        df = self._prepare_data(df)
        
        if df.empty:
            print("[Plotter] No data to plot")
            return None
        
        fig, ax = plt.subplots(1, 1, figsize=(14, 8))
        
        # 准备X轴数据
        x_pos = np.arange(len(df))
        date_labels = [d.strftime('%m-%d') for d in df['date']]
        
        # ========== 绘制三条线（主坐标系）==========
        # 红线: 大盘系数
        line1, = ax.plot(x_pos, df['major_coefficient'], 
                         color='#e74c3c', linewidth=2.5, marker='o', markersize=7,
                         label='大盘系数(红线=上涨/20)', markerfacecolor='white', 
                         markeredgewidth=2)
        
        # 紫线: 超短情绪
        line2, = ax.plot(x_pos, df['short_term_sentiment'], 
                         color='purple', linewidth=2.5, marker='s', markersize=7,
                         label='超短情绪(紫线=涨停+新高/2+昨涨停×10)', markerfacecolor='white',
                         markeredgewidth=2)
        
        # 绿线: 亏钱效应
        line3, = ax.plot(x_pos, df['loss_effect'], 
                         color='green', linewidth=2.5, marker='^', markersize=7,
                         label='亏钱效应(绿线=炸板率+2×跌停+2×回撤)', markerfacecolor='white',
                         markeredgewidth=2)
        
        # 添加水平参考线
        ax.axhline(y=100, color='#e74c3c', linestyle='--', alpha=0.3, linewidth=1)
        ax.axhline(y=0, color='purple', linestyle='--', alpha=0.3, linewidth=1)
        
        # 设置X轴
        ax.set_xticks(x_pos)
        ax.set_xticklabels(date_labels, rotation=45, ha='right', fontsize=10)
        ax.set_xlabel('日期', fontsize=12, fontweight='bold')
        ax.set_ylabel('情绪指标数值', fontsize=12, fontweight='bold', color='#333333')
        
        # 设置网格
        ax.grid(True, alpha=0.3, linestyle='--')
        
        # ========== 添加上证指数（副坐标系）==========
        if show_sh_index and 'sh_close' in df.columns and not df['sh_close'].isna().all():
            ax2 = ax.twinx()
            
            # 上证指数 - 使用灰色虚线，不喧宾夺主
            line4, = ax2.plot(x_pos, df['sh_close'], 
                              color='#888888', linewidth=1.5, linestyle='--',
                              marker='.', markersize=4,
                              label='上证指数', alpha=0.7)
            
            # 设置副坐标轴样式
            ax2.set_ylabel('上证指数', fontsize=11, fontweight='bold', color='#666666')
            ax2.tick_params(axis='y', labelcolor='#666666', labelsize=9)
            ax2.ticklabel_format(axis='y', style='plain', useOffset=False)
            
            # 添加图例（合并主副坐标系的图例）
            lines = [line1, line2, line3, line4]
            labels = [l.get_label() for l in lines]
            ax.legend(lines, labels, loc='upper left', fontsize=10, framealpha=0.9)
        else:
            # 添加上证指数说明（如果数据不可用）
            if show_sh_index:
                ax.text(0.02, 0.98, '（上证指数数据未缓存）', 
                       transform=ax.transAxes, fontsize=9, color='#999999',
                       verticalalignment='top')
            
            # 只添加情绪指标图例
            ax.legend(loc='upper left', fontsize=11, framealpha=0.9)
        
        # 设置标题
        if title:
            ax.set_title(title, fontsize=16, fontweight='bold', pad=20)
        
        # ========== 添加数值标签（只给情绪指标）==========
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
                       ha='center', fontsize=9, color='purple', fontweight='bold',
                       bbox=dict(boxstyle='round,pad=0.3', facecolor='white', 
                                edgecolor='purple', alpha=0.8))
        
        # 亏钱效应标签
        for i, (_, row) in enumerate(df.iterrows()):
            ax.annotate(f"{row['loss_effect']:.1f}", 
                       xy=(i, row['loss_effect']),
                       xytext=(0, 15), textcoords='offset points',
                       ha='center', fontsize=9, color='green', fontweight='bold',
                       bbox=dict(boxstyle='round,pad=0.3', facecolor='white', 
                                edgecolor='green', alpha=0.8))
        
        # 调整布局
        plt.tight_layout()
        plt.subplots_adjust(top=0.93, bottom=0.15, right=0.88 if show_sh_index else 0.95)
        
        # 添加公式说明
        fig.text(0.5, 0.02, 
                '红线=大盘系数(上涨/20)  紫线=涨停数+新高/2+昨涨停×10  绿线=炸板率+2×(跌停+回撤)  灰线=上证指数',
                ha='center', fontsize=9, style='italic', color='gray')
        
        # 保存图表
        if save_path is None:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            save_path = self.output_dir / f"three_line_combined_{timestamp}.png"
        else:
            save_path = self.output_dir / save_path
        
        plt.savefig(save_path, dpi=150, bbox_inches='tight', facecolor='white')
        print(f"[Plotter] Combined chart saved: {save_path}")
        
        if show:
            plt.show()
        
        plt.close()
        return Path(save_path)
    
    def plot_all(
        self,
        df: pd.DataFrame,
        title_prefix: Optional[str] = None
    ) -> Dict[str, Path]:
        """
        绘制所有图表（分开图 + 合并图）
        
        Args:
            df: 包含三线数据的DataFrame
            title_prefix: 标题前缀
            
        Returns:
            包含保存路径的字典
        """
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        
        # 获取日期范围
        if 'date' in df.columns or 'trade_date' in df.columns:
            start = df['trade_date'].min() if 'trade_date' in df.columns else df['date'].min().strftime('%Y%m%d')
            end = df['trade_date'].max() if 'trade_date' in df.columns else df['date'].max().strftime('%Y%m%d')
            date_range = f"({start} ~ {end})"
        else:
            date_range = ""
        
        # 设置标题
        title1 = f"{title_prefix} 情绪周期三线图\n{date_range}" if title_prefix else f"情绪周期三线图\n{date_range}"
        title2 = f"{title_prefix} 情绪周期三线合并图\n{date_range}" if title_prefix else f"情绪周期三线合并图\n{date_range}"
        
        # 分开图
        separate_path = self.plot_three_lines_separate(df, title=title1, 
                                                        save_path=f"three_line_separate_{timestamp}.png")
        
        # 合并图
        combined_path = self.plot_three_lines_combined(df, title=title2,
                                                        save_path=f"three_line_combined_{timestamp}.png")
        
        return {
            'separate': separate_path,
            'combined': combined_path
        }


def create_plotter(output_dir: Optional[str] = None) -> ThreeLinePlotter:
    """创建绘图器的便捷函数"""
    return ThreeLinePlotter(output_dir)


if __name__ == "__main__":
    # 测试代码
    print("=" * 60)
    print("Three Line Plotter Test")
    print("=" * 60)
    
    # 创建测试数据
    dates = pd.date_range(start='2026-02-10', periods=5, freq='D')
    df = pd.DataFrame({
        'trade_date': [d.strftime('%Y%m%d') for d in dates],
        'date': dates,
        'major_coefficient': [230.6, 109.75, 102.5, 105.4, 77.0],
        'short_term_sentiment': [178.98, 138.05, 91.68, 122.11, 51.59],
        'loss_effect': [31.67, 21.78, 60.0, 71.61, 74.58]
    })
    
    print("\nTest data:")
    print(df[['trade_date', 'major_coefficient', 'short_term_sentiment', 'loss_effect']])
    
    # 测试绘图
    plotter = ThreeLinePlotter()
    
    print("\n1. Plotting separate chart...")
    plotter.plot_three_lines_separate(df, title="情绪周期三线图 (测试)")
    
    print("\n2. Plotting combined chart...")
    plotter.plot_three_lines_combined(df, title="情绪周期三线合并图 (测试)")
    
    print("\n" + "=" * 60)
    print("Test completed!")
    print(f"Output dir: {plotter.output_dir}")
    print("=" * 60)
