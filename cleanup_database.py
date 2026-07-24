#!/usr/bin/env python3
"""
cleanup_database.py — 专门用于清理微信云数据库中的垃圾数据
=============================================================
独立运行，不依赖爬虫数据。直接连接数据库并删除匹配规则的记录。

使用方法:
    # 设置环境变量后运行
    export WECHAT_APPSECRET="你的AppSecret"
    python cleanup_database.py              # 预览模式（只显示会删除什么）
    python cleanup_database.py --execute     # 执行模式（真正删除）

作者: 城市人文日历项目组
日期: 2026-07-24
"""

import os
import sys
import json
from pathlib import Path
from datetime import datetime, timezone, timedelta

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent))

from push_to_cloud_api import WechatCloudDBClient


def main():
    import argparse

    parser = argparse.ArgumentParser(
        description="🧹 清理微信云数据库中的垃圾数据",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
    python cleanup_database.py              # 预览模式
    python cleanup_database.py --execute     # 执行清理
        """,
    )

    parser.add_argument(
        "--execute", "-e",
        action="store_true",
        help="执行模式（不加此参数则为预览模式）"
    )

    parser.add_argument(
        "--collection", "-c",
        default="events",
        help="目标集合名称（默认: events）"
    )

    args = parser.parse_args()

    # 从环境变量读取配置
    appid = os.environ.get("WECHAT_APPID", "wx90b81ac1399f0efe")
    app_secret = os.environ.get("WECHAT_APPSECRET", "")
    env_id = os.environ.get("ENV_ID", "cloud1-d4gfqy3l3f4c767e6")

    if not app_secret:
        print("=" * 60)
        print("❌ 缺少 WECHAT_APPSECRET 环境变量!")
        print("=" * 60)
        print()
        print("请设置环境变量:")
        print("  export WECHAT_APPSECRET=\"你的AppSecret\"")
        print()
        sys.exit(1)

    CST = timezone(timedelta(hours=8))
    dry_run = not args.execute

    print("\n" + "🧹" * 30)
    print("       城市人文日历 数据库清理工具")
    print("🧹" * 30)
    print(f"\n⏰ 运行时间: {datetime.now(CST).strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"📌 目标集合: {args.collection}")
    print(f"🔁 运行模式: {'⚠️ 执行模式（会删除数据！）' if not dry_run else '👀 预览模式（不会删除）'}")

    if dry_run:
        print("\n💡 提示: 这是预览模式，只会显示将要删除的数据")
        print("   如需真正删除，请添加 --execute 参数\n")

    # 创建客户端
    client = WechatCloudDBClient(appid, app_secret, env_id)

    # 执行清理
    result = client.delete_spam_records(args.collection, dry_run=dry_run)

    # 输出最终报告
    print("\n" + "=" * 60)
    print("📊 清理报告")
    print("=" * 60)

    if dry_run:
        print(f"""
┌─────────────────────────────────────────────┐
│         清理预览结果                          │
├─────────────────────────────────────────────┤
│ 模式: 预览（未实际删除）                      │
│ 当前记录总数: {result.get('total', 0)} 条                │
│ 待删除记录数: {result.get('deleted', 0)} 条                │
│ 保留记录数: {result.get('kept', 0)} 条                  │
├─────────────────────────────────────────────┤
│ 下一步:                                     │
│   python cleanup_database.py --execute       │
└─────────────────────────────────────────────┘
""")
    else:
        print(f"""
┌─────────────────────────────────────────────┐
│         清理完成                             │
├─────────────────────────────────────────────┤
│ 模式: 执行                                   │
│ 原有记录总数: {result.get('total', 0)} 条                 │
│ 已删除记录数: {result.get('deleted', 0)} 条                 │
│ 保留记录数: {result.get('kept', 0)} 条                   │
└─────────────────────────────────────────────┘
""")

    # 保存报告
    report_file = Path(__file__).parent / "data" / f"cleanup_report_{datetime.now(CST).strftime('%Y%m%d_%H%M%S')}.txt"
    try:
        with open(report_file, 'w', encoding='utf-8') as f:
            f.write(json.dumps(result, ensure_ascii=False, indent=2))
        print(f"📄 报告已保存: {report_file}")
    except Exception as e:
        print(f"⚠️ 保存报告失败: {e}")


if __name__ == "__main__":
    main()
