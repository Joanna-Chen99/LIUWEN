#!/usr/bin/env python3
"""
北京文艺活动数据抓取模块
数据源：
1. 澎湃新闻·一周文化讲座 (thepaper.cn)
2. 豆瓣同城活动 (huodong.com)

输出：data/events.json（统一格式）
"""

import json
import re
from datetime import datetime, timedelta
from pathlib import Path
import httpx
from bs4 import BeautifulSoup

# 配置
DATA_DIR = Path(__file__).parent.parent / "data"
OUTPUT_FILE = DATA_DIR / "events.json"

# 目标机构关键词（用于过滤和分类）
TARGET_ORGANIZATIONS = {
    "单向空间": ["单向空间", "owspace", "单谈"],
    "理想国": ["理想国", "ilixiangguo", "imaginist", "naive理想国"],
    "PAGEONE": ["PAGEONE", "pageone"],
    "方所": ["方所", "fangsuo"],
    "SKP RENDEZ-VOUS": ["SKP", "RENDEZ-VOUS", "RDV"],
    "三联韬奋书店": ["三联韬奋", "三联书店"],
    "中信书店": ["中信书店"],
    "Jetlag Books": ["Jetlag Books", "jetlag"],
    "建投书局": ["建投书局"],
    "首都图书馆": ["首都图书馆", "首图"],
}

# 活动类别关键词
CATEGORY_KEYWORDS = {
    "讲座": ["讲座", "分享会", "对谈", "沙龙", "讲坛", "讲堂", "研讨"],
    "读书会": ["读书会", "阅读", "共读"],
    "新书发布": ["新书", "首发", "发布会", "签售"],
    "展览": ["展览", "展"],
    "放映": ["放映", "观影", "电影"],
    "工作坊": ["工作坊", "workshop"],
}


def classify_organizer(text: str) -> str:
    """根据文本判断所属机构"""
    text_lower = text.lower()
    for org, keywords in TARGET_ORGANIZATIONS.items():
        for kw in keywords:
            if kw.lower() in text_lower:
                return org
    return "其他"


def classify_category(text: str) -> list:
    """根据文本判断活动类别"""
    categories = []
    for cat, keywords in CATEGORY_KEYWORDS.items():
        for kw in keywords:
            if kw in text:
                categories.append(cat)
                break
    return categories if categories else ["其他"]


def parse_chinese_date(date_str: str, year: int = 2026) -> datetime | None:
    """
    解析中文日期字符串
    支持格式：
    - "5月15日(周五)"
    - "5月15日"
    - "2026年5月15日"
    """
    try:
        # 清理字符串
        date_str = date_str.strip()

        # 匹配 "X月X日(周X)" 或 "X月X日"
        match = re.search(r'(\d{1,2})月(\d{1,2})日', date_str)
        if match:
            month, day = int(match.group(1)), int(match.group(2))
            return datetime(year, month, day)

        # 匹配 "YYYY年X月X日"
        match = re.search(r'(\d{4})年(\d{1,2})月(\d{1,2})日', date_str)
        if match:
            year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
            return datetime(year, month, day)

    except Exception as e:
        print(f"日期解析失败: {date_str}, 错误: {e}")

    return None


def parse_time(time_str: str, base_date: datetime) -> datetime:
    """
    解析时间字符串，返回完整 datetime
    支持格式：
    - "19:00-21:00"
    - "14:00-16:30"
    - "15:00—17:00"（全角破折号）
    """
    try:
        # 提取开始时间
        time_match = re.search(r'(\d{1,2}):(\d{2})', time_str)
        if time_match:
            hour, minute = int(time_match.group(1)), int(time_match.group(2))
            return base_date.replace(hour=hour, minute=minute)
    except Exception as e:
        print(f"时间解析失败: {time_str}, 错误: {e}")

    return base_date.replace(hour=10, minute=0)  # 默认上午10点


def fetch_thepaper_events() -> list[dict]:
    """
    从澎湃新闻·一周文化讲座抓取北京活动
    返回标准格式的事件列表
    """
    events = []
    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }

    # 搜索最近的"一周文化讲座"文章
    search_urls = [
        "https://www.thepaper.cn/searchResult.jsp?keyword=%E4%B8%80%E5%91%A8%E6%96%87%E5%8C%96%E8%AE%B2%E5%BA%A7+%E5%8C%97%E4%BA%AC",
    ]

    with httpx.Client(timeout=30.0, follow_redirects=True) as client:
        for url in search_urls:
            try:
                resp = client.get(url, headers=headers)
                resp.raise_for_status()
                soup = BeautifulSoup(resp.text, "html.parser")

                # 找到搜索结果中的文章链接
                article_links = soup.find_all("a", string=re.compile(r".*一周文化讲座.*"))

                if not article_links:
                    # 尝试另一种选择器
                    article_links = soup.select("a[href*='newsDetail']")

                for link in article_links[:3]:  # 只取最近3篇
                    article_url = link.get("href")
                    if article_url and not article_url.startswith("http"):
                        article_url = f"https://www.thepaper.cn{article_url}"

                    # 抓取文章详情
                    try:
                        article_resp = client.get(article_url, headers=headers)
                        article_soup = BeautifulSoup(article_resp.text, "html.parser")

                        # 提取文章内容
                        content_div = article_soup.find("div", class_="news_txt") or \
                                     article_soup.find("article") or \
                                     article_soup.find("div", class_="content")

                        if content_div:
                            parsed_events = parse_thepaper_article(content_div, article_url)
                            events.extend(parsed_events)

                    except Exception as e:
                        print(f"抓取文章失败: {article_url}, 错误: {e}")

            except Exception as e:
                print(f"搜索失败: {url}, 错误: {e}")

    return events


def parse_thepaper_article(content_div, source_url: str) -> list[dict]:
    """
    解析澎湃新闻"一周文化讲座"文章内容
    提取结构化事件信息
    """
    events = []
    text = content_div.get_text(separator="\n", strip=True)

    # 按城市分割（只要北京）
    sections = re.split(r'[北京|上海|深圳|杭州|成都]\|', text)

    beijing_section = None
    for section in sections:
        if section.strip().startswith("|") or "北京" in section[:20]:
            beijing_section = section
            break

    if not beijing_section:
        # 如果没有明确的城市分割，尝试从全文提取北京活动
        beijing_section = text

    # 用正则匹配活动条目
    # 典型格式：
    # 北京|《书名》: 副标题 时间: X月X日(周X)HH:MM-HH:MM 地点: XXX 嘉宾: XXX
    event_pattern = r'''
        ([^|\n]+?)\s*  # 标题（非贪婪）
        时间[：:]\s*   # 时间标记
        (\d{1,2}月\d{1,2}日[^\d]*?\d{1,2}:\d{2})  # 日期+时间
        [^地]*?         # 中间内容
        地点[：:]\s*   # 地点标记
        ([^\n嘉宾]+?)   # 地点
        (?:嘉宾[：:]\s*([^\n]+?))?  # 可选的嘉宾
    '''

    matches = re.finditer(event_pattern, beijing_section, re.VERBOSE)

    for i, match in enumerate(matches):
        title = match.group(1).strip().rstrip(":").strip()
        time_str = match.group(2).strip()
        location = match.group(3).strip().rstrip("。")
        hosts = match.group(4).strip() if match.group(4) else ""

        # 解析日期
        event_date = parse_chinese_date(time_str)
        if not event_date:
            continue

        start_time = parse_time(time_str, event_date)

        # 分类
        organizer = classify_organizer(title + " " + location)
        categories = classify_category(title)

        # 清理标题（去掉多余标点）
        title = re.sub(r'^[｜|:\s]+', '', title).strip()

        event = {
            "id": f"thepaper-{datetime.now().strftime('%Y%m%d')}-{i:03d}",
            "title": title,
            "time": start_time.isoformat(),
            "end_time": (start_time + timedelta(hours=2)).isoformat(),  # 默认持续2小时
            "location": {
                "name": location.split("（")[0].strip(),
                "address": location,
            },
            "hosts": [h.strip() for h in hosts.replace("、", ",").split(",") if h.strip()] if hosts else [],
            "organizer": organizer,
            "category": categories,
            "tags": [],
            "description": "",
            "url": source_url,
            "registration_url": "",
            "fee": "未知",
            "source": "thepaper",
            "updated_at": datetime.now().isoformat(),
        }

        events.append(event)

    return events


def fetch_douban_events() -> list[dict]:
    """
    从豆瓣同城（huodong.com）抓取北京文艺活动
    """
    events = []
    headers = {
        "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X)",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }

    # 豆瓣同城的分类URL
    category_urls = {
        "文化": "https://huodong.com/event?city=1&category=102&orig=douban",
        "讲座": "https://huodong.com/event?city=1&category=105&orig=douban",
        "读书": "https://huodong.com/event?city=1&keyword=读书会&orig=douban",
    }

    target_keywords = [
        "单向空间", "理想国", "PAGEONE", "方所", "SKP",
        "讲座", "分享会", "作家", "文学", "读书", "书籍",
        "艺术", "文化", "沙龙", "对谈",
    ]

    with httpx.Client(timeout=30.0, follow_redirects=True) as client:
        for cat_name, url in category_urls.items():
            try:
                resp = client.get(url, headers=headers)
                resp.raise_for_status()
                soup = BeautifulSoup(resp.text, "html.parser")

                # 解析活动列表
                event_cards = soup.select(".event-list .event-item, .events-list .item, article.event-card")

                for card in event_cards:
                    try:
                        # 提取基本信息
                        title_el = card.select_one(".title a, h2 a, .event-title")
                        if not title_el:
                            continue

                        title = title_el.get_text(strip=True)

                        # 关键词过滤：只保留文艺类活动
                        if not any(kw in title for kw in target_keywords):
                            continue

                        url = title_el.get("href", "")

                        # 时间
                        time_el = card.select_one(".time, .date, .event-time")
                        time_text = time_el.get_text(strip=True) if time_el else ""

                        # 地点
                        loc_el = card.select_one(".loc, .location, .venue")
                        location = loc_el.get_text(strip=True) if loc_el else "北京"

                        # 费用
                        fee_el = card.select_one(".fee, .price")
                        fee = fee_el.get_text(strip=True) if fee_el else "未知"

                        # 分类
                        organizer = classify_organizer(title + " " + location)
                        categories = classify_category(title)

                        event_date = parse_chinese_date(time_text) or datetime.now()
                        start_time = parse_time(time_text, event_date)

                        event = {
                            "id": f"douban-{datetime.now().strftime('%Y%m%d')}-{len(events):03d}",
                            "title": title,
                            "time": start_time.isoformat(),
                            "end_time": (start_time + timedelta(hours=2)).isoformat(),
                            "location": {
                                "name": location,
                                "address": location,
                            },
                            "hosts": [],
                            "organizer": organizer,
                            "category": categories,
                            "tags": [],
                            "description": "",
                            "url": url,
                            "registration_url": url,
                            "fee": fee,
                            "source": "douban",
                            "updated_at": datetime.now().isoformat(),
                        }

                        events.append(event)

                    except Exception as e:
                        print(f"解析活动卡片失败: {e}")
                        continue

            except Exception as e:
                print(f"抓取豆瓣 {cat_name} 失败: {e}")
                continue

    return events


def merge_and_deduplicate(events: list[dict]) -> list[dict]:
    """
    合并去重：
    1. 按标题+时间去重
    2. 过滤过期活动（保留未来7天的）
    """
    seen = set()
    unique_events = []
    now = datetime.now()
    week_later = now + timedelta(days=7)

    for event in events:
        event_time = datetime.fromisoformat(event["time"])

        # 过滤：只保留未来7天内的活动
        if event_time < now - timedelta(days=1):  # 允许昨天的
            continue
        if event_time > week_later:
            continue

        # 去重键：标题前20字 + 日期
        dedup_key = (event["title"][:20], event_time.strftime("%Y-%m-%d"))

        if dedup_key not in seen:
            seen.add(dedup_key)
            unique_events.append(event)

    # 按时间排序
    unique_events.sort(key=lambda x: x["time"])

    return unique_events


def main():
    """主函数"""
    print("=" * 50)
    print("北京文艺活动抓取工具")
    print(f"运行时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 50)

    # 确保数据目录存在
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    all_events = []

    # 1. 抓取澎湃新闻
    print("\n[1/2] 正在抓取 澎湃新闻·一周文化讲座...")
    thepaper_events = fetch_thepaper_events()
    print(f"      获取到 {len(thepaper_events)} 条活动")
    all_events.extend(thepaper_events)

    # 2. 抓取豆瓣同城
    print("\n[2/2] 正在抓取 豆瓣同城活动...")
    douban_events = fetch_douban_events()
    print(f"      获取到 {len(douban_events)} 条活动")
    all_events.extend(douban_events)

    # 3. 合并去重
    print("\n正在合并去重...")
    final_events = merge_and_deduplicate(all_events)
    print(f"最终结果: {len(final_events)} 条有效活动")

    # 4. 保存为 JSON
    output = {
        "version": "1.0",
        "updated_at": datetime.now().isoformat(),
        "total_count": len(final_events),
        "source_breakdown": {
            "thepaper": len(thepaper_events),
            "douban": len(douban_events),
        },
        "events": final_events,
    }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"\n✅ 数据已保存到: {OUTPUT_FILE}")

    # 5. 打印预览
    if final_events:
        print("\n--- 近期活动预览 ---")
        for event in final_events[:5]:
            event_time = datetime.fromisoformat(event["time"])
            print(f"[{event_time.strftime('%m/%d %H:%M')}] {event['title'][:30]} @ {event['location']['name']}")


if __name__ == "__main__":
    main()
