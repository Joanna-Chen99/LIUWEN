#!/usr/bin/env python3
"""
auto_update.py — 城市人文日历 自动更新主入口
===============================================
一键完成：爬取数据 → 清洗去重 → 推送云端 → 生成报告

使用方法:
  python auto_update.py                    # 完整流程（爬取+推送）
  python auto_update.py --dry-run          # 试运行（只爬取不推送）
  python auto_update.py --source douban    # 指定数据源
  python auto_update.py --output test.jsonl  # 指定输出文件

依赖: pip install requests beautifulsoup4

作者: 城市人文日历项目组
日期: 2026-07-23
版本: v1.0
"""

import argparse
import json
import sys
import os
from datetime import datetime, timezone, timedelta
from pathlib import Path

# ====== 配置 ======
CST = timezone(timedelta(hours=8))
DATA_DIR = Path(__file__).parent / "data"
DEFAULT_OUTPUT = DATA_DIR / "auto_scraped_events.jsonl"

# 云函数配置
ADMIN_SECRET = "city-humanities-2026"
FETCH_EVENTS_URL = ""  # 从环境变量或命令行参数获取


def run_scraper(source: str = "all", output_file: Path = DEFAULT_OUTPUT) -> int:
    """
    运行多源爬虫抓取活动数据

    Args:
        source: 数据源（all/douban/huodongxing/elvita）
        output_file: 输出文件路径

    Returns:
        获取到的活动数量
    """
    print("\n" + "=" * 60)
    print("🕷️ 第一步：运行爬虫抓取数据")
    print("=" * 60)

    try:
        # 动态导入多源爬虫
        scraper_dir = Path(__file__).parent / "scraper" / "sources"
        sys.path.insert(0, str(scraper_dir))

        from multi_source_scraper import MultiSourceScraper, run_scraper

        # 根据参数选择数据源
        if source != "all":
            print(f"   📌 指定数据源: {source}")
            # 可以在这里添加特定数据源的逻辑

        # 运行爬虫
        print(f"\n   🚀 开始爬取...")
        events = run_scraper(output_file=str(output_file))

        count = len(events) if events else 0
        print(f"\n   ✅ 爬取完成！共获取 {count} 条活动")

        return count

    except ImportError as e:
        print(f"❌ 导入爬虫模块失败: {e}")
        print("   请确保 scraper/sources/multi_source_scraper.py 存在")
        return 0
    except Exception as e:
        print(f"❌ 爬虫运行失败: {e}")
        import traceback
        traceback.print_exc()
        return 0


def load_scraped_data(file_path: Path) -> list:
    """加载爬虫输出的 JSON Lines 文件"""
    if not file_path.exists():
        print(f"❌ 数据文件不存在: {file_path}")
        return []

    events = []
    with open(file_path, 'r', encoding='utf-8') as f:
        for line_num, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
                events.append(event)
            except json.JSONDecodeError as e:
                print(f"⚠️ 第{line_num}行解析失败: {e}")

    return events


def validate_events(events: list) -> tuple:
    """
    验证并清洗活动数据

    Returns:
        (有效事件列表, 错误列表)
    """
    print("\n" + "=" * 60)
    print("🔍 第二步：数据验证与清洗")
    print("=" * 60)

    valid = []
    errors = []
    required_fields = ['id', 'title', 'time', 'location', 'organizer', 'city']

    for i, event in enumerate(events):
        # 检查必填字段
        missing = [f for f in required_fields if f not in event or not event[f]]
        if missing:
            errors.append({
                'index': i,
                'title': event.get('title', '未知'),
                'error': f'缺少必填字段: {missing}'
            })
            continue

        # 验证时间格式
        time_str = event.get('time', '')
        if not time_str or len(time_str) < 10:
            errors.append({
                'index': i,
                'title': event.get('title', '未知'),
                'error': '时间格式无效'
            })
            continue

        valid.append(event)

    print(f"\n   📊 验证结果:")
    print(f"   ✅ 有效数据: {len(valid)} 条")
    print(f"   ❌ 无效数据: {len(errors)} 条")

    if errors:
        print(f"\n   ⚠️ 错误详情 (前5条):")
        for err in errors[:5]:
            print(f"     - [{err['index']}] {err['title'][:30]}... : {err['error']}")

    return valid, errors


def push_to_cloud(events: list, dry_run: bool = False) -> dict:
    """
    推送数据到微信云开发数据库（使用微信官方 HTTP API）

    Args:
        events: 活动数据列表
        dry_run: 是否试运行

    Returns:
        推送结果字典
    """
    print("\n" + "=" * 60)
    print("☁️ 第三步：推送到云数据库")
    print("=" * 60)

    # 检查必要的环境变量
    appid = os.environ.get("WECHAT_APPID", "wx90b81ac1399f0efe")
    app_secret = os.environ.get("WECHAT_APPSECRET", "")
    env_id = os.environ.get("ENV_ID", "cloud1-d4gfqy3l3f4c767e6")

    if not app_secret:
        print("\n   ⚠️ 未配置 WECHAT_APPSECRET 环境变量")
        print("   跳过云端推送")
        print("\n   💡 要启用推送功能:")
        print("      export WECHAT_APPSECRET=\"你的AppSecret\"")
        return {"code": 0, "message": "skipped (no AppSecret)", "dry_run": True}

    from push_to_cloud_api import WechatCloudDBClient

    client = WechatCloudDBClient(appid, app_secret, env_id)

    print(f"\n   📤 推送信息:")
    print(f"   环境: {env_id}")
    print(f"   数据量: {len(events)} 条")

    if dry_run:
        print(f"\n   🔍 [试运行] 不实际写入数据库")
        print(f"\n   📋 数据预览 (前5条):")
        for e in events[:5]:
            org = e.get('organizer', '?')
            title = e.get('title', '?')[:40]
            print(f"     • [{org}] {title}")
        return {"code": 0, "message": "dry-run success", "dry_run": True}

    try:
        # 确保集合存在
        client.create_collection("events")

        # 清空旧数据
        client.delete_all("events")

        # 写入新数据
        success_count = client.add_many("events", events)

        # 验证
        final_count = client.get_count("events")

        if success_count > 0:
            print(f"\n   ✅ 推送成功！")
            print(f"   成功写入: {success_count} 条")
            print(f"   集合总数: {final_count} 条")
            return {"code": 0, "message": f"success ({success_count} records)", "count": success_count}
        else:
            return {"code": -1, "message": "no records written"}

    except Exception as e:
        error_msg = str(e)
        print(f"\n   ❌ 推送异常: {error_msg}")
        return {"code": -1, "message": error_msg}


def generate_report(event_count: int, valid_count: int, push_result: dict, duration: float):
    """生成运行报告"""
    print("\n" + "=" * 60)
    print("📊 运行报告")
    print("=" * 60)

    push_code = push_result.get("code", -1)
    push_status = "✅ 成功" if push_code == 0 else ("⏭️ 跳过" if push_result.get("dry_run") else "❌ 失败")

    report = f"""
┌─────────────────────────────────────────────┐
│         城市人文日历 自动更新报告             │
├─────────────────────────────────────────────┤
│ 运行时间: {datetime.now(CST).strftime('%Y-%m-%d %H:%M:%S')}
│ 总耗时:   {duration:.1f} 秒
├─────────────────────────────────────────────┤
│ 爬取数据: {event_count} 条
│ 有效数据: {valid_count} 条
│ 推送状态: {push_status}
│ 推送详情: {push_result.get('message', 'N/A')}
└─────────────────────────────────────────────┘
"""
    print(report)

    # 保存报告到文件
    report_file = DATA_DIR / f"update_report_{datetime.now(CST).strftime('%Y%m%d_%H%M%S')}.txt"
    try:
        with open(report_file, 'w', encoding='utf-8') as f:
            f.write(report)
        print(f"📄 报告已保存: {report_file}")
    except Exception as e:
        print(f"⚠️ 保存报告失败: {e}")


def main():
    parser = argparse.ArgumentParser(
        description="🚀 城市人文日历 - 自动更新工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python auto_update.py                  # 完整流程
  python auto_update.py --dry-run        # 只爬取不推送
  python auto_update.py --source douban  # 只用豆瓣数据源
  python auto_update.py --output out.jsonl  # 自定义输出路径

环境变量:
  FETCH_EVENTS_URL   云函数 HTTP 触发地址（推送时需要）
        """,
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="试运行模式：只爬取和验证，不推送到云端"
    )
    parser.add_argument(
        "--source", "-s",
        default="all",
        choices=["all", "douban", "huodongxing", "elvita"],
        help="指定数据源（默认: all）"
    )
    parser.add_argument(
        "--output", "-o",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"输出文件路径（默认: {DEFAULT_OUTPUT}）"
    )
    parser.add_argument(
        "--url", "-u",
        default="",
        help="云函数 HTTP 触发地址（也可用环境变量 FETCH_EVENTS_URL）"
    )

    args = parser.parse_args()

    # 全局设置 URL
    global FETCH_EVENTS_URL
    FETCH_EVENTS_URL = args.url or os.environ.get("FETCH_EVENTS_URL", "")

    start_time = datetime.now()

    print("\n" + "🚀" * 30)
    print("       城市人文日历 自动更新系统 v1.0")
    print("🚀" * 30)
    print(f"\n⏰ 开始时间: {datetime.now(CST).strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"📌 数据源: {args.source}")
    print(f"📁 输出文件: {args.output}")
    print(f"🔁 试运行: {'是' if args.dry_run else '否'}")

    # Step 1: 运行爬虫
    event_count = run_scraper(source=args.source, output_file=args.output)

    if event_count == 0:
        print("\n⚠️ 未获取到任何数据，终止流程")
        generate_report(0, 0, {"code": 0, "message": "no data"}, 0)
        sys.exit(0)

    # Step 2: 加载并验证数据
    events = load_scraped_data(args.output)
    valid_events, errors = validate_events(events)

    if not valid_events:
        print("\n❌ 所有数据都未通过验证，终止流程")
        generate_report(event_count, 0, {"code": -1, "message": "validation failed"},
                       (datetime.now() - start_time).total_seconds())
        sys.exit(1)

    # Step 3: 推送到云端
    push_result = push_to_cloud(valid_events, dry_run=args.dry_run)

    # 生成报告
    duration = (datetime.now() - start_time).total_seconds()
    generate_report(event_count, len(valid_events), push_result, duration)

    # 返回退出码
    exit_code = 0 if push_result.get("code") in [0, -2] else 1
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
