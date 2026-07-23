"""
数据源 2: 豆瓣同城 (Douban Events)
==================================
通过豆瓣 V2 API 获取同城活动信息。

API 文档: https://developers.douban.com/wiki/?title=event_v2

支持的活动类型:
  - 13/salon  讲座/沙龙
  - 12/exhibition  展览
  - 10/music  音乐
  - 11/drama  戏剧
  - 17/commonweal  公益

注意：
  - 豆瓣 API 有访问频率限制（未认证约 100 次/小时）
  - 需要设置合理的请求间隔
  - 部分字段可能为空（取决于活动发布者是否填写）
"""

import hashlib
import logging
import time
from datetime import datetime, timezone, timedelta
from typing import Optional

import requests

from .. import create_event, CST, SUPPORTED_CITIES, logger

# ====== 配置 ======
DOUBAN_API_BASE = "https://api.douban.com/v2/event"

# 城市代码映射（豆瓣 UID）
CITY_UID_MAP = {
    "北京": "beijing",
    "上海": "shanghai",
    "广州": "guangzhou",
    "杭州": "hangzhou",
    "成都": "chengdu",
}

# 活动类型过滤（只要文化相关的）
RELEVANT_TYPES = ["salon", "exhibition", "music", "drama", "commonweal"]

# 请求间隔（秒）
REQUEST_DELAY = 2.0

logger = logging.getLogger("scraper.douban")


def fetch_douban_events(city: str = "北京", days_ahead: int = 30) -> list[dict]:
    """
    从豆瓣同城获取活动列表

    Args:
        city: 城市名称（北京/上海/广州等）
        days_ahead: 获取未来多少天的活动

    Returns:
        标准化的活动事件列表
    """
    events = []
    city_uid = CITY_UID_MAP.get(city)

    if not city_uid:
        logger.warning(f"不支持的城市: {city}")
        return events

    for event_type in RELEVANT_TYPES:
        try:
            type_events = _fetch_by_type(city_uid, event_type)
            events.extend(type_events)
            time.sleep(REQUEST_DELAY)  # 避免触发频率限制
        except Exception as e:
            logger.error(f"获取 {event_type} 类型失败: {e}")

    # 过滤掉已过期的
    now = datetime.now(CST)
    events = [e for e in events if datetime.fromisoformat(e["time"]) >= now]

    logger.info(f"✅ 豆瓣数据源({city}): 获取到 {len(events)} 条活动")
    return events


def _fetch_by_type(loc: str, event_type: str) -> list[dict]:
    """获取指定类型的活动列表"""
    events = []

    params = {
        "loc": loc,
        "day_type": "future",  # 未来活动
        "type": event_type,
        "start": 0,
        "count": 50,  # 每次最多50条
    }

    headers = {
        "User-Agent": "CityHumanitiesCalendar/1.0 (educational purpose)",
        "Accept": "application/json",
    }

    logger.debug(f"正在获取豆瓣 {loc} 的 {event_type} 活动...")

    resp = requests.get(
        f"{DOUBAN_API_BASE}/list",
        params=params,
        headers=headers,
        timeout=15,
    )

    if resp.status_code != 200:
        logger.warning(f"豆瓣 API 返回 {resp.status_code}: {resp.text[:200]}")
        return events

    data = resp.json()
    items = data.get("events", [])

    for item in items:
        try:
            event = _parse_douban_event(item, event_type)
            if event:
                events.append(event)
        except Exception as e:
            logger.debug(f"解析豆瓣活动失败: {e}, ID: {item.get('id')}")
            continue

    return events


def _parse_douban_event(item: dict, event_type: str) -> Optional[dict]:
    """
    解析单条豆瓣活动数据

    豆瓣返回格式示例:
    {
      "id": "30747182",
      "title": "【小橙堡】印象莫奈艺术展3.0",
      "category": "exhibition",
      "time_str": "2026-07-21 10:00:00 ~ 2026-09-09 18:00:00",
      "loc_name": "北京",
      "address": "东城区 嘉德艺术中心",
      "owner": {"name": "票牛"},
      "image": "...",
      "content": "展览介绍...",
      "adapt_url": "https://www.douban.com/location/partner/event/30747182/",
      "alt": "https://www.douban.com/event/30747182/",
      "fee": "free / 付费"
    }
    """
    title = item.get("title", "").strip()
    if not title:
        return None

    # 解析时间
    time_iso, end_time_iso = _parse_douban_time(item.get("time_str", ""))

    # 地址处理
    address = item.get("address", "")
    loc_name = item.get("loc_name", "北京")

    # 主办方
    owner = item.get("owner", {})
    organizer = owner.get("name", "") if isinstance(owner, dict) else str(owner)

    # 如果主办方是通用的（如"豆瓣同城"），尝试从地址推断机构
    if not organizer or organizer in ["豆瓣同城", "douban"]:
        organizer = _infer_organizer_from_address(address)

    # 嘉宾信息（豆瓣通常没有，设为空）
    hosts = []

    # 分类
    category = [_map_category(event_type)]

    # 标签
    tags = _extract_tags_from_content(title, item.get("content", ""))

    # 费用
    fee = _parse_fee(item.get("fee", ""), item.get("content", ""))

    # 报名链接
    reg_url = (
        item.get("adapt_url")
        or item.get("alt")
        or f"https://www.douban.com/event/{item.get('id', '')}/"
    )

    return create_event(
        title=title,
        time=time_iso,
        end_time=end_time_iso,
        location_name=address.split(",")[0].strip() if address else loc_name,
        location_address=f"{loc_name} {address}" if address else loc_name,
        hosts=hosts,
        organizer=organizer or "豆瓣同城",
        category=category,
        tags=tags,
        description=item.get("content", "")[:300] or title,
        fee=fee,
        city=_map_city(loc_name),
        registration_url=reg_url,
        source="douban",
        source_id=f"douban-{item.get('id', '')}",
    )


def _parse_douban_time(time_str: str) -> tuple[str, str]:
    """
    解析豆瓣时间字符串
    格式示例:
      - "2026-07-21 10:00:00 ~ 2026-09-09 18:00:00"
      - "2026-07-25T15:00:00"
      - "7月25日 周六 14:00-16:30"
    """
    now = datetime.now(CST)

    if not time_str:
        tomorrow = now + timedelta(days=1)
        return (
            tomorrow.replace(hour=14, minute=0).isoformat(),
            tomorrow.replace(hour=16, minute=0).isoformat(),
        )

    time_str = time_str.strip()

    # 处理 "A ~ B" 格式
    if "~" in time_str:
        parts = time_str.split("~")
        start_str = parts[0].strip()
        end_str = parts[1].strip() if len(parts) > 1 else ""
        start_iso = _parse_single_time(start_str)
        end_iso = _parse_single_time(end_str) if end_str else ""
        return (start_iso, end_iso) if end_iso else (start_iso, start_iso)

    # 单一时间
    iso = _parse_single_time(time_str)
    return (iso, iso)


def _parse_single_time(time_str: str) -> str:
    """解析单个时间字符串为 ISO 格式"""
    now = datetime.now(CST)

    formats = [
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y年%m月%d日 %H:%M",
        "%m月%d日 %H:%M",
        "%Y-%m-%d",
    ]

    for fmt in formats:
        try:
            dt = datetime.strptime(time_str.strip(), fmt)
            if fmt.startswith("%m"):
                dt = dt.replace(year=now.year)
            dt = dt.replace(tzinfo=CST)
            return dt.isoformat()
        except ValueError:
            continue

    # 都不行，记录警告并返回默认值
    logger.warning(f"无法解析时间: {time_str}")
    return (now + timedelta(days=1)).replace(hour=14, minute=0, tzinfo=CST).isoformat()


def _infer_organizer_from_address(address: str) -> str:
    """从地址推断主办机构"""
    org_keywords = {
        "PAGEONE": ["pageone", "PAGEONE"],
        "方所": ["方所"],
        "SKP RENDEZ-VOUS": ["SKP", "skp", "RENDEZ"],
        "单向空间": ["单向空间", "花家地", "圆明园"],
        "三联韬奋书店": ["三联韬奋", "三联"],
        "建投书局": ["建投书局"],
        "中信书店": ["中信书店"],
        "首都图书馆": ["首都图书馆", "首图"],
        "UCCA": ["ucca", "UCCA"],
        "郎园Vintage": ["郎园", "vintage"],
    }

    addr_lower = address.lower()
    for org, keywords in org_keywords.items():
        for kw in keywords:
            if kw in address or kw in addr_lower:
                return org

    return "待确认"


def _map_category(douban_type: str) -> str:
    """将豆瓣类型映射到我们的分类"""
    mapping = {
        "salon": "讲座",
        "exhibition": "展览",
        "music": "演出",
        "drama": "演出",
        "commonweal": "文化体验",
        "party": "文化体验",
        "sports": "其他",
        "travel": "其他",
        "film": "文化体验",
    }
    return mapping.get(douban_type, "其他")


def _map_city(loc_name: str) -> str:
    """将豆瓣城市名映射到标准城市名"""
    reverse_map = {v: k for k, v in CITY_UID_MAP.items()}
    return reverse_map.get(loc_name, loc_name)


def _extract_tags_from_content(title: str, content: str) -> list[str]:
    """从标题和内容提取标签"""
    tags = []
    text = f"{title} {content}"

    tag_keywords = [
        "免费", "亲子", "儿童", "音乐", "艺术", "摄影",
        "戏剧", "舞蹈", "文学", "历史", "科技", "电影",
        "工作坊", "签售", "沙龙", "对谈", "国际", "非遗",
    ]

    for tag in tag_keywords:
        if tag in text:
            tags.append(tag)

    return tags[:6]


def _parse_fee(fee_str: str, content: str) -> str:
    """解析费用信息"""
    if not fee_str:
        if "免费" in content:
            return "免费"
        elif "收费" in content or "票价" in content or "元" in content:
            return "收费（详见活动页）"
        return "待定"

    fee_lower = fee_str.lower().strip()
    if "free" in fee_lower or "免费" in fee_str:
        return "免费"
    elif fee_lower and fee_lower not in ["0", "0.0", "免费"]:
        return f"收费（{fee_str}）"

    return "免费"


if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG)
    events = fetch_douban_events("北京")
    print(f"\n获取到 {len(events)} 条豆瓣活动:")
    for e in events[:5]:
        print(f"  - [{e['category'][0]}] {e['title']} ({e['time'][:10]}) @ {e['location']['name']}")
