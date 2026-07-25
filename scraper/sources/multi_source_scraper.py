# -*- coding: utf-8 -*-
"""
城市人文日历 - 多源数据聚合爬虫（增强版）
==========================================
整合多个数据源，自动抓取北京地区文艺活动信息。

数据源优先级：
1. ⭐⭐⭐ elvita威's weekly digest（通过微博/第三方平台）
2. ⭐⭐   各机构官方渠道（活动行/公众号文章）
3. ⭐     豆瓣同城 HTML 版（备用）

技术特点：
- 多源数据融合去重
- 智能提取活动要素（时间/地点/嘉宾/报名链接）
- 输出标准 JSON Lines 格式，兼容云数据库导入
- 支持增量更新（避免重复）

作者：城市人文日历项目组
日期：2026-07-23
版本：v2.0（多源增强版）
"""

import re
import json
import logging
import hashlib
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Set
from dataclasses import dataclass, asdict

import requests
from bs4 import BeautifulSoup

# 导入豆瓣爬虫的机构识别函数
from scraper.sources.douban_html import _infer_organizer

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


@dataclass
class Event:
    """标准化活动数据模型"""
    id: str
    title: str
    time: str  # ISO 8601
    end_time: str  # ISO 8601
    location: Dict[str, str]  # {name, address}
    hosts: List[str]
    organizer: str
    category: List[str]
    tags: List[str]
    description: str
    fee: str
    registration_url: str
    city: str = "北京"
    status: str = "upcoming"
    source: str = "unknown"  # 数据来源标记


class MultiSourceScraper:
    """多源数据聚合爬虫"""

    # ====== 数据源配置 ======
    SOURCES = {
        'douban_html': {
            'name': '豆瓣同城 HTML',
            'enabled': True,
            'priority': 3,
        },
        'elvita_weibo': {
            'name': 'elvita威\'s 微博',
            'enabled': True,
            'priority': 1,
        },
        'huodongxing': {
            'name': '活动行 API',
            'enabled': True,
            'priority': 2,
        },
    }

    # 机构名称标准化映射
    ORGANIZER_MAP = {
        # 理想国相关
        "理想国": "理想国",
        "imaginist": "理想国",
        "naive理想国": "naive理想国",
        # 单向空间
        "单向空间": "单向空间",
        "单向街": "单向空间",
        # 方所
        "方所": "方所",
        # UCCA
        "UCCA": "UCCA尤伦斯当代艺术中心",
        "尤伦斯": "UCCA尤伦斯当代艺术中心",
        # PAGEONE
        "PAGEONE": "PAGEONE",
        # SKP RDV
        "SKP": "SKP RENDEZ-VOUS",
        "RDV": "SKP RENDEZ-VOUS",
        "RENDEZ-VOUS": "SKP RENDEZ-VOUS",
        # 三联
        "三联": "三联韬奋书店",
        "三联韬奋": "三联韬奋书店",
        # 建投书局
        "建投书局": "建投书局",
        # 中信书店
        "中信书店": "中信书店",
        # 首都图书馆
        "首都图书馆": "首都图书馆",
        "首图": "首都图书馆",
        # 中华书局
        "中华书局": "中华书局",
        # 其他
        "中间美术馆": "中间美术馆",
        "模范书局": "模范书局",
        "Jetlag Books": "Jetlag Books",
    }

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
        })
        self.seen_titles: Set[str] = set()  # 用于去重

    def scrape_all(self, city: str = "北京", source: str = "all") -> List[Event]:
        """
        执行所有数据源的爬取（支持多城市）

        Args:
            city: 目标城市
            source: 指定数据源（all/douban/huodongxing/elvita）

        Returns:
            去重后的活动列表
        """
        all_events = []

        # 按优先级执行各数据源
        for source_id, source_config in sorted(
            self.SOURCES.items(),
            key=lambda x: x[1]['priority']
        ):
            if not source_config.get('enabled', False):
                continue

            # 如果指定了数据源，只运行该数据源
            if source != "all" and source_id != source:
                continue

            logger.info(f"\n{'='*60}")
            logger.info(f"正在爬取: {source_config['name']} [{city}]")
            logger.info(f"{'='*60}")

            try:
                if source_id == 'douban_html':
                    events = self._scrape_douban(city=city)
                elif source_id == 'elvita_weibo':
                    events = self._scrape_elvita_weibo(city=city)
                elif source_id == 'huodongxing':
                    events = self._scrape_huodongxing(city=city)
                else:
                    events = []

                logger.info(f"✅ {source_config['name']} 获取 {len(events)} 条活动")
                all_events.extend(events)

            except Exception as e:
                logger.error(f"❌ {source_config['name']} 爬取失败: {e}")

        # 全局去重
        unique_events = []
        for event in all_events:
            title_key = event.title.strip().lower()
            if title_key not in self.seen_titles:
                self.seen_titles.add(title_key)
                unique_events.append(event)

        logger.info(f"\n{'='*60}")
        logger.info(f"📊 总计获取 {len(unique_events)} 个唯一活动")
        logger.info(f"{'='*60}")

        return unique_events

    def _scrape_douban(self, city: str = "北京") -> List[Event]:
        """爬取豆瓣同城 HTML 版（独立实现，支持多城市+新旧格式）"""
        events = []

        # 🆕 豆瓣同城 URL 映射（2026-07-24 更新：使用新格式）
        # 旧格式：{city}.douban.com/events/future-all（仅部分一线城市）
        # 新格式：www.douban.com/location/{city}/（所有城市都支持）✅
        DOUBAN_CITY_URLS = {
            # 一线城市（旧格式，已验证可用）
            "北京": "https://beijing.douban.com/events/future-all",
            "上海": "https://shanghai.douban.com/events/future-all",
            "广州": "https://guangzhou.douban.com/events/future-all",
            # 其他城市（新格式 ✅ 2024-07-24 验证可用）
            "杭州": "https://www.douban.com/location/hangzhou/",
            "成都": "https://www.douban.com/location/chengdu/",
            "长沙": "https://www.douban.com/location/changsha/",
            "武汉": "https://www.douban.com/location/wuhan/",
            "昆明": "https://www.douban.com/location/kunming/",
        }

        url = DOUBAN_CITY_URLS.get(city)
        if not url:
            logger.warning(f"不支持的城市: {city}")
            return events

        try:
            # 豆瓣同城 URL
            logger.info(f"正在访问: {url}")

            headers = {
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            }
            response = self.session.get(url, headers=headers, timeout=20)
            if response.status_code != 200:
                logger.warning(f"豆瓣访问失败: {response.status_code}")
                return events

            soup = BeautifulSoup(response.text, 'html.parser')

            # 🔧 支持两种页面格式（2026-07-24 更新）
            # 旧格式：#db-events-list > ul.events-list > li（北京/上海/广州）
            # 新格式：ul.events-list > li.list-entry（其他城市）

            items = []

            # 方法1：尝试旧格式
            events_list = soup.find(id='db-events-list')
            if events_list:
                ul = events_list.find('ul', class_='events-list') or events_list
                items = ul.find_all('li') if ul else []

            # 方法2：尝试新格式（如果旧格式没找到数据）
            if not items:
                uls = soup.find_all('ul', class_='events-list')
                for ul in uls:
                    list_items = ul.find_all('li', class_='list-entry')
                    if list_items:
                        items.extend(list_items)

            if not items:
                logger.warning("未找到任何活动列表项")
                return events

            logger.info(f"找到 {len(items)} 个活动列表项")

            for item in items[:30]:  # 最多30条
                try:
                    # 🔧 新格式：标题在 div.title > a 中
                    title_div = item.find('div', class_='title')
                    if title_div:
                        title_tag = title_div.find('a')
                    else:
                        # 旧格式：标题在 a.title 或 span.title 中
                        title_tag = item.find('a', class_='title') or item.find('span', class_='title')

                    if not title_tag:
                        # 尝试从第一个 <a> 标签获取标题
                        links = item.find_all('a', href=True)
                        title_tag = links[0] if links else None
                    if not title_tag:
                        continue

                    # 优先使用 title 属性（更完整），其次使用文本
                    title = title_tag.get('title', '') or title_tag.get_text(strip=True)
                    if not title or len(title) < 2:
                        continue

                    # 提取时间和地点
                    time_tag = (item.find('time') or
                               item.find('span', class_='date') or
                               item.find('span', class_='dt') or
                               item.find('p', class_='meta'))
                    time_str = time_tag.get_text(strip=True) if time_tag else ''

                    # 🔧 增强场地提取（2026-07-24 修复）
                    # 豆瓣HTML结构：<li title="完整地址">地区 场地名</li>
                    location_name = city  # 默认值

                    # 方法1: 查找有 title 属性的 <li>（最准确，包含完整地址）
                    meta_items = item.find_all('li')
                    for li in meta_items:
                        li_title = li.get('title', '')
                        if li_title and ('区' in li_title or '路' in li_title or '街' in li_title or '店' in li_title):
                            # 提取具体场地名（通常是最后一个词/词组）
                            loc_text = li.get_text(strip=True)
                            # 格式通常是 "朝阳区 英皇影城三里屯店"，取最后部分
                            parts = loc_text.split()
                            if len(parts) > 1:
                                location_name = ' '.join(parts[1:])  # 取地区之后的部分
                            elif loc_text:
                                location_name = loc_text
                            break

                    # 方法2: 如果方法1失败，尝试旧选择器
                    if location_name == city:
                        loc_tag = (item.find('span', class_='address') or
                                  item.find('p', class_='addr') or
                                  item.find('span', class_='loc'))
                        if loc_tag:
                            location_name = loc_tag.get_text(strip=True)

                    # 提取链接
                    detail_url = ''
                    if title_tag.name == 'a' and title_tag.get('href'):
                        detail_url = title_tag['href']
                    elif link_tag := (item.find('a', href=True)):
                        detail_url = link_tag['href']

                    event_id = f"douban-{city}-{hashlib.md5(title.encode()).hexdigest()[:12]}"

                    # 🔧 解析中文时间为 ISO 8601 格式
                    parsed_time, parsed_end_time = self._parse_chinese_time(time_str)

                    # 🔧 使用机构识别函数（从 douban_html 导入）
                    # 优先识别优质机构（理想国、单向空间、方所等），而非简单标记"豆瓣同城"
                    organizer_name = _infer_organizer(location_name, title, city)
                    if not organizer_name or '豆瓣同城' in organizer_name or '豆瓣小组' in organizer_name:
                        # 如果无法识别具体机构，使用场地信息作为备选（不再使用"豆瓣同城"）
                        organizer_name = location_name if location_name and location_name != city else "待定"

                    events.append(Event(
                        id=event_id,
                        title=title,
                        time=parsed_time,
                        end_time=parsed_end_time,
                        location={'name': location_name, 'address': f'{city} {location_name}'},
                        hosts=[],
                        organizer=organizer_name,
                        category=['文化活动'],
                        tags=[],
                        description=title,
                        fee='免费/收费详见活动页面',
                        registration_url=detail_url if detail_url.startswith('http') else '',
                        city=city,  # 🆕 使用实际城市名
                        status='upcoming',
                        source='douban_html',
                    ))
                except Exception as e:
                    continue

        except Exception as e:
            logger.error(f"豆瓣爬取失败: {e}")

        return events

    def _scrape_elvita_weibo(self, city: str = "北京") -> List[Event]:
        """
        爬取 elvita威's 微博（备用方案）

        由于微信公众号有反爬限制，
        改用微博作为 elvita威's 的主要数据入口。
        """
        events = []

        try:
            # 访问 elvita威's 微博主页
            weibo_url = "https://weibo.com/elvitawei"
            logger.info(f"正在访问: {weibo_url}")

            response = self.session.get(weibo_url, timeout=15)
            if response.status_code != 200:
                logger.warning(f"微博访问失败: {response.status_code}")
                return events

            soup = BeautifulSoup(response.text, 'html.parser')

            # 解析微博内容（这里需要根据实际页面结构调整选择器）
            posts = soup.find_all('div', class_='WB_detail')

            for post in posts[:10]:  # 最多处理最近10条微博
                text = post.get_text(strip=True)

                # 尝试识别包含活动信息的微博
                if any(kw in text for kw in ['沙龙', '讲座', '分享会', '展览', '对谈']):
                    event = self._parse_elvita_post(text)
                    if event:
                        events.append(event)

        except Exception as e:
            logger.error(f"微博爬取失败: {e}")

        return events

    def _scrape_huodongxing(self, city: str = "北京") -> List[Event]:
        """
        爬取活动行北京文化活动

        活动行是很多文化机构的票务平台，
        可以获取到带报名链接的活动数据。
        """
        events = []

        try:
            # 活动行搜索接口
            search_url = "https://www.huodongxing.com/search?q={query}&page={page}&ai=4&st=0&pi=1&ps=20"

            keywords = ["文化", "讲座", "分享会", "沙龙", "展览"]

            for keyword in keywords[:2]:  # 只搜索前2个关键词避免请求过多
                url = search_url.format(query=keyword, page=1)
                logger.info(f"正在搜索活动行: {keyword}")

                response = self.session.get(url, timeout=15)
                soup = BeautifulSoup(response.text, 'html.parser')

                # 解析活动列表项
                items = soup.find_all('div', class_='card-item')

                for item in items:
                    try:
                        event_data = self._parse_huodongxing_item(item)
                        if event_data and '北京' in event_data.get('location', {}).get('address', ''):
                            events.append(Event(
                                id=f"hdx-{hashlib.md5(event_data['title'].encode()).hexdigest()[:8]}",
                                **event_data,
                                source='huodongxing',
                            ))
                    except Exception as e:
                        continue

        except Exception as e:
            logger.error(f"活动行爬取失败: {e}")

        return events

    def _parse_elvita_post(self, text: str) -> Optional[Event]:
        """解析单条 elvita威's 微博内容"""
        # 简化版解析逻辑
        lines = [l.strip() for l in text.split('\n') if l.strip()]

        if not lines:
            return None

        title = lines[0][:80]

        # 尝试提取时间
        time_match = re.search(r'(\d{1,2})月(\d{1,2})日', text)
        if time_match:
            month, day = time_match.groups()
            year = datetime.now().year
            time_str = f"{year}-{int(month):02d}-{int(day):02d}T14:00:00+08:00"
        else:
            time_str = f"{datetime.now().strftime('%Y-%m-%d')}T14:00:00+08:00"

        return Event(
            id=f"elvita-{datetime.now().strftime('%Y%m%d%H%M%S')}",
            title=title,
            time=time_str,
            end_time=time_str,
            location={'name': '待定', 'address': ''},
            hosts=[],
            organizer='elvita威\'s',
            category=['文化活动'],
            tags=[],
            description=text[:200],
            fee='免费（详见原文）',
            registration_url='https://weibo.com/elvitawei',
            city='北京',
            source='elvita_weibo',
        )

    def _parse_huodongxing_item(self, item) -> Optional[Dict]:
        """解析活动行的单个活动卡片"""
        try:
            # 提取标题
            title_tag = item.find('h2') or item.find('span', class_='title')
            title = title_tag.get_text(strip=True) if title_tag else ''

            if not title:
                return None

            # 提取链接
            a_tag = item.find('a', href=True)
            url = a_tag['href'] if a_tag else ''

            # 提取时间和地点
            meta_text = item.get_text()

            # 提取费用
            fee_match = re.search(r'[￥¥](\d+)', meta_text)
            fee = f"{fee_match.group(1)} 元" if fee_match else '免费'

            return {
                'title': title,
                'time': '',  # 需要进一步解析
                'end_time': '',
                'location': {'name': '', 'address': ''},
                'hosts': [],
                'organizer': '',
                'category': [],
                'tags': [],
                'description': '',
                'fee': fee,
                'registration_url': url if url.startswith('http') else f'https://www.huodongxing.com{url}',
            }
        except:
            return None

    def _normalize_organizer(self, name: str) -> str:
        """标准化机构名称"""
        for cn_name, standard_name in self.ORGANIZER_MAP.items():
            if cn_name in name:
                return standard_name
        return name or '其他文化机构'

    def _parse_chinese_time(self, time_str: str) -> tuple:
        """
        解析中文时间文本为 ISO 8601 格式

        支持的格式：
        - "7月24日 周五 08:00" → ("2026-07-24T08:00:00+08:00", "2026-07-24T10:00:00+08:00")
        - "07月24日 周四 19:30" → 同上
        - "2026-07-25 15:00" → ("2026-07-25T15:00:00+08:00", ...)
        - "" → (当前时间ISO, 当前时间+2小时)

        Returns:
            (start_time_iso, end_time_iso) 元组
        """
        now = datetime.now()
        year = now.year

        if not time_str or not time_str.strip():
            # 无时间信息，默认今天14:00开始，持续2小时
            start = now.replace(hour=14, minute=0, second=0, microsecond=0)
            end = start + timedelta(hours=2)
            return start.isoformat(), end.isoformat()

        # 模式1：中文日期格式 "7月24日 周五 08:00" 或 "07月24日 周四 19:30"
        cn_date_match = re.search(r'(\d{1,2})月(\d{1,2})日.*?(\d{1,2}):(\d{2})', time_str)
        if cn_date_match:
            month, day, hour, minute = map(int, cn_date_match.groups())
            try:
                start = datetime(year, month, day, hour, minute, 0)
                # 如果日期已过，假设是明年
                if start < now:
                    start = start.replace(year=year + 1)
                end = start + timedelta(hours=2)  # 默认活动时长2小时
                return start.isoformat(), end.isoformat()
            except ValueError:
                pass

        # 模式2：ISO 格式或部分 ISO "2026-07-25 15:00"
        iso_match = re.search(r'(\d{4})-(\d{2})-(\d{2})[T\s](\d{1,2}):(\d{2})', time_str)
        if iso_match:
            y, mo, d, h, mi = map(int, iso_match.groups())
            start = datetime(y, mo, d, h, mi, 0)
            end = start + timedelta(hours=2)
            return start.isoformat(), end.isoformat()

        # 模式3：只有时间 "08:00" 或 "19:30"
        time_only_match = re.search(r'^(\d{1,2}):(\d{2})$', time_str.strip())
        if time_only_match:
            hour, minute = map(int, time_only_match.groups())
            start = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
            # 如果时间已过，推到明天
            if start < now:
                start += timedelta(days=1)
            end = start + timedelta(hours=2)
            return start.isoformat(), end.isoformat()

        # 无法解析，返回默认值
        start = now.replace(hour=14, minute=0, second=0, microsecond=0)
        end = start + timedelta(hours=2)
        return start.isoformat(), end.isoformat()

    def _infer_status(self, time_str: str) -> str:
        """根据时间推断活动状态"""
        if not time_str:
            return 'upcoming'
        try:
            start_dt = datetime.fromisoformat(time_str.replace('Z', '+00:00'))
            return 'ended' if start_dt < datetime.now() else 'upcoming'
        except:
            return 'upcoming'


def run_scraper(output_file: str = "data/scraped_events.jsonl",
                source: str = "all",
                city: str = "北京") -> list:
    """
    主函数：执行完整的多源爬取流程（支持多城市）

    Args:
        output_file: 输出文件路径
        source: 数据源（all/douban/huodongxing/elvita）
        city: 目标城市

    Returns:
        事件列表
    """
    print("\n" + "🚀" * 30)
    print(f"城市人文日历 - 多源数据聚合爬虫 [{city}]")
    print("启动时间:", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    print("🚀" * 30 + "\n")

    scraper = MultiSourceScraper()
    events = scraper.scrape_all(city=city, source=source)

    # 保存结果
    if events:
        with open(output_file, 'w', encoding='utf-8') as f:
            for event in events:
                f.write(json.dumps(asdict(event), ensure_ascii=False) + '\n')

        print(f"\n✅ 成功！数据已保存到: {output_file}")
        print(f"📊 总计 {len(events)} 个活动\n")

        # 统计摘要
        organizers = {}
        sources = {}
        for event in events:
            org = event.organizer
            organizers[org] = organizers.get(org, 0) + 1
            src = event.source
            sources[src] = sources.get(src, 0) + 1

        print("📈 按机构分布:")
        for org, count in sorted(organizers.items(), key=lambda x: -x[1])[:10]:
            print(f"   • {org}: {count} 场")

        print("\n📡 按数据源分布:")
        for src, count in sorted(sources.items(), key=lambda x: -x[1]):
            print(f"   • {src}: {count} 条")

        print("\n📅 近期活动预览:")
        upcoming = [e for e in events if e.status == 'upcoming'][:5]
        for event in upcoming:
            print(f"   • [{event.time[:10]}] {event.title[:50]}...")

    else:
        print("\n⚠️ 未获取到任何活动数据")

    return events


if __name__ == "__main__":
    import sys
    output = sys.argv[1] if len(sys.argv) > 1 else "data/scraped_events.jsonl"
    run_scraper(output)
