"""
数据源 1: 北京市政府数据开放平台
================================
市文化和旅游局 - 活动信息

API 文档: https://data.beijing.gov.cn/zyml/ajg/slyw/2e29d2bb36924e1b9a929f557c4c786d.htm

特点：
- 官方权威数据，无条件开放
- 包含：活动名称、时间、地点、参加人次、内容描述
- 缺点：分类较粗（没有"讲座/展览"细分），需要后处理
"""

import json
import logging
import re
from datetime import datetime, timezone, timedelta
from typing import Optional

import requests

from .. import create_event, CST, logger

# ====== 配置 ======
GOV_API_BASE = "https://data.beijing.gov.cn/cms/web/bjdata/api/dataDoc.jsp"
CONTENT_ID = "2e29d2bb36924e1b9a929f557c4c786d"

# 请求间隔（秒），避免频繁调用
REQUEST_DELAY = 1.0

logger = logging.getLogger("scraper.gov")


def fetch_gov_events(user_key: str = "") -> list[dict]:
    """
    从北京市政府数据开放平台获取活动信息

    Args:
        user_key: 用户唯一标识码（可在 data.beijing.gov.cn 登录后获取）
                  不提供也能访问，但可能有频率限制

    Returns:
        标准化的活动事件列表
    """
    events = []

    try:
        params = {
            "contentId": CONTENT_ID,
        }
        if user_key:
            params["userKey"] = user_key

        logger.info(f"正在获取市政府文化局活动数据...")

        # 方案 A: 尝试官方 API
        resp = requests.get(GOV_API_BASE, params=params, timeout=15)
        logger.debug(f"API 响应状态码: {resp.status_code}")

        if resp.status_code == 200:
            data = resp.json()
            events = _parse_gov_api_response(data)
        else:
            logger.warning(f"API 返回 {resp.status_code}，尝试备用方案...")

    except Exception as e:
        logger.error(f"政府 API 请求失败: {e}")
        logger.info("尝试使用静态数据源...")

    # 如果 API 失败，尝试直接抓取公开页面作为 fallback
    if not events:
        events = _fetch_from_public_page()

    logger.info(f"✅ 政府数据源: 获取到 {len(events)} 条活动")
    return events


def _parse_gov_api_response(data: dict) -> list[dict]:
    """解析政府 API 返回的 JSON 数据"""
    events = []

    # API 返回格式可能是列表或分页对象
    records = []
    if isinstance(data, list):
        records = data
    elif isinstance(data, dict):
        # 可能是 {"data": [...]} 或 {"rows": [...]} 等格式
        for key in ["data", "rows", "records", "result"]:
            if key in data and isinstance(data[key], list):
                records = data[key]
                break

    for record in records:
        try:
            event = _parse_single_record(record)
            if event:
                event["_meta"]["source"] = "beijing_gov"
                events.append(event)
        except Exception as e:
            logger.debug(f"解析记录失败: {e}, 数据: {str(record)[:100]}")
            continue

    return events


def _parse_single_record(record: dict) -> Optional[dict]:
    """解析单条活动记录"""
    # 政府数据字段映射（可能因版本不同而变化）
    title = record.get("题目") or record.get("title") or record.get("活动名称") or ""
    content = record.get("内容") or record.get("description") or record.get("题目与内容") or ""
    date_str = record.get("活动日期") or record.get("date") or record.get("时间") or ""
    location = record.get("举办地点") or record.get("location") or record.get("地点") or ""
    attendees = record.get("参加人次") or record.get("attendees") or ""

    if not title:
        return None

    # 解析日期（格式多样：2026-07-22 / 2026年7月22日 / 7月22日 等）
    time_iso, end_time_iso = _parse_gov_date(date_str)

    # 从内容中提取机构信息
    organizer = _extract_organizer(content, location)

    # 从标题/内容推断分类
    category = _infer_category(title, content)

    return create_event(
        title=title,
        time=time_iso,
        end_time=end_time_iso,
        location_name=location.split(",")[0].strip() if location else "待定",
        location_address=location,
        hosts=[],  # 政府数据通常不包含嘉宾信息
        organizer=organizer,
        category=category,
        tags=_extract_tags(title, content),
        description=content[:200] if content else title,
        fee="免费" if ("免费" in content or "免费" in title) else "待定",
        city="北京",
        source_id=f"gov-{record.get('ID', hash(title))}",
    )


def _parse_gov_date(date_str: str) -> tuple[str, str]:
    """
    解析政府数据的日期字符串为 ISO 格式
    支持多种格式:
      - 2026-07-22
      - 2026年7月22日
      - 7月22日 14:00-16:00
      - 2026.07.22
      - 2026/07/22
    """
    now = datetime.now(CST)

    if not date_str:
        # 默认设为明天
        tomorrow = now + timedelta(days=1)
        return (
            tomorrow.replace(hour=14, minute=0, second=0).isoformat(),
            tomorrow.replace(hour=16, minute=0, second=0).isoformat(),
        )

    date_str = date_str.strip()

    # 尝试各种格式
    formats = [
        "%Y-%m-%d",
        "%Y年%m月%d日",
        "%Y.%m.%d",
        "%Y/%m/%d",
        "%m月%d日",
        "%m-%d",
        "%m.%d",
    ]

    for fmt in formats:
        try:
            dt = datetime.strptime(date_str.split()[0], fmt)
            # 如果只有月日，补全年份
            if fmt.startswith("%m"):
                dt = dt.replace(year=now.year)
            dt = dt.replace(tzinfo=CST)
            return (
                dt.replace(hour=14, minute=0).isoformat(),
                dt.replace(hour=16, minute=0).isoformat(),
            )
        except ValueError:
            continue

    # 都解析不了，返回默认值
    logger.warning(f"无法解析日期: {date_str}")
    tomorrow = now + timedelta(days=1)
    return (
        tomorrow.replace(hour=14, minute=0, second=0).isoformat(),
        tomorrow.replace(hour=16, minute=0, second=0).isoformat(),
    )


def _extract_organizer(content: str, location: str) -> str:
    """从内容和地点推断主办机构"""
    known_organizers = [
        "国家图书馆", "首都图书馆", "故宫博物院", "中国国家博物馆",
        "中国美术馆", "单向空间", "PAGEONE", "方所", "SKP RENDEZ-VOUS",
        "中信书店", "三联韬奋", "建投书局", "中华书局", "明德书店",
        "郎园Vintage", "77文创园", "UCCA", "今日美术馆",
    ]

    text = f"{content} {location}"
    for org in known_organizers:
        if org in text:
            return org

    return "北京市文化和旅游局"


def _infer_category(title: str, content: str) -> list[str]:
    """根据标题和内容推断活动类别"""
    text = f"{title} {content}".lower()

    categories = []
    category_keywords = {
        "讲座": ["讲座", "沙龙", "分享会", "对谈", "论坛", "讲坛", "讲堂"],
        "展览": ["展览", "艺术展", "画展", "摄影展", "文物展"],
        "演出": ["音乐会", "戏剧", "演出", "话剧", "歌剧", "舞剧", "演奏"],
        "新书发布": ["新书", "签售", "首发", "发布"],
        "文化体验": ["工作坊", "体验", "放映", "观影", "读书会"],
    }

    for cat, keywords in category_keywords.items():
        for kw in keywords:
            if kw in text:
                categories.append(cat)
                break

    return categories or ["其他"]


def _extract_tags(title: str, content: str) -> list[str]:
    """提取标签"""
    tags = []

    # 常见标签关键词
    tag_keywords = [
        "亲子", "儿童", "青少年", "成人", "免费", "收费",
        "非遗", "传统", "当代", "国际", "本土",
        "文学", "艺术", "历史", "哲学", "科学", "音乐",
    ]

    text = f"{title} {content}"
    for tag in tag_keywords:
        if tag in text:
            tags.append(tag)

    return tags[:6]  # 最多 6 个标签


def _fetch_from_public_page() -> list[dict]:
    """
    备用方案：从公开页面抓取 HTML
    当 API 不可用时使用
    """
    logger.info("尝试从公开页面抓取...")
    events = []

    try:
        # 尝试访问数据集页面获取示例数据
        url = f"https://data.beijing.gov.cn/cms/web/bjdata/api/dataDoc.jsp?contentId={CONTENT_ID}"
        headers = {
            "User-Agent": "Mozilla/5.0 (compatible; CityHumanitiesCalendar/1.0)",
            "Accept": "application/json",
        }
        resp = requests.get(url, headers=headers, timeout=15)

        if resp.status_code == 200 and resp.text.strip().startswith("{"):
            data = resp.json()
            events = _parse_gov_api_response(data)

    except Exception as e:
        logger.error(f"备用方案也失败: {e}")

    return events


# ====== 测试入口 ======
if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG)
    events = fetch_gov_events()
    print(f"\n获取到 {len(events)} 条活动:")
    for e in events[:5]:
        print(f"  - [{e['organizer']}] {e['title']} ({e['time'][:10]})")
