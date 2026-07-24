"""
城市人文日历 - 数据抓取层
===========================
从多个数据源自动抓取文化活动信息，清洗后输出统一 JSON 格式。

数据源：
  1. 北京市政府数据开放平台（市文化和旅游局活动信息）
  2. 豆瓣同城 API（讲座/展览/沙龙）
  3. elvita威's 公众号文章（高质量文艺活动精选）
  4. 各机构官网（单向空间、PAGEONE、方所等）

使用方法：
  python scraper/run.py              # 抓取所有源并合并
  python scraper/run.py --source gov # 只抓取政府数据
  python scraper/run.py --source douban
  python scraper/run.py --dry-run    # 试运行，不保存

输出：data/events.json（与小程序 app.js 数据结构兼容）
"""

import json
import os
import sys
import argparse
import logging
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional

# ====== 配置 ======
BASE_DIR = Path(__file__).parent.parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_FILE = DATA_DIR / "events.json"

# 中国时区
CST = timezone(timedelta(hours=8))

# 支持的城市
SUPPORTED_CITIES = ["北京", "上海", "杭州", "广州", "成都", "长沙", "武汉", "昆明"]

# 活动类型映射（统一分类）
CATEGORY_MAP = {
    "讲座": ["讲座", "沙龙", "分享会", "对谈", "读书会"],
    "展览": ["展览", "艺术展", "画展"],
    "演出": ["音乐会", "戏剧", "演出"],
    "新书发布": ["新书发布", "签售", "首发"],
    "文化体验": ["工作坊", "体验", "放映"],
}

# ====== 日志配置 ======
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("scraper")


# ====== 标准数据结构 ======
def create_event(
    title: str,
    time: str,           # ISO 8601: "2026-07-25T15:00:00+08:00"
    end_time: str,
    location_name: str,
    location_address: str,
    hosts: list[str],
    organizer: str,
    category: list[str],
    tags: list[str],
    description: str,
    fee: str,
    city: str = "北京",
    registration_url: str = "",
    source: str = "",        # 数据来源标识
    source_id: str = "",     # 原始数据 ID（用于去重）
) -> dict:
    """创建标准活动事件字典"""
    return {
        "id": source_id or f"event-{datetime.now(CST).strftime('%Y%m%d-%H%M%S')}",
        "title": title.strip(),
        "time": time,
        "end_time": end_time,
        "location": {
            "name": location_name.strip(),
            "address": location_address.strip(),
        },
        "hosts": [h.strip() for h in hosts if h.strip()],
        "organizer": organizer.strip(),
        "category": category,
        "tags": tags,
        "description": description.strip(),
        "fee": fee.strip(),
        "city": city,
        "registration_url": registration_url.strip(),
        "_meta": {
            "source": source,
            "source_id": source_id,
            "scraped_at": datetime.now(CST).isoformat(),
            "status": _compute_status(time),
        },
    }


def _compute_status(time_str: str) -> str:
    """根据时间计算活动状态"""
    try:
        event_time = datetime.fromisoformat(time_str)
        now = datetime.now(CST)
        if event_time < now:
            return "ended"
        elif (event_time - now).days < 3:
            return "upcoming"
        else:
            return "future"
    except Exception:
        return "unknown"


def is_event_valid(event: dict) -> bool:
    """验证活动数据是否有效"""
    required_fields = ["title", "time", "location", "organizer"]
    for field in required_fields:
        if not event.get(field):
            logger.warning(f"活动缺少必要字段 {field}: {event.get('title', '未知')}")
            return False
    return True


def deduplicate_events(events: list[dict]) -> list[dict]:
    """
    去重逻辑：
    1. 按 source_id 精确去重（同一数据源的同一活动）
    2. 按标题+日期模糊去重（跨数据源的同一场活动，保留信息最全的）
    """
    seen_ids = set()
    seen_title_date = set()
    unique_events = []

    for event in events:
        if not is_event_valid(event):
            continue

        # 精确去重
        sid = event.get("_meta", {}).get("source_id", "")
        if sid and sid in seen_ids:
            logger.debug(f"跳过重复(精确): {event['title']}")
            continue
        if sid:
            seen_ids.add(sid)

        # 模糊去重：标题前20字 + 日期
        title_key = event["title"][:20]
        date_key = event["time"][:10]  # YYYY-MM-DD
        fuzzy_key = f"{title_key}|{date_key}"
        if fuzzy_key in seen_title_date:
            logger.debug(f"跳过重复(模糊): {event['title']}")
            continue
        seen_title_date.add(fuzzy_key)

        unique_events.append(event)

    return unique_events


def save_events(events: list[dict], output_path: Optional[Path] = None):
    """保存活动数据到 JSON 文件"""
    path = output_path or OUTPUT_FILE
    path.parent.mkdir(parents=True, exist_ok=True)

    # 移除内部元数据字段（小程序不需要）
    clean_events = []
    for e in events:
        clean = {k: v for k, v in e.items() if k != "_meta"}
        clean_events.append(clean)

    with open(path, "w", encoding="utf-8") as f:
        json.dump(clean_events, f, ensure_ascii=False, indent=2)

    logger.info(f"已保存 {len(clean_events)} 条活动到 {path}")


def load_existing_events() -> list[dict]:
    """加载已有的活动数据"""
    if OUTPUT_FILE.exists():
        with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return []


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="城市人文日历 - 数据抓取工具")
    parser.add_argument("--source", choices=["gov", "douban", "elvita", "institutions", "all"], default="all", help="指定数据源")
    parser.add_argument("--dry-run", action="store_true", help="试运行，不保存结果")
    parser.add_argument("--verbose", "-v", action="store_true", help="详细日志")
    args = parser.parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    print("📅 城市人文日历 - 数据抓取工具")
    print(f"   数据源: {args.source}")
    print(f"   模式: {'试运行' if args.dry_run else '正式运行'}")
