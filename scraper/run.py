#!/usr/bin/env python3
"""
城市人文日历 - 爬虫主入口
==========================
运行所有数据源抓取器，合并去重后输出统一 JSON。

使用方法:
  cd /path/to/project
  python scraper/run.py                    # 抓取全部数据源
  python scraper/run.py --source gov       # 只抓政府数据
  python scraper/run.py --source douban    # 只抓豆瓣
  python scraper/run.py --source institutions  # 只抓机构
  python scraper/run.py --dry-run          # 试运行（不保存）
  python scraper/run.py -v                 # 详细日志

输出:
  data/events.json — 标准格式活动数据（与小程序 app.js 兼容）
"""

import argparse
import json
import logging
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

# 添加项目根目录到 Python 路径
SCRIPT_DIR = Path(__file__).parent
PROJECT_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(PROJECT_ROOT))

# 导入各数据源模块
from scraper import (
    deduplicate_events,
    save_events,
    load_existing_events,
    logger,
    CST,
)
from scraper.sources.beijing_gov import fetch_gov_events
from scraper.sources.douban_html import fetch_douban_events  # 改用 HTML 版本
from scraper.sources.institutions import fetch_institution_events


def run_scraper(source: str = "all", dry_run: bool = False) -> list[dict]:
    """
    运行爬虫主流程

    Args:
        source: 数据源选择 (gov/douban/institutions/all)
        dry_run: 是否只试运行不保存

    Returns:
        合并去重后的活动列表
    """
    all_events = []
    start_time = datetime.now(CST)

    logger.info("=" * 60)
    logger.info("📅 城市人文日历 - 数据抓取开始")
    logger.info(f"   时间: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info(f"   数据源: {source}")
    logger.info("=" * 60)

    # ====== 数据源 1: 北京市政府 ======
    if source in ["gov", "all"]:
        try:
            logger.info("\n📍 [1/3] 正在获取北京市政府文化局数据...")
            gov_events = fetch_gov_events()
            all_events.extend(gov_events)
        except Exception as e:
            logger.error(f"❌ 政府数据源失败: {e}")

    # ====== 数据源 2: 豆瓣同城 ======
    if source in ["douban", "all"]:
        try:
            logger.info("\n📍 [2/3] 正在获取豆瓣同城数据...")
            for city in ["北京", "上海", "杭州", "广州", "成都"]:
                city_events = fetch_douban_events(city=city)
                all_events.extend(city_events)
        except Exception as e:
            logger.error(f"❌ 豆瓣数据源失败: {e}")

    # ====== 数据源 3: 各机构官网 ======
    if source in ["institutions", "all"]:
        try:
            logger.info("\n📍 [3/3] 正在获取各机构官网数据...")
            inst_events = fetch_institution_events()
            all_events.extend(inst_events)
        except Exception as e:
            logger.error(f"❌ 机构数据源失败: {e}")

    # ====== 合并去重 ======
    logger.info(f"\n🔄 原始数据: {len(all_events)} 条")
    unique_events = deduplicate_events(all_events)
    logger.info(f"✅ 去重后: {len(unique_events)} 条")

    # ====== 统计信息 ======
    stats = _compute_stats(unique_events)
    logger.info("\n📊 数据统计:")
    logger.info(f"   总计: {len(unique_events)} 条活动")
    logger.info(f"   按城市: {json.dumps(stats['by_city'], ensure_ascii=False, indent=4)}")
    logger.info(f"   按来源: {json.dumps(stats['by_source'], ensure_ascii=False, indent=4)}")

    # ====== 状态分布 ======
    status_counts = {}
    for e in unique_events:
        s = e.get("_meta", {}).get("status", "unknown")
        status_counts[s] = status_counts.get(s, 0) + 1
    logger.info(f"   按状态: {json.dumps(status_counts, ensure_ascii=False)}")

    # ====== 保存结果 ======
    elapsed = (datetime.now(CST) - start_time).total_seconds()
    logger.info(f"\n⏱️  耗时: {elapsed:.1f} 秒")

    if not dry_run:
        save_events(unique_events)
        logger.info("💾 已保存到 data/events.json")
    else:
        logger.info("🔍 试运行模式 — 未保存文件")

    return unique_events


def _compute_stats(events: list[dict]) -> dict:
    """计算数据统计信息"""
    by_city = {}
    by_source = {}

    for e in events:
        city = e.get("city", "未知")
        by_city[city] = by_city.get(city, 0) + 1

        source = e.get("_meta", {}).get("source", "未知")
        by_source[source] = by_source.get(source, 0) + 1

    return {"by_city": by_city, "by_source": by_source}


def main():
    parser = argparse.ArgumentParser(
        description="📅 城市人文日历 - 自动数据抓取工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python scraper/run.py                     # 抓取全部数据源
  python scraper/run.py --source gov        # 只抓政府数据
  python scraper/run.py --source douban     # 只抓豆瓣
  python scraper/run.py --dry-run           # 试运行不保存
  python scraper/run.py -v                  # 详细日志模式
        """,
    )
    parser.add_argument(
        "--source",
        choices=["gov", "douban", "institutions", "all"],
        default="all",
        help="指定要抓取的数据源（默认: all）",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="试运行模式：只输出日志不保存文件",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="启用详细日志（DEBUG 级别）",
    )

    args = parser.parse_args()

    # 设置日志级别
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    try:
        events = run_scraper(source=args.source, dry_run=args.dry_run)

        # 输出摘要到控制台
        print("\n" + "=" * 50)
        print(f"✅ 完成！共获取 {len(events)} 条有效活动")
        print("=" * 50)

        # 显示前 5 条作为预览
        if events:
            print("\n📋 预览（前 5 条）:")
            for i, e in enumerate(events[:5], 1):
                status_icon = {"upcoming": "🟢", "future": "🔵", "ended": "⚫"}.get(
                    e.get("_meta", {}).get("status", ""), "⚪"
                )
                print(f"  {i}. {status_icon} [{e['city']}] {e['title'][:40]}")
                print(f"     📅 {e['time'][:10]} | 🏛️ {e['organizer']} | 📂 {e['category']}")

        sys.exit(0)

    except KeyboardInterrupt:
        print("\n\n⚠️  用户中断")
        sys.exit(130)
    except Exception as e:
        logger.critical(f"❌ 致命错误: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
