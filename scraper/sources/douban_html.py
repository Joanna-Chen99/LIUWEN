"""
数据源 2 (修订版): 豆瓣同城 HTML 爬虫
======================================
直接爬取豆瓣同城网页版（beijing.douban.com），无需 API 认证。

备用方案（当豆瓣也不可用时）:
  - 活动行 (huodongxing.com)
  - elvita威's 公众号文章缓存
"""

import hashlib
import logging
import re
import time
from datetime import datetime, timezone, timedelta
from typing import Optional

import requests
from bs4 import BeautifulSoup

from .. import create_event, CST, SUPPORTED_CITIES, logger

# ====== 配置 ======
# 豆瓣同城 URL（两种格式）
# 旧格式：{city}.douban.com/events/future-all（仅部分一线城市支持）
# 新格式：www.douban.com/location/{city}/（所有城市都支持）✅ 推荐
DOUBAN_CITY_URLS = {
    # 一线城市使用旧格式（已验证可用）
    "北京": "https://beijing.douban.com/events/future-all",
    "上海": "https://shanghai.douban.com/events/future-all",
    "广州": "https://guangzhou.douban.com/events/future-all",
    # 其他城市使用新格式 ✅
    "杭州": "https://www.douban.com/location/hangzhou/",
    "成都": "https://www.douban.com/location/chengdu/",
    # 🆕 新增城市（使用新格式）
    "长沙": "https://www.douban.com/location/changsha/",
    "武汉": "https://www.douban.com/location/wuhan/",
    "昆明": "https://www.douban.com/location/kunming/",
}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

REQUEST_DELAY = 2.0

logger = logging.getLogger("scraper.douban_html")


def fetch_douban_events(city: str = "北京", max_pages: int = 3) -> list[dict]:
    """
    从豆瓣同城网页版抓取活动信息

    Args:
        city: 城市名称
        max_pages: 最多翻几页（每页约 20 条）

    Returns:
        标准化的活动事件列表
    """
    events = []
    base_url = DOUBAN_CITY_URLS.get(city)

    if not base_url:
        logger.warning(f"不支持的城市: {city}")
        return events

    for page in range(max_pages):
        try:
            url = base_url if page == 0 else f"{base_url}?start={page * 20}"
            logger.debug(f"正在抓取: {url}")

            resp = requests.get(url, headers=HEADERS, timeout=20)
            if resp.status_code != 200:
                logger.warning(f"豆瓣 {city} 第{page+1}页返回 {resp.status_code}")
                break

            soup = BeautifulSoup(resp.text, "html.parser")
            page_events = _parse_events_list(soup, city)

            if not page_events:
                logger.debug(f"第 {page+1} 页没有更多活动，停止翻页")
                break

            events.extend(page_events)
            logger.info(f"  📄 第 {page+1} 页: {len(page_events)} 条")

            time.sleep(REQUEST_DELAY)

        except Exception as e:
            logger.error(f"抓取第 {page+1} 页失败: {e}")
            break

    # 过滤已过期
    now = datetime.now(CST)
    events = [e for e in events if datetime.fromisoformat(e["time"]) >= now]

    logger.info(f"✅ 豆瓣HTML({city}): 共获取 {len(events)} 条有效活动")
    return events


def _parse_events_list(soup: BeautifulSoup, city: str) -> list[dict]:
    """解析豆瓣活动列表页"""
    events = []

    # 豆瓣活动列表项通常在 .events-list li 或 .list-item 中
    items = soup.select(".events-list li, .event-list li, ul.events-list > li, .list-item")

    if not items:
        # 备用选择器
        items = soup.select("article.event, .event-item, [class*='event-item']")

    for item in items:
        try:
            event = _parse_single_item(item, city)
            if event:
                events.append(event)
        except Exception as e:
            logger.debug(f"解析活动项失败: {e}")
            continue

    return events


def _parse_single_item(item, city: str) -> Optional[dict]:
    """解析单条豆瓣活动（优先使用 itemprop 结构化数据）"""
    # 标题（优先取 itemprop="summary" 的标准化文本）
    title_el = item.select_one(".title a span, .title a, .title, h3 a, h2 a, .event-title a")
    if not title_el:
        title_el = item.select_one(".event-title, h3, h2")
    title = title_el.get_text(strip=True) if title_el else ""
    if not title or len(title) < 4:
        return None

    # 链接
    event_url = ""
    link_el = item.select_one("a[href*='/event/']")
    if link_el:
        href = link_el.get("href", "")
        if href.startswith("http"):
            event_url = href
        elif href.startswith("/"):
            event_url = f"https://www.douban.com{href}"

    # 时间（优先用结构化 itemprop="startDate" / endDate）
    start_el = item.select_one('[itemprop="startDate"]')
    end_el = item.select_one('[itemprop="endDate"]')
    if start_el and start_el.get("datetime"):
        time_iso = _normalize_douban_dt(start_el["datetime"])
        end_iso = _normalize_douban_dt(end_el["datetime"]) if (end_el and end_el.get("datetime")) else ""
    else:
        # 回退：解析文本（注意可能带 "时间：" 前缀，必须用 search 而非 match）
        time_el = item.select_one(".event-time, [class*='time']")
        time_str = time_el.get_text(" ", strip=True) if time_el else ""
        time_iso, end_iso = _parse_douban_time_str(time_str)

    # 地点（优先用结构化 itemprop="location" 的 content）
    loc_meta = item.select_one('[itemprop="location"]')
    if loc_meta and loc_meta.get("content"):
        location_full = loc_meta["content"].strip()
    else:
        loc_el = item.select_one("li[title]")
        location_full = loc_el.get("title", "").strip() if loc_el else ""
    # 提取具体场馆名（去掉城市/区前缀）
    location_name = _extract_venue_name(location_full, city)
    location_address = location_full if location_full else city

    # 分类图标/文字
    cat_el = item.select_one(".category, .cat, [class*='category']")
    category_text = cat_el.get_text(strip=True) if cat_el else ""

    # 描述
    desc_el = item.select_one(".summary, .desc, p")
    description = desc_el.get_text(strip=True)[:300] if desc_el else ""

    # 推断分类
    category = _infer_category_from_text(title, category_text, description)

    # 推断机构
    organizer = _infer_organizer(location_full, title, city)

    # 费用
    fee_el = item.select_one(".fee strong")
    if not fee_el:
        fee_el = item.select_one(".fee")
    fee = fee_el.get_text(strip=True) if fee_el else "免费"
    if not fee:
        fee = "免费"

    # 嘉宾（从标题中提取括号内的名字）
    hosts = _extract_hosts_from_title(title)

    return create_event(
        title=title,
        time=time_iso,
        end_time=end_iso,
        location_name=location_name,
        location_address=location_address,
        hosts=hosts,
        organizer=organizer or location_name or "待定",
        category=category,
        tags=_extract_tags(title + " " + description),
        description=description or title,
        fee=fee,
        city=city,
        registration_url=event_url,
        source="douban_html",
        source_id=f"douban-{hashlib.md5(title.encode()).hexdigest()[:12]}",
    )


def _normalize_douban_dt(dt_str: str) -> str:
    """将豆瓣 itemprop 的 datetime 转为带时区的 ISO 字符串"""
    dt_str = (dt_str or "").strip()
    if not dt_str:
        return ""
    try:
        dt = datetime.fromisoformat(dt_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=CST)
        return dt.isoformat()
    except Exception:
        return dt_str


def _extract_venue_name(location_full: str, city: str) -> str:
    """从完整地点中提取场馆名（去掉城市/区前缀）"""
    if not location_full:
        return "待定"
    # 格式: "北京 朝阳区 英皇电影城(北京三里屯太古里店)"
    parts = location_full.split()
    if len(parts) >= 3:
        return " ".join(parts[2:]).strip("()")
    elif len(parts) == 2:
        return parts[-1].strip("()")
    return location_full.strip("()")


def _safe_future_dt(month: int, day: int, hour: int = 14, minute: int = 0) -> Optional[datetime]:
    """构造未来的 datetime（自动处理跨年；无效日期返回 None）"""
    now = datetime.now(CST)
    try:
        dt = now.replace(month=month, day=day, hour=hour, minute=minute, tzinfo=CST)
    except ValueError:
        return None
    # 如果算出来是过去（跨年情况），+1 年
    if dt < now:
        try:
            dt = dt.replace(year=dt.year + 1)
        except ValueError:
            return None
    return dt


def _parse_douban_time_str(time_str: str) -> tuple[str, str]:
    """解析豆瓣时间字符串（支持多种格式，自动处理跨年）

    ⚠️ 注意：时间文本常带 "时间：" 前缀，必须用 re.search 而非 re.match
    """
    now = datetime.now(CST)

    if not time_str:
        default = now + timedelta(days=7)
        return (
            default.replace(hour=14, minute=0).isoformat(),
            default.replace(hour=16, minute=0).isoformat(),
        )

    time_str = time_str.strip()
    # 去掉 "时间：" 等前缀，定位到第一个 "X月"
    m_prefix = re.search(r'(\d{1,2})月', time_str)
    if m_prefix:
        time_str = time_str[m_prefix.start():]

    # 格式1: X月X日 周X HH:MM-HH:MM
    match = re.search(r'(\d{1,2})月(\d{1,2})日.*?(\d{1,2}):(\d{2})\s*[-~]\s*(\d{1,2}):(\d{2})', time_str)
    if match:
        m, d, sh, sm, eh, em = map(int, match.groups())
        dt_start = _safe_future_dt(m, d, sh, sm)
        if dt_start:
            dt_end = dt_start.replace(hour=eh, minute=em)
            return (dt_start.isoformat(), dt_end.isoformat())

    # 格式2: X月X日 - X月X日（多日活动）
    match = re.search(r'(\d{1,2})月(\d{1,2})日\s*[-~]\s*(\d{1,2})月(\d{1,2})日', time_str)
    if match:
        sm, sd, em, ed = map(int, match.groups())
        dt_start = _safe_future_dt(sm, sd, 10, 0)
        dt_end = _safe_future_dt(em, ed, 18, 0)
        if dt_start and dt_end:
            return (dt_start.isoformat(), dt_end.isoformat())

    # 格式3: X月X日 周X HH:MM
    match = re.search(r'(\d{1,2})月(\d{1,2})日.*?(\d{1,2}):(\d{2})', time_str)
    if match:
        m, d, h, mi = map(int, match.groups())
        dt = _safe_future_dt(m, d, h, mi)
        if dt:
            eh = min(h + 2, 23)
            return (dt.isoformat(), dt.replace(hour=eh).isoformat())

    # 格式4: X月X日
    match = re.search(r'(\d{1,2})月(\d{1,2})日', time_str)
    if match:
        m, d = int(match.group(1)), int(match.group(2))
        dt = _safe_future_dt(m, d, 14, 0)
        if dt:
            return (dt.isoformat(), dt.replace(hour=16).isoformat())

    # 默认值
    default = now + timedelta(days=7)
    return (
        default.replace(hour=14, minute=0).isoformat(),
        default.replace(hour=16, minute=0).isoformat(),
    )


def _infer_category_from_text(title: str, cat_text: str, content: str) -> list[str]:
    """推断活动类别"""
    text = f"{title} {cat_text} {content}".lower()

    categories = []
    rules = [
        ("讲座", ["讲座", "沙龙", "分享会", "对谈", "论坛", "讲坛", "读书会", "领读"]),
        ("展览", ["展览", "艺术展", "画展", "摄影展", "双年展"]),
        ("演出", ["音乐会", "戏剧", "演出", "话剧", "歌剧", "舞剧", "演奏会"]),
        ("新书发布", ["新书", "签售", "首发", "发布会"]),
        ("文化体验", ["工作坊", "体验", "放映", "观影", "派对", "party"]),
    ]

    for cat, keywords in rules:
        for kw in keywords:
            if kw in text:
                categories.append(cat)
                break

    return categories or ["其他"]


def _infer_organizer(location: str, title: str, city: str = "北京") -> str:
    """从地点和标题推断主办机构（支持多城市本地化）"""
    text = f"{location} {title}"

    # ====== 北京机构 ======
    beijing_orgs = [
        ("PAGEONE", ["PAGEONE", "pageone"]),
        ("方所", ["方所"]),
        ("SKP RENDEZ-VOUS", ["SKP", "RENDEZ", "skp"]),
        ("单向空间", ["单向空间", "owspace", "花家地", "圆明园"]),
        ("三联韬奋书店", ["三联韬奋", "三联书店"]),
        ("建投书局", ["建投书局"]),
        ("中信书店", ["中信书店"]),
        ("首都图书馆", ["首都图书馆", "首图"]),
        ("Jetlag Books", ["jetlag", "Jetlag"]),
        ("UCCA", ["UCCA", "ucca"]),
        ("郎园Vintage", ["郎园", "vintage"]),
        ("理想国", ["理想国", "imagine"]),
        ("中华书局", ["中华书局"]),
        ("中间美术馆", ["中间美术馆"]),
    ]

    # ====== 上海机构 ======
    shanghai_orgs = [
        ("朵云书院", ["朵云书院", "朵云"]),
        ("光的空间", ["光的空间", "新华中心"]),
        ("思南书局", ["思南书局", "思南"]),
        ("上海三联书店", ["上海三联", "READWAY"]),
        ("上海图书馆", ["上海图书馆", "上图"]),
        ("当代艺术博物馆(PSA)", ["PSA", "当代艺术博物馆", "Power Station"]),
        ("龙美术馆", ["龙美术馆", "Long Museum"]),
        ("余德耀美术馆", ["余德耀美术馆"]),
        ("西岸美术馆", ["西岸美术馆"]),
        ("上海影城", ["上海影城"]),
        ("艺仓美术馆", ["艺仓美术馆"]),
        ("上海文化广场", ["文化广场"]),
    ]

    # ====== 广州/深圳机构 ======
    guangzhou_orgs = [
        ("方所广州", ["方所", "FangSuo"]),
        ("1200bookshop", ["1200", "1200bookshop"]),
        ("联合书店", ["联合书店"]),
        ("广东省博物馆", ["广东省博物馆", "粤博"]),
        ("广东美术馆", ["广东美术馆"]),
        ("广州图书馆", ["广州图书馆"]),
        ("深圳雅昌艺术中心", ["雅昌", "ARTRON"]),
        ("OCAT深圳馆", ["OCAT"]),
        ("设计互联", ["设计互联", "海上世界"]),
    ]

    # ====== 成都机构 ======
    chengdu_orgs = [
        ("方所成都", ["方所", "FangSuo"]),
        ("新山书店", ["新山书店"]),
        ("钟书阁成都", ["钟书阁"]),
        ("三联韬奋成都", ["三联韬奋"]),
        ("成都博物馆", ["成都博物馆", "成博"]),
        ("A4美术馆", ["A4美术馆", "A4"]),
        ("远洋太古里", ["太古里"]),
        ("宽窄巷子", ["宽窄巷子"]),
    ]

    # ====== 长沙机构 ======
    changsha_orgs = [
        ("长沙图书馆", ["长沙图书馆", "长图"]),
        ("湖南省博物馆", ["湖南省博物馆", "湘博"]),
        ("谢子龙影像艺术馆", ["谢子龙", "影像艺术馆"]),
        ("李自健美术馆", ["李自健美术馆"]),
        ("岳麓书社", ["岳麓书社", "岳麓"]),
        ("乐之书店", ["乐之书店"]),
        ("止间书店", ["止间书店", "止间"]),
        ("长沙美术馆", ["长沙美术馆"]),
        ("梅溪湖国际文化艺术中心", ["梅溪湖", "大剧院"]),
        ("湖南广电", ["湖南卫视", "芒果TV", "广电"]),
        ("湘江书房", ["湘江书房"]),
    ]

    # ====== 武汉机构 ======
    wuhan_orgs = [
        ("卓尔书店", ["卓尔书店"]),
        ("物外书店", ["物外书店"]),
        ("时见鹿书店", ["时见鹿"]),
        ("湖北省图书馆", ["湖北省图书馆", "省图"]),
        ("武汉图书馆", ["武汉图书馆"]),
        ("湖北省博物馆", ["湖北省博物馆", "省博"]),
        ("武汉美术馆", ["武汉美术馆"]),
        ("合美术馆", ["合美术馆"]),
        ("张之洞与武汉博物馆", ["张之洞"]),
        ("武汉大学", ["武汉大学", "珞珈"]),
        ("华中科技大学", ["华科", "华中科技"]),
        ("403国际艺术中心", ["403国际", "403"]),
        ("K11购物中心", ["K11"]),
    ]

    # ====== 昆明机构 ======
    kunming_orgs = [
        ("东方书店", ["东方书店"]),
        ("大象书店", ["大象书店"]),
        ("昆明图书馆", ["昆明图书馆"]),
        ("云南省博物馆", ["云南省博物馆", "云博"]),
        ("云南美术馆", ["云南美术馆"]),
        ("文林街", ["文林街"]),
        ("翠湖", ["翠湖"]),
        ("1903公园", ["公园1903", "1903"]),
        ("云南大学", ["云南大学", "云大"]),
        ("沙溪古镇", ["沙溪"]),
        ("昆明当代美术馆", ["CGK", "当代美术馆"]),
    ]

    # 根据城市选择对应的机构列表
    org_keywords = {
        "北京": beijing_orgs,
        "上海": shanghai_orgs,
        "广州": guangzhou_orgs,
        "深圳": guangzhou_orgs,
        "成都": chengdu_orgs,
        "长沙": changsha_orgs,
        "武汉": wuhan_orgs,
        "昆明": kunming_orgs,
    }.get(city, beijing_orgs)  # 默认用北京

    for org, keywords in org_keywords:
        for kw in keywords:
            if kw in text:
                return org

    # 🆕 通用模式匹配（2026-07-24 增强）
    # 如果白名单没匹配到，尝试从文本中提取常见文化场所类型
    import re

    # 匹配 "XXX美术馆"、"XXX博物馆"、"XXX图书馆"、"XXX书店" 等
    venue_patterns = [
        (r'([\u4e00-\u9fa5]{2,8}美术馆)', '美术馆'),
        (r'([\u4e00-\u9fa5]{2,8}博物馆)', '博物馆'),
        (r'([\u4e00-\u9fa5]{2,8}图书馆)', '图书馆'),
        (r'([\u4e00-\u9fa5]{2,8}书店)', '书店'),
        (r'([\u4e00-\u9fa5]{2,8}画廊)', '画廊'),
        (r'([\u4e00-\u9fa5]{2,8}艺术中心)', '艺术中心'),
        (r'([\u4e00-\u9fa5]{2,8}大剧院)', '大剧院'),
        (r'([\u4e00-\u9fa5]{2,8}剧场)', '剧场'),
        (r'(UCCA|PAGEONE|SKP|OCAT|A4|CGK|PSA)', '知名场馆'),  # 英文名场馆
    ]

    for pattern, category in venue_patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(1)

    return ""


def _extract_hosts_from_title(title: str) -> list[str]:
    """从标题中提取嘉宾姓名（通常在括号内或「」引号内）"""
    hosts = []

    # 匹配 「XXX」格式
    matches = re.findall(r'「([^」]{2,10})」', title)
    hosts.extend(matches)

    # 匹配 （XXX）或 (XXX) 格式，排除日期等
    matches = re.findall(r'[（(]([^)（）]{2,15}?)[)）]', title)
    for m in matches:
        # 排除明显不是人名的内容
        if not re.match(r'^[\d\-/:年月日周]+$', m):
            hosts.append(m)

    return hosts[:3]  # 最多 3 个


def _extract_tags(text: str) -> list[str]:
    """提取标签"""
    tags = []
    tag_keywords = [
        "免费", "亲子", "儿童", "音乐", "艺术", "摄影",
        "戏剧", "舞蹈", "文学", "历史", "科技", "电影",
        "工作坊", "签售", "沙龙", "对谈", "国际", "非遗",
        "当代", "户外", "线上", "线下",
    ]

    for tag in tag_keywords:
        if tag in text:
            tags.append(tag)

    return tags[:6]


if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG)
    events = fetch_douban_events("北京", max_pages=2)
    print(f"\n获取到 {len(events)} 条豆瓣活动:")
    for e in events[:8]:
        print(f"  - [{e['category'][0]}] {e['title'][:50]} ({e['time'][:10]}) @ {e['location']['name']}")
