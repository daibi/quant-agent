#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Agent调用示例 - 完整的竞价监控查询流程

本脚本展示Agent如何：
1. 检查竞价监控状态
2. 获取9:15隔夜单分析
3. 获取9:25板块涨幅排名
4. 生成自然语言报告
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from agent_scheduler import (
    get_auction_status,
    get_915_report,
    get_925_report
)


def generate_text_report(report_915: dict, ranking: list) -> str:
    """
    生成自然语言分析报告
    
    这是Agent的核心能力：将结构化数据转换为可读文本
    """
    lines = []
    lines.append("=" * 60)
    lines.append("【A股竞价阶段分析报告】")
    lines.append("=" * 60)
    
    # 9:15隔夜单分析
    if report_915.get('has_data'):
        lines.append("\n[9:15 隔夜单分析]")
        lines.append("-" * 60)
        lines.append(f"一字板总数: {report_915['yi_zi_count']} 只")
        lines.append(f"亿级封单: {report_915['yi_zi_billion_count']} 只")
        
        # 三加一判定
        if report_915.get('yi_zi_billion_count', 0) >= 3:
            lines.append("\n✅ 【题材方向确认】满足'三加一'条件！")
            lines.append("   有3只以上个股出现亿级封单一字板，")
            lines.append("   表明有聪明资金明确看好该方向。")
        elif report_915.get('yi_zi_billion_count', 0) >= 1:
            lines.append("\n⚠️ 【方向较强】有1-2只亿级封单，")
            lines.append("   但尚未形成明显的题材效应。")
        else:
            lines.append("\n❌ 【方向不明】无一字板，")
            lines.append("   需结合板块涨幅判断。")
        
        # Top封单
        if report_915.get('top_yi_zi'):
            lines.append("\n亿级封单排行:")
            for i, stock in enumerate(report_915['top_yi_zi'][:5], 1):
                lines.append(f"   {i}. {stock['ts_code']} {stock['name']}")
                lines.append(f"      封单额: {stock['封单额']:.2f}亿元")
    else:
        lines.append("\n[等待] 9:15数据尚未采集")
    
    # 9:25板块排名
    if ranking:
        lines.append("\n\n[9:25 板块涨幅排名（九四选股法）]")
        lines.append("-" * 60)
        
        type_names = {'N': '概念', 'I': '行业', 'R': '地区'}
        
        for i, sector in enumerate(ranking[:10], 1):
            type_name = type_names.get(sector.get('type'), sector.get('type', ''))
            lines.append(f"{i:2}. [{type_name}] {sector['sector_name']}")
            lines.append(f"    平均涨幅: {sector['avg_change']:+.2f}% | "
                        f"一字板: {int(sector.get('yi_zi_count', 0))}只")
        
        # 最强板块点评
        if ranking:
            top = ranking[0]
            lines.append(f"\n[今日最强板块] {top['sector_name']}")
            lines.append(f"   平均涨幅: {top['avg_change']:+.2f}%")
            lines.append(f"   上涨家数占比: {top.get('up_ratio', 0):.1f}%")
            
            if top.get('yi_zi_count', 0) > 0:
                lines.append(f"   一字板数量: {int(top['yi_zi_count'])}只")
    else:
        lines.append("\n⏳ 9:25数据尚未采集")
    
    # 操作建议
    lines.append("\n\n[操作建议]")
    lines.append("-" * 60)
    
    if report_915.get('yi_zi_billion_count', 0) >= 3 and ranking:
        top_sector = ranking[0]
        lines.append(f"1. 关注方向: {top_sector['sector_name']}")
        lines.append(f"2. 操作策略: 板块涨幅+{top_sector['avg_change']:.2f}%，")
        lines.append("   可在该板块中寻找前排强势股介入")
        lines.append("3. 风险提示: 注意高开低走，结合开盘走势确认")
    else:
        lines.append("1. 竞价阶段方向不明，建议观望")
        lines.append("2. 等待开盘后确认板块强度")
        lines.append("3. 关注是否有新的题材发酵")
    
    lines.append("\n" + "=" * 60)
    
    return "\n".join(lines)


def main():
    """Agent执行入口"""
    
    print("=" * 60)
    print("Agent竞价监控查询")
    print("=" * 60)
    
    # ========== Step 1: 检查当前状态 ==========
    print("\n【Step 1】检查竞价监控状态...")
    status = get_auction_status()
    
    print(f"  当前时间: {status['current_time']}")
    print(f"  监控状态: {status['status']}")
    print(f"  今日日期: {status['today']}")
    
    # ========== Step 2: 处理不同状态 ==========
    if status['status'] == 'not_started':
        print("\n  [警告] 监控尚未开始")
        print("  可能原因:")
        print("    - 今天不是交易日")
        print("    - 定时任务未配置")
        print("    - 时间未到9:15")
        print("\n  [建议] 检查Windows定时任务配置")
        return
    
    if status['status'] == 'running':
        print(f"\n  [运行中] 监控进行中")
        print(f"     已采集: {status['poll_count']} 次")
        print(f"     最新数据: {status['latest_data_time']}")
        if status['next_key_time']:
            print(f"     下一关键点: {status['next_key_time']}")
        
        # 如果还没完成，提示等待
        if status['current_time'] < '09:25':
            print("\n  ⏳ 建议: 等待到9:25获取完整数据")
    
    # ========== Step 3: 获取分析结果 ==========
    print("\n[Step 2] 获取9:15隔夜单分析...")
    report_915 = get_915_report()
    
    if report_915.get('has_data'):
        print(f"  [成功] 获取成功")
        print(f"     一字板: {report_915['yi_zi_count']} 只")
        print(f"     亿级封单: {report_915['yi_zi_billion_count']} 只")
    else:
        print(f"  [失败] {report_915.get('message', '无数据')}")
    
    # 只有当监控完成或时间已到9:25才获取板块排名
    if status['status'] == 'completed' or status['current_time'] >= '09:25':
        print("\n[Step 3] 获取9:25板块涨幅排名...")
        ranking = get_925_report(top_n=10)
        
        if ranking:
            print(f"  [成功] 获取成功，共 {len(ranking)} 个板块")
        else:
            print("  [失败] 暂无板块排名数据")
            ranking = []
    else:
        print("\n[Step 3] 跳过板块排名（监控未完成）")
        ranking = []
    
    # ========== Step 4: 生成文本报告 ==========
    print("\n[Step 4] 生成分析报告...")
    print("=" * 60)
    
    report_text = generate_text_report(report_915, ranking)
    print(report_text)
    
    # 保存报告
    output_file = Path(__file__).parent.parent / 'data' / 'results' / f'{status["today"]}_report.txt'
    output_file.parent.mkdir(parents=True, exist_ok=True)
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(report_text)
    print(f"\n[保存] 报告已保存: {output_file}")


if __name__ == "__main__":
    main()
