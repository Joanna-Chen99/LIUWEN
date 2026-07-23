"""
数据源 3: 各文化机构官方渠道
============================
抓取各书店/文化空间的官方活动信息。

覆盖机构：
  - 单向空间 (OWSPACE)
  - PAGEONE
  - 方所 (FANGSUO)
  - SKP RENDEZ-VOUS
  - 中信书店
  - 三联韬奋书店
  - 建投书局
  - 首都图书馆
  - 中华书局
  - 明德书店
  - Jetlag Books

数据来源优先级：
  1. 官方网站活动页（最结构化）
  2. 微信公众号文章（通过搜狗微信搜索）
  3. 微博/小红书等社交媒体（补充）

注意：
  - 各机构网站结构不同，需要分别写解析器
  - 部分网站可能有反爬机制（频率限制、验证码）
  - 数据更新频率不同（有的每周更，有的每天更）
"""

import logging
import re
import time
from datetime import datetime, timezone, timedelta
from typing import Optional

import requests
from bs4 import BeautifulSoup

from .. import create_event, CST, logger

# ====== 配置 ======
REQUEST_DELAY = 1.5  # 请求间隔（秒）
REQUEST_TIMEOUT = 15  # 超时时间（秒）

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

logger = logging.getLogger("scraper.institutions")


# ====== 机构配置 ======
INSTITUTIONS = {
    "单向空间": {
        "name_en": "OWSPACE",
        "urls": [
            "https://www.owspace.com/events",
            "https://www.owspace.com/beijing/events",
        ],
        "city": "北京",
        "parser": "parse_owspace",
    },
    "PAGEONE": {
        "name_en": "PAGEONE",
        "urls": [
            "https://www.pageone.com.cn/event",
        ],
        "city": "北京",
        "parser": "parse_pageone",
    },
    "方所": {
        "name_en": "FANGSUO",
        "urls": [
            "https://www.fangsuo.com/event",
            "https://www.fangsuo.com/beijing/event",
        ],
        "city": "北京",
        "parser": "parse_fangsuo",
    },
    "SKP RENDEZ-VOUS": {
        "name_en": "SKPRDV",
        "urls": [
            "https://www.skprendezvous.com/event/list",
        ],
        "city": "北京",
        "parser": "parse_skprdv",
    },
    "中信书店": {
        "name_en": "CITIC",
        "urls": [],
        "city": "北京",
        "parser": None,  # 暂无公开活动页
    },
    "三联韬奋书店": {
        "name_en": "SANLIAN",
        "urls": [
            "https://www.sanlian.com/event",
        ],
        "city": "北京",
        "parser": "parse_sanlian",
    },
    "建投书局": {
        "name_en": "JIC",
        "urls": [
            "https://www.jicbookshop.com/event",
        ],
        "city": "北京",
        "parser": "parse_jic",
    },
    "首都图书馆": {
        "name_en": "CAPL",
        "urls": [
            "https://www.clcn.net.cn/activity",
        ],
        "city": "北京",
        "parser": "parse_capl",
    },
    "中华书局": {
        "name_en": "ZHONGHUA",
        "urls": [],
        "city": "北京",
        "parser": None,
    },
    "Jetlag Books": {
        "name_en": "JETLAG",
        "urls": [
            "https://jetlagbooks.com/events",
        ],
        "city": "北京",
        "parser": "parse_jetlag",
    },
}


def fetch_institution_events(institutions: Optional[list[str]] = None) -> list[dict]:
    """
    抓取指定机构的活动信息

    Args:
        institutions: 机构名称列表，None 表示抓取所有

    Returns:
        标准化的活动事件列表
    """
    events = []
    targets = institutions or list(INSTITUTIONS.keys())

    for name in targets:
        if name not in INSTITUTIONS:
            logger.warning(f"未知机构: {name}")
            continue

        config = INSTITUTIONS[name]
        if not config.get("urls"):
            logger.debug(f"{name}: 无可用 URL，跳过")
            continue

        try:
            inst_events = _fetch_single_institution(name, config)
            events.extend(inst_events)
            logger.info(f"  ✅ {name}: {len(inst_events)} 条活动")
        except Exception as e:
            logger.error(f"  ❌ {name} 抓取失败: {e}")

        time.sleep(REQUEST_DELAY)

    total = len(events)
    logger.info(f"✅ 机构数据源: 共获取 {total} 条活动")
    return events


def _fetch_single_institution(name: str, config: dict) -> list[dict]:
    """抓取单个机构的活动"""
    events = []
    parser_name = config.get("parser")

    for url in config.get("urls", []):
        try:
            resp = requests.get(url, headers=HEADERS, timeout=REQUEST_TIMEOUT)
            if resp.status_code != 200:
                logger.warning(f"  {name} {url} 返回 {resp.status_code}")
                continue

            soup = BeautifulSoup(resp.text, "html.parser")

            # 调用对应的解析器
            if parser_name and parser_name in globals():
                parser_func = globals()[parser_name]
                page_events = parser_func(soup, url, name, config["city"])
                events.extend(page_events)
            else:
                # 通用解析器
                page_events = _generic_parse(soup, url, name, config["city"])
                events.extend(page_events)

        except Exception as e:
            logger.warning(f"  {name} 请求 {url} 失败: {e}")
            continue

    return events


# ====== 各机构专用解析器 ======

def parse_owspace(soup, url, org_name, city) -> list[dict]:
    """解析单向空间活动页"""
    events = []

    # 单向空间活动通常在 .event-item 或 article 标签中
    for item in soup.select(".event-item, .activity-item, article.event"):
        try:
            title_el = item.select_one(".title, h2, h3, .event-title")
            if not title_el:
                continue
            title = title_el.get_text(strip=True)

            time_el = item.select_one(".time, .date, .event-time, [class*=time]")
            time_str = time_el.get_text(strip=True) if time_el else ""

            loc_el = item.select_one(".location, .venue, .address, [class*=loc]")
            location = loc_el.get_text(strip=True) if loc_el else f"{org_name}"

            desc_el = item.select_one(".desc, .content, .summary, p")
            desc = desc_el.get_text(strip=True)[:300] if desc_el else ""

            link_el = item.select_one("a[href]")
            reg_url = ""
            if link_el:
                href = link_el.get("href", "")
                if href.startswith("http"):
                    reg_url = href
                elif href.startswith("/"):
                    reg_url = f"https://www.owspace.com{href}"

            # 嘉宾
            hosts_el = item.select_one(".host, .speaker, .guest")
            hosts = [hosts_el.get_text(strip=True)] if hosts_el else []

            time_iso, end_time_iso = _parse_flexible_time(time_str)

            events.append(create_event(
                title=title,
                time=time_iso,
                end_time=end_time_iso,
                location_name=location or f"{org_name}",
                location_address=location,
                hosts=hosts,
                organizer=org_name,
                category=_guess_category(title, desc),
                tags=_extract_tags(title + " " + desc),
                description=desc or title,
                fee="免费" if "免费" in (title + desc) else "待定",
                city=city,
                registration_url=reg_url,
                source="institution",
                source_id=f"owspace-{hash(title)}",
            ))
        except Exception as e:
            logger.debug(f"解析单向空间活动项失败: {e}")
            continue

    return events


def parse_pageone(soup, url, org_name, city) -> list[dict]:
    """解析 PAGEONE 活动页"""
    return _generic_parse(soup, url, org_name, city)


def parse_fangsuo(soup, url, org_name, city) -> list[dict]:
    """解析方所活动页"""
    events = []

    # 方所的活动卡片通常有特定结构
    for item in soup.select(".event-card, .activity-list li, .news-item"):
        try:
            title = (item.select_one(".title, h3, h2") or item).get_text(strip=True)[:100]
            if not title or len(title) < 5:
                continue

            full_text = item.get_text()
            time_match = re.search(r'(\d{1,2}月\d{1,2}日[^\n]{0,50})', full_text)
            time_str = time_match.group(1) if time_match else ""

            desc_match = item.select_one(".desc, p, .content")
            desc = desc_match.get_text(strip=True)[:200] if desc_match else ""

            time_iso, end_time_iso = _parse_flexible_time(time_str)

            events.append(create_event(
                title=title,
                time=time_iso,
                end_time=end_time_iso,
                location_name=f"方所{'北京店' if city == '北京' else ''}",
                location_address="海淀区复兴路69号五棵松万达广场二层" if city == "北京" else "",
                hosts=[],
                organizer="方所",
                category=_guess_category(title, desc),
                tags=_extract_tags(title + " " + desc),
                description=desc or title,
                fee="免费（需报名）",
                city=city,
                registration_url=url,
                source="institution",
                source_id=f"fangsuo-{hash(title)}",
            ))
        except Exception:
            continue

    return events


def parse_skprdv(soup, url, org_name, city) -> list[dict]:
    """解析 SKP RENDEZ-VOUS 活动页"""
    return _generic_parse(soup, url, org_name, city)


def parse_sanlian(soup, url, org_name, city) -> list[dict]:
    """解析三联韬奋书店活动页"""
    return _generic_parse(soup, url, org_name, city)


def parse_jic(soup, url, org_name, city) -> list[dict]:
    """解析建投书局活动页"""
    return _generic_parse(soup, url, org_name, city)


def parse_capl(soup, url, org_name, city) -> list[dict]:
    """解析首都图书馆活动页"""
    events = []

    # 首图的活动列表通常在表格或列表中
    for row in soup.select("table tr, .activity-item, .event-list li"):
        try:
            cells = row.select("td")
            if len(cells) >= 3:
                title = cells[0].get_text(strip=True)
                date_str = cells[1].get_text(strip=True)
                location = cells[2].get_text(strip=True)

                if title:
                    time_iso, end_time_iso = _parse_flexible_time(date_str)
                    events.append(create_event(
                        title=title[:80],
                        time=time_iso,
                        end_time=end_time_iso,
                        location_name=location or "首都图书馆",
                        location_address=location,
                        hosts=[],
                        organizer=org_name,
                        category=["讲座"],
                        tags=["公益", "免费"],
                        description=title,
                        fee="免费（需预约）",
                        city=city,
                        registration_url="https://www.clcn.net.cn/",
                        source="institution",
                        source_id=f"capl-{hash(title)}",
                    ))
        except Exception:
            continue

    return events


def parse_jetlag(soup, url, org_name, city) -> list[dict]:
    """解析 Jetlag Books 活动页"""
    return _generic_parse(soup, url, org_name, city)


# ====== 通用解析器 ======

def _generic_parse(soup, url, org_name, city) -> list[dict]:
    """
    通用解析器：用于没有专用解析器的机构
    尝试从页面中提取任何看起来像活动的元素
    """
    events = []

    # 常见的活动容器选择器
    selectors = [
        ".event-item", ".activity-item", ".event-card",
        "article", ".post-item", ".news-item",
        "[class*='event']", "[class*='activity']",
        ".list li", ".card",
    ]

    items = []
    for sel in selectors:
        found = soup.select(sel)
        if found:
            items = found
            break

    # 如果没找到特定容器，尝试找所有包含日期的链接
    if not items:
        for a in soup.find_all("a", href=True):
            text = a.get_text(strip=True)
            if text and len(text) > 10 and re.search(r'\d{1,2}[月/-]\d{1,2}', text):
                items.append(a.parent if a.parent else a)

    for item in items[:30]:  # 最多处理 30 条
        try:
            text = item.get_text(separator=" ", strip=True)
            if len(text) < 15:
                continue

            # 提取标题（通常是第一个较长的文本块）
            lines = [l.strip() for l in text.split() if l.strip()]
            title = lines[0] if lines else text[:80]

            # 提取日期
            date_match = re.search(
                r'(\d{1,2}月\d{1,2}日|\d{4}[-/]\d{1,2}[-/]\d{1,2}|周[一二三四五六日])',
                text
            )
            time_str = date_match.group(0) if date_match else ""

            # 提取链接
            link = item.find("a", href=True)
            reg_url = link["href"] if link else ""
            if reg_url and not reg_url.startswith("http"):
                from urllib.parse import urljoin
                reg_url = urljoin(url, reg_url)

            time_iso, end_time_iso = _parse_flexible_time(time_str)

            events.append(create_event(
                title=title[:80],
                time=time_iso,
                end_time=end_time_iso,
                location_name=org_name,
                location_address="",
                hosts=[],
                organizer=org_name,
                category=_guess_category(text[:100], ""),
                tags=_extract_tags(text[:150]),
                description=text[:200],
                fee="待定",
                city=city,
                registration_url=reg_url,
                source="institution",
                source_id=f"{org_name}-{hash(title)}",
            ))
        except Exception:
            continue

    return events


# ====== 工具函数 ======

def _parse_flexible_time(time_str: str) -> tuple[str, str]:
    """
    灵活解析各种中文日期格式
    """
    now = datetime.now(CST)

    if not time_str:
        default = now + timedelta(days=7)
        return (
            default.replace(hour=14, minute=0).isoformat(),
            default.replace(hour=16, minute=0).isoformat(),
        )

    # 匹配 "X月X日"
    match = re.match(r'(\d{1,2})月(\d{1,2})日', time_str)
    if match:
        month, day = int(match.group(1)), int(match.group(2))
        try:
            dt = now.replace(month=month, day=day, hour=14, minute=0, tzinfo=CST)
            return (dt.isoformat(), dt.replace(hour=16).isoformat())
        except ValueError:
            pass

    # 匹配 "YYYY-MM-DD"
    match = re.match(r'(\d{4})-(\d{1,2})-(\d{1,2})', time_str)
    if match:
        year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
        dt = datetime(year, month, day, 14, 0, 0, tzinfo=CST)
        return (dt.isoformat(), dt.replace(hour=16).isoformat())

    # 匹配 "周X"
    match = re.search(r'周([一二三四五六日])', time_str)
    if match:
        weekday_map = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "五": 5, "六": 6, "日": 6}
        target_weekday = weekday_map.get(match.group(1), 0)
        days_ahead = (target_weekday - now.weekday()) % 7 or 7
        target = now + timedelta(days=days_ahead)
        return (
            target.replace(hour=14, minute=0).isoformat(),
            target.replace(hour=16, minute=0).isoformat(),
        )

    # 都匹配不上，返回默认值
    default = now + timedelta(days=7)
    return (
        default.replace(hour=14, minute=0).isoformat(),
        default.replace(hour=16, minute=0).isoformat(),
    )


def _guess_category(title: str, content: str) -> list[str]:
    """根据标题和内容猜测分类"""
    text = f"{title} {content}".lower()

    category_keywords = {
        "讲座": ["讲座", "沙龙", "分享会", "对谈", "论坛", "讲坛", "读书会", "领读"],
        "展览": ["展览", "艺术展", "画展", "摄影展"],
        "演出": ["音乐会", "戏剧", "演出", "话剧", "演奏"],
        "新书发布": ["新书", "签售", "首发", "发布"],
        "文化体验": ["工作坊", "体验", "放映", "观影"],
    }

    categories = []
    for cat, keywords in category_keywords.items():
        for kw in keywords:
            if kw in text:
                categories.append(cat)
                break

    return categories or ["其他"]


def _extract_tags(text: str) -> list[str]:
    """从文本中提取标签"""
    tags = []
    tag_keywords = [
        "亲子", "儿童", "青少年", "成人", "免费", "收费",
        "非遗", "传统", "当代", "国际", "本土",
        "文学", "艺术", "历史", "哲学", "科学", "音乐",
        "签售", "沙龙", "对谈",
    ]

    for tag in tag_keywords:
        if tag in text:
            tags.append(tag)

    return tags[:6]


if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG)
    events = fetch_institution_events(["方所", "单向空间"])
    print(f"\n获取到 {len(events)} 条机构活动:")
    for e in events[:5]:
        print(f"  - [{e['organizer']}] {e['title']} ({e['time'][:10]})")
