#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
城市人文日历 - 多源聚合爬虫 v2.0
==========================================
不再只依赖豆瓣！从机构官方渠道抓取活动信息：

数据源优先级：
1. ⭐⭐⭐ 机构官方渠道（公众号/微博/小红书/官网）
2. ⭐⭐   活动行等第三方平台
3. ⭐     豆瓣同城（补充）

支持机构：
  理想国、单向空间、方所（全国各店）、三联韬奋书店、
  UCCA、PAGEONE、建投书局、SKP RDV、A4美术馆、
  谢子龙影像艺术馆、东方书店、1200bookshop 等

使用方法：
    from multi_source_scraper_v2 import MultiSourceScraperV2
    
    scraper = MultiSourceScraperV2()
    events = scraper.scrape_all(cities=["北京", "广州", "上海"])
"""

import re
import json
import time
import random
import hashlib
from typing import List, Dict, Optional, Tuple
from datetime import datetime, timedelta
from urllib.parse import quote, urljoin

import requests
from bs4 import BeautifulSoup


# ============================================================
# 🔧 统一字段标准化函数
# ============================================================

def generate_event_id(title: str, organizer: str = "") -> str:
    """根据标题和机构生成唯一ID"""
    raw = f"{title}_{organizer}_{datetime.now().strftime('%Y%m%d')}"
    return hashlib.md5(raw.encode()).hexdigest()[:12]


def standardize_event(raw_event: Dict, defaults: Dict = None) -> Dict:
    """
    将各数据源返回的非标准字段统一转换为标准格式

    标准字段: id, title, time, end_time, location, hosts, organizer,
             category, tags, description, fee, registration_url, city, source
    """
    defaults = defaults or {}

    # 提取/生成 ID
    event_id = raw_event.get('id') or generate_event_id(
        raw_event.get('title', ''),
        raw_event.get('organizer', '')
    )

    # 标准化时间字段（支持多种命名）
    time_val = (raw_event.get('time')
                or raw_event.get('event_time')
                or raw_event.get('start_time')
                or '')

    # 标准化地点字段
    location = raw_event.get('location')
    if not location or isinstance(location, str):
        location = {'name': location or defaults.get('location_name', '待定'),
                    'address': raw_event.get('address', '')}
    elif isinstance(location, dict):
        location.setdefault('name', '待定')

    # 标准化机构
    organizer = raw_event.get('organizer') or defaults.get('organizer', '未知')

    # 标准化城市
    city = raw_event.get('city') or defaults.get('city', '北京')

    # 构建标准事件对象
    return {
        'id': event_id,
        'title': raw_event.get('title', ''),
        'time': time_val,
        'end_time': (raw_event.get('end_time')
                     or raw_event.get('event_end_time')
                     or ''),
        'location': location,
        'hosts': raw_event.get('hosts', []),
        'organizer': organizer,
        'category': raw_event.get('category', ['讲座', '分享会']),
        'tags': raw_event.get('tags', []),
        'description': (raw_event.get('description')
                        or raw_event.get('summary')
                        or raw_event.get('raw_text', ''))[:800],
        'fee': raw_event.get('fee', '免费（需报名）'),
        'registration_url': (raw_event.get('registration_url')
                             or raw_event.get('url', '')
                             or raw_event.get('link', '')),
        'city': city,
        'source': raw_event.get('source', '多源聚合'),
    }


# ============================================================
# 配置：优质机构官方渠道白名单
# ============================================================

INSTITUTION_CHANNELS = {
    # 理想国 imaginist
    "理想国": {
        "name": "理想国 imaginist",
        "weibo": "理想国imaginist",
        "wechat_id": "imaginist",
        "xiaohongshu": "理想国imaginist",
        "website": "https://www.imaginist.com.cn",
        "priority": 1,  # 最高优先级
        "cities": ["北京", "全国"],
    },
    
    # 方所 Fangsuo（多城市）
    "方所": {
        "name": "方所",
        "weibo_accounts": ["方所广州店", "方所北京店", "方所成都店", "方所青岛店"],
        "wechat_ids": ["方所北京店", "fangsuo_commune"],
        "xiaohongshu": "方所北京店",
        "website": "https://www.fangsuo.com",
        "multi_city": True,
        "cities": {
            "广州": {"weibo": "方所广州店", "address": "广州市天河区天河路383号太古汇MU35号"},
            "北京": {"wechat": "方所北京店", "address": "北京市朝阳区望京街8号万科时代中心B座"},
            "成都": {"weibo": "方所成都店", "address": "成都市锦江区中纱帽街8号远洋太古里M68-70号"},
            "青岛": {"weibo": "方所青岛店", "address": "青岛市市南区山东路6号甲万象城B168号"},
            "重庆": {"address": "重庆市江北区渝北四村龙湖时代天街A馆"},
        },
        "priority": 2,
    },
    
    # 单向空间 OWSPACE
    "单向空间": {
        "name": "单向空间 OWSPACE",
        "weibo": "单向空间OWSPACE",
        "wechat_id": "owspace_wechat",
        "website": "https://www.owspace.com",
        "huodongxing_url": "https://www.huodongxing.com/search?q=单向空间",
        "priority": 2,
        "cities": ["北京", "顺德/佛山", "杭州"],
    },
    
    # 三联韬奋书店
    "三联韬奋书店": {
        "name": "三联韬奋书店",
        "wechat_id": "sanliantushu",
        "website": None,  # 主要靠公众号
        "priority": 3,
        "cities": ["北京", "成都"],
    },
    
    # UCCA 尤伦斯当代艺术中心
    "UCCA": {
        "name": "UCCA 尤伦斯当代艺术中心",
        "website": "https://www.ucca.org.cn",
        "weibo": "UCCA尤伦斯当代艺术中心",
        "wechat_id": "UCCArtCenter",
        "priority": 4,
        "cities": ["北京"],
    },
    
    # PAGEONE
    "PAGEONE": {
        "name": "PAGEONE 书店",
        "wechat_id": "pageonebookstore",
        "website": "https://www.pageonebj.com",
        "priority": 4,
        "cities": ["北京"],
    },
    
    # 建投书局
    "建投书局": {
        "name": "建投书局",
        "wechat_id": "jicbookstore",
        "priority": 4,
        "cities": ["上海", "北京"],
    },
    
    # A4 美术馆
    "A4美术馆": {
        "name": "A4 当代美术馆",
        "website": "https://www.a4am.cn",
        "wechat_id": "A4AM_Official",
        "priority": 5,
        "cities": ["成都"],
    },
    
    # 其他优质场馆
    "谢子龙影像": {
        "name": "谢子龙影像艺术馆",
        "city": "长沙",
        "priority": 6,
    },
    "李自健美术馆": {
        "name": "李自健美术馆",
        "city": "长沙",
        "priority": 6,
    },
    "东方书店": {
        "name": "东方书店",
        "city": "昆明",
        "priority": 6,
    },
}


# ============================================================
# 数据源适配器
# ============================================================

class WeiboScraper:
    """微博官方账号爬虫"""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X)',
            'Accept': 'application/json',
            'Referer': 'https://m.weibo.cn/',
        })
    
    def search_account_posts(self, account_name: str, keyword: str = None) -> List[Dict]:
        """
        搜索某微博账号的帖子，提取活动信息
        
        注意：微博有反爬机制，实际使用可能需要：
        - Cookie 登录
        - 或通过第三方 API（如微热点）
        - 或手动维护 URL 列表
        """
        results = []
        
        try:
            # 方法1：尝试搜索接口
            url = f"https://m.weibo.cn/api/container/getIndex?containerid=100103type%3D1%26q%3D{quote(account_name)}"
            resp = self.session.get(url, timeout=10)
            
            if resp.status_code == 200:
                data = resp.json()
                posts = self._extract_posts(data)
                for post in posts:
                    event = self._parse_event_from_post(post, account_name)
                    if event and (not keyword or keyword in event.get('title', '')):
                        results.append(event)
        
        except Exception as e:
            print(f"   ⚠️ 微博抓取失败 ({account_name}): {e}")
        
        return results
    
    def _extract_posts(self, data: dict) -> list:
        """从 API 返回数据中提取帖子列表"""
        posts = []
        try:
            cards = data.get('data', {}).get('cards', [])
            for card in cards:
                mblog = card.get('mblog', {})
                if mblog:
                    posts.append(mblog)
        except Exception:
            pass
        return posts
    
    def _parse_event_from_post(self, post: dict, account_name: str) -> Optional[Dict]:
        """从微博帖子解析活动信息 → 返回标准字段格式"""
        text = post.get('text', '')

        # 检查是否包含活动关键词
        activity_keywords = ['分享会', '对谈', '新书', '讲座', '展览', '签售', '沙龙']
        if not any(kw in text for kw in activity_keywords):
            return None

        # 提取时间
        time_match = re.search(r'(\d{1,2})月(\d{1,2})日[^\d]*(\d{1,2}):(\d{2})', text)
        event_time = None
        if time_match:
            month, day, hour, minute = time_match.groups()
            year = datetime.now().year
            try:
                event_time = datetime(year, int(month), int(day), int(hour), int(minute))
            except ValueError:
                pass

        # 提取标题（通常在第一行或 ## 标记内）
        title_match = re.search(r'#([^#]+)#', text)
        title = title_match.group(1) if title_match else text[:50]

        # 清理 HTML 标签
        title = re.sub(r'<[^>]+>', '', title)

        # 推测机构（从微博账号名）
        organizer_map = {
            '理想国imaginist': '理想国',
            '方所北京店': '方所',
            '方所广州店': '方所',
            '单向空间OWSPACE': '单向空间',
            'UCCA尤伦斯': 'UCCA尤伦斯当代艺术中心',
        }
        organizer = organizer_map.get(account_name, account_name)

        # 构建原始事件并标准化
        raw_event = {
            'title': title.strip(),
            'time': event_time.isoformat() + '+08:00' if event_time else '',
            'description': re.sub(r'<[^>]+>', '', text)[:500],
            'organizer': organizer,
            'source': f'微博@{account_name}',
        }

        return standardize_event(raw_event, defaults={
            'organizer': organizer,
            'city': '北京'  # 微博默认北京，后续可优化
        })


class WeChatArticleScraper:
    """微信公众号文章爬虫（通过搜狗微信搜索）"""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)',
        })
    
    def search_articles(self, keyword: str, count: int = 10) -> List[Dict]:
        """
        通过搜狗微信搜索抓取公众号文章
        
        可搜索的关键词：
        - "方所 活动"
        - "理想国 新书"
        - "单向空间 讲座"
        """
        results = []
        
        try:
            # 搜狗微信搜索
            url = f"https://weixin.sogou.com/weixin?type=2&query={quote(keyword)}"
            resp = self.session.get(url, timeout=15)
            
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, 'html.parser')
                
                articles = soup.find_all('div', class_='txt-box')
                for article in articles[:count]:
                    event = self._parse_article(article, keyword)
                    if event:
                        results.append(event)
                        
        except Exception as e:
            print(f"   ⚠️ 微信文章搜索失败 ({keyword}): {e}")
        
        return results
    
    def _parse_article(self, article_elem, keyword: str) -> Optional[Dict]:
        """解析微信文章，提取活动信息 → 返回标准字段格式"""
        try:
            # 标题
            title_elem = article_elem.find('h3')
            title = title_elem.get_text(strip=True) if title_elem else ''

            # 链接
            link_elem = article_elem.find('a')
            url = link_elem['url'] if link_elem and link_elem.get('url') else ''

            # 摘要
            summary_elem = article_elem.find('p', class_='txt-info')
            summary = summary_elem.get_text(strip=True) if summary_elem else ''

            # 公众号名（用于推测机构）
            account_elem = article_elem.find('a', class_='account')
            account = account_elem.get_text(strip=True) if account_elem else ''

            # 发布时间
            time_elem = article_elem.find('span', class_='s2')
            publish_time = time_elem.get_text(strip=True) if time_elem else ''

            # 过滤：必须有活动相关关键词
            activity_keywords = ['活动', '讲座', '分享会', '新书', '对谈', '展览', '沙龙', '招募']
            combined_text = f"{title} {summary}"
            if not any(kw in combined_text for kw in activity_keywords):
                return None

            # 解析活动时间
            event_time = self._extract_time_from_text(f"{title} {summary}")

            # 🔧 推测机构和地点
            organizer = self._guess_organizer_from_account(account)
            location_name, city = self._guess_location_from_text(f"{title} {summary}", keyword)

            # 返回标准格式
            raw_event = {
                'title': title,
                'time': event_time,
                'description': summary,
                'url': url,
                'organizer': organizer,
                'city': city,
                'source': f'公众号@{account}',
            }

            # 使用标准化函数转换
            return standardize_event(raw_event, defaults={
                'location_name': location_name,
                'organizer': organizer,
                'city': city
            })

        except Exception as e:
            # 调试：打印解析失败的错误
            print(f"      [DEBUG] 文章解析失败: {e}")
            return None

    def _guess_organizer_from_account(self, account: str) -> str:
        """根据公众号名推测机构"""
        account_mapping = {
            '理想国imaginist': '理想国',
            '理想国': '理想国',
            '方所北京店': '方所',
            '方所文化': '方所',
            'fangsuo_commune': '方所',
            '单向空间OWSPACE': '单向空间',
            '单向空间': '单向空间',
            'owspace_wechat': '单向空间',
            'UCCArtCenter': 'UCCA尤伦斯当代艺术中心',
            'pageonebookstore': 'PAGEONE书店',
            '三联韬奋书店': '三联韬奋书店',
            'sanliantushu': '三联韬奋书店',
            'jicbookstore': '建投书局',
        }
        for key, org in account_mapping.items():
            if key.lower() in account.lower():
                return org
        return account or '未知'

    def _guess_location_from_text(self, text: str, keyword: str) -> Tuple[str, str]:
        """从文本中推测地点和城市"""
        # 常见地点关键词
        location_patterns = [
            r'([^，。；\n]{2,20}(?:书店|美术馆|艺术中心|图书馆|画廊|剧场))',
            r'(?:地点|地址|位置)[：:]\s*([^\n，。;]+)',
            r'(@[^\n，。;]{2,20})',
        ]

        for pattern in location_patterns:
            match = re.search(pattern, text)
            if match:
                loc = match.group(1).strip()
                if len(loc) >= 2:
                    return loc, self._guess_city_from_loc(loc)

        # 从关键词推测城市
        city = self._guess_city_from_keyword(keyword)
        return '待定', city

    def _guess_city_from_loc(self, loc: str) -> str:
        """从地点名称推测城市"""
        city_keywords = {
            '北京': ['北京', '五棵松', '望京', '朝阳', '海淀', '798', '三里屯'],
            '上海': ['上海', '静安', '徐汇', '浦东', '外滩', '新天地'],
            '广州': ['广州', '天河', '太古汇', '珠江'],
            '成都': ['成都', '太古里', '锦江'],
            '杭州': ['杭州', '西湖'],
            '深圳': ['深圳', '南山', '福田'],
        }
        for city, keywords in city_keywords.items():
            if any(kw in loc for kw in keywords):
                return city
        return '北京'

    def _guess_city_from_keyword(self, keyword: str) -> str:
        """从搜索关键词推测城市"""
        for city in ['北京', '上海', '广州', '成都', '杭州', '深圳', '武汉', '长沙', '昆明']:
            if city in keyword:
                return city
        return '北京'
    
    def _extract_time_from_text(self, text: str) -> str:
        """从文本中提取活动时间"""
        patterns = [
            r'(\d{4})年(\d{1,2})月(\d{1,2})日',
            r'(\d{1,2})月(\d{1,2})日[^\d]*(\d{1,2}):(\d{2})',
            r'(\d{1,2})\.(\d{1,2})',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                groups = match.groups()
                try:
                    if len(groups) == 3 and '/' not in groups[0]:
                        year, month, day = int(groups[0]), int(groups[1]), int(groups[2])
                        return f"{year}-{month:02d}-{day:02d}T14:00:00+08:00"
                    elif len(groups) == 4:
                        month, day, hour, minute = groups
                        year = datetime.now().year
                        return f"{year}-{int(month):02d}-{int(day):02d}T{int(hour)}:{int(minute)}:00+08:00"
                except ValueError:
                    continue
        
        return ''


class HuodongxingScraper:
    """活动行平台爬虫"""
    
    BASE_URL = "https://www.huodongxing.com"
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)',
        })
    
    def search_events(self, query: str, city: str = "", max_pages: int = 3) -> List[Dict]:
        """
        在活动行上搜索活动
        
        支持的查询：
        - 机构名："理想国"、"方所"、"单向空间"
        - 主题："哲学"、"文学"、"展览"
        """
        results = []
        
        for page in range(1, max_pages + 1):
            try:
                params = {
                    'q': query,
                    'pi': page,
                    'city': city,
                }
                url = f"{self.BASE_URL}/search"
                resp = self.session.get(url, params=params, timeout=15)
                
                if resp.status_code == 200:
                    soup = BeautifulSoup(resp.text, 'html.parser')
                    events = self._parse_search_results(soup, query)
                    results.extend(events)
                    
                    if len(events) < 10:  # 没有更多结果了
                        break
                        
                time.sleep(1)  # 礼貌间隔
                
            except Exception as e:
                print(f"   ⚠️ 活动行搜索失败 (页{page}): {e}")
                break
        
        return results
    
    def _parse_search_results(self, soup: BeautifulSoup, query: str) -> List[Dict]:
        """解析活动行搜索结果页面 → 返回标准字段格式"""
        events = []

        # 活动行的事件卡片
        for card in soup.find_all('div', class_='event-list'):
            try:
                # 标题和链接
                title_elem = card.find('h2') or card.find('a', class_='title')
                if not title_elem:
                    continue

                title = title_elem.get_text(strip=True)
                link = title_elem.get('href', '')
                if link and not link.startswith('http'):
                    link = urljoin(self.BASE_URL, link)

                # 时间
                time_elem = card.find('span', class_='date') or card.find('td', class_='time')
                event_time = time_elem.get_text(strip=True) if time_elem else ''

                # 地点
                location_elem = card.find('span', class_='location') or card.find('td', class_='addr')
                location_name = location_elem.get_text(strip=True) if location_elem else ''

                # 价格
                price_elem = card.find('span', class_='price')
                fee = price_elem.get_text(strip=True) if price_elem else ''

                # 构建原始事件并标准化
                raw_event = {
                    'title': title,
                    'time': event_time,
                    'description': '',
                    'url': link,
                    'fee': fee or '免费',
                    'organizer': query,  # 用搜索词作为机构名
                    'source': '活动行',
                }

                event = standardize_event(raw_event, defaults={
                    'location_name': location_name or f'{query}合作场地',
                    'organizer': query,
                    'city': '北京'  # 活动行默认北京，后续可优化
                })

                events.append(event)

            except Exception as e:
                print(f"      [DEBUG] 活动行卡片解析失败: {e}")
                continue

        return events


class InstitutionWebsiteScraper:
    """机构官网活动页面爬虫"""
    
    INSTITUTION_URLS = {
        "理想国": "https://www.imaginist.com.cn/events",
        "UCCA": "https://www.ucca.org.cn/events",
        "PAGEONE": "https://www.pageonebj.com/events",
        "A4美术馆": "https://www.a4am.cn/exhibitions",
        "单向空间": "https://www.owspace.com/events",
    }
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)',
        })
    
    def scrape_institution(self, institution: str) -> List[Dict]:
        """抓取指定机构的官网活动"""
        results = []
        url = self.INSTITUTION_URLS.get(institution)
        
        if not url:
            print(f"   ⚠️ 未知机构: {institution}")
            return results
        
        try:
            resp = self.session.get(url, timeout=20)
            
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, 'html.parser')
                events = self._parse_events_page(soup, institution)
                results.extend(events)
                
        except Exception as e:
            print(f"   ⚠️ 官网抓取失败 ({institution}): {e}")
        
        return results
    
    def _parse_events_page(self, soup: BeautifulSoup, institution: str) -> List[Dict]:
        """解析机构官网的活动列表"""
        events = []
        
        # 通用解析逻辑（不同网站结构可能需要调整）
        for item in soup.find_all(['div', 'article', 'li'], class_=re.compile(r'event|activity|exhibition')):
            try:
                title_elem = item.find(['h2', 'h3', 'h4', 'a']) or item
                title = title_elem.get_text(strip=True)[:100]
                
                if not title or len(title) < 5:
                    continue
                
                # 时间
                time_elem = item.find(class_=re.compile(r'time|date')) or item.find('time')
                event_time = time_elem.get_text(strip=True) if time_elem else ''
                
                # 链接
                link_elem = item.find('a', href=True)
                url = link_elem['href'] if link_elem else ''
                
                # 描述
                desc_elem = item.find(class_=re.compile(r'desc|summary|intro'))
                description = desc_elem.get_text(strip=True)[:300] if desc_elem else ''
                
                events.append({
                    'title': title,
                    'time': event_time,
                    'description': description,
                    'url': url,
                    'organizer': institution,
                    'source': f'{institution}官网',
                })
                
            except Exception:
                continue
        
        return events


# ============================================================
# 主聚合器
# ============================================================

class MultiSourceScraperV2:
    """
    多源聚合爬虫 v2.0
    
    使用方法：
        scraper = MultiSourceScraperV2()
        events = scraper.scrape_all(cities=["北京", "广州"])
    """
    
    def __init__(self):
        self.weibo_scraper = WeiboScraper()
        self.wechat_scraper = WeChatArticleScraper()
        self.hdx_scraper = HuodongxingScraper()
        self.website_scraper = InstitutionWebsiteScraper()
        
        # 质量过滤关键词
        self.spam_keywords = [
            '观影', '音乐会', '脱口秀', '魔术', '喜剧', '话剧', '剧本杀',
            '社交', '创业', '相亲', '旅游团', '派对', '酒局',
            '猫眼', '互友旅行', '贤Movie',
        ]
        
        # 高质量信号
        self.quality_signals = [
            '讲座', '分享会', '对谈', '新书发布', '读书会', '沙龙',
            '学术', '哲学', '文学', '历史', '艺术', '诗歌',
            '阿伦特', '福柯', '海德格尔', '康德', '尼采', '维特根斯坦',
        ]
    
    def scrape_all(self, cities: List[str] = None, institutions: List[str] = None) -> List[Dict]:
        """
        全渠道抓取活动
        
        Args:
            cities: 目标城市列表（None = 所有城市）
            institutions: 目标机构列表（None = 所有机构）
        
        Returns:
            合并去重后的活动列表
        """
        all_events = []
        cities = cities or ["北京", "上海", "广州", "深圳", "杭州", "成都", "武汉", "长沙", "昆明"]
        institutions = institutions or list(INSTITUTION_CHANNELS.keys())
        
        print("=" * 60)
        print("🔍 多源聚合爬虫 v2.0 启动")
        print("=" * 60)
        
        # ====== 1. 微博官方账号 ======
        print("\n📱 [1/4] 抓取微博官方账号...")
        all_events.extend(self._scrape_weibo(institutions))
        
        # ====== 2. 公众号文章 ======
        print("\n💬 [2/4] 搜索公众号文章...")
        all_events.extend(self._scrape_wechat(institutions, cities))
        
        # ====== 3. 活动行平台 ======
        print("\n📅 [3/4] 搜索活动行...")
        all_events.extend(self._scrape_huodongxing(institutions, cities))
        
        # ====== 4. 机构官网 ======
        print("\n🌐 [4/4] 抓取机构官网...")
        all_events.extend(self._scrape_websites(institutions))
        
        # ====== 过滤 & 去重 ======
        filtered = self._filter_quality(all_events)
        deduped = self._deduplicate(filtered)
        
        print(f"\n{'=' * 60}")
        print(f"📊 抓取完成")
        print(f"   原始数据: {len(all_events)} 条")
        print(f"   质量过滤: ✅ {len(filtered)} 条 / ❌ {len(all_events) - len(filtered)} 条被过滤")
        print(f"   去重后: {len(deduped)} 条")
        print(f"{'=' * 60}")
        
        return deduped
    
    def _scrape_weibo(self, institutions: List[str]) -> List[Dict]:
        """抓取微博"""
        events = []
        
        for inst_name, config in INSTITUTION_CHANNELS.items():
            accounts = config.get('weibo_accounts', [config.get('weibo')] if config.get('weibo') else [])
            
            for account in accounts:
                if not account:
                    continue
                    
                print(f"   📱 @{account}", end="")
                posts = self.weibo_scraper.search_account_posts(account)
                
                for post in posts:
                    post['city'] = self._guess_city(post, config)
                    post['organizer'] = inst_name
                
                events.extend(posts)
                print(f" → {len(posts)} 条")
                
                time.sleep(random.uniform(1, 3))  # 礼貌间隔
        
        return events
    
    def _scrape_wechat(self, institutions: List[str], cities: List[str]) -> List[Dict]:
        """搜索公众号文章"""
        events = []
        
        # 构建搜索关键词
        queries = []
        for inst in institutions[:5]:  # 限制数量避免请求过多
            config = INSTITUTION_CHANNELS.get(inst, {})
            wechat_id = config.get('wechat_id', inst)
            queries.append(f"{wechat_id} 活动")
            queries.append(f"{inst} 讲座")
        
        # 城市相关
        for city in cities[:3]:
            queries.append(f"{city} 文化活动")
            queries.append(f"{city} 讲座 分享会")
        
        for query in queries[:10]:  # 限制总请求数
            print(f"   💬 搜索: \"{query}\"", end="")
            articles = self.wechat_scraper.search_articles(query, count=5)
            
            for article in articles:
                article['city'] = self._guess_city(article, {})
                article['organizer'] = self._guess_organizer(article.get('account', ''), institutions)
            
            events.extend(articles)
            print(f" → {len(articles)} 条")
            
            time.sleep(random.uniform(1, 2))
        
        return events
    
    def _scrape_huodongxing(self, institutions: List[str], cities: List[str]) -> List[Dict]:
        """搜索活动行"""
        events = []
        
        # 按机构搜索
        for inst in institutions[:5]:
            print(f"   📅 搜索: \"{inst}\"", end="")
            results = self.hdx_scraper.search_events(inst)
            
            for r in results:
                r['organizer'] = inst
            
            events.extend(results)
            print(f" → {len(results)} 条")
        
        # 按城市+主题搜索
        quality_topics = ['哲学', '文学', '艺术', '历史', '诗歌', '新书分享']
        for topic in quality_topics[:3]:
            print(f"   📅 搜索: \"{topic}\"", end="")
            results = self.hdx_scraper.search_events(topic)
            events.extend(results)
            print(f" → {len(results)} 条")
        
        return events
    
    def _scrape_websites(self, institutions: List[str]) -> List[Dict]:
        """抓取机构官网"""
        events = []
        
        for inst in institutions:
            if inst not in InstitutionWebsiteScraper.INSTITUTION_URLS:
                continue
                
            print(f"   🌐 {inst} 官网", end="")
            results = self.website_scraper.scrape_institution(inst)
            
            for r in results:
                r['city'] = INSTITUTION_CHANNELS.get(inst, {}).get('cities', [''])[0]
            
            events.extend(results)
            print(f" → {len(results)} 条")
            
            time.sleep(2)
        
        return events
    
    def _filter_quality(self, events: List[Dict]) -> List[Dict]:
        """质量过滤"""
        filtered = []
        
        for event in events:
            title = event.get('title', '')
            desc = event.get('description', '') or event.get('raw_text', '')
            combined = f"{title} {desc}".lower()
            
            # 排除垃圾
            is_spam = any(kw in combined for kw in self.spam_keywords)
            if is_spam:
                continue
            
            # 优先保留高质量
            has_quality_signal = any(sig in combined for sig in self.quality_signals)
            
            # 必须有基本字段
            if not title or len(title) < 4:
                continue
            
            event['_quality_score'] = 5 + (2 if has_quality_signal else 0)
            filtered.append(event)
        
        # 按质量排序
        filtered.sort(key=lambda x: x.get('_quality_score', 0), reverse=True)
        
        return filtered
    
    def _deduplicate(self, events: List[Dict]) -> List[Dict]:
        """基于标题相似度去重"""
        seen_titles = set()
        unique = []
        
        for event in events:
            title = event.get('title', '').strip()[:30]
            
            # 简单去重：标题前30字符相同则视为重复
            title_key = re.sub(r'[^\u4e00-\u9fa5a-zA-Z0-9]', '', title).lower()
            
            if title_key not in seen_titles or len(title_key) < 10:
                seen_titles.add(title_key)
                unique.append(event)
        
        return unique
    
    def _guess_city(self, event: Dict, config: dict) -> str:
        """根据事件信息和机构配置猜测城市"""
        # 先检查机构配置
        if 'cities' in config:
            if isinstance(config['cities'], dict):
                # 多城市机构，需要进一步判断
                return list(config['cities'].keys())[0]
            elif isinstance(config['cities'], list):
                return config['cities'][0]
        
        # 从文本中提取城市
        text = f"{event.get('title', '')} {event.get('location', '')} {event.get('description', '')}"
        
        city_patterns = {
            '北京': r'北京|望京|朝阳|海淀|郎园',
            '上海': r'上海|徐汇|静安|虹口|爱琴海',
            '广州': r'广州|天河|太古汇|方所.*广州',
            '深圳': r'深圳|南山|福田|华侨城',
            '杭州': r'杭州|良渚|西湖',
            '成都': r'成都|太古里|锦江|方所.*成都',
            '武汉': r'武汉|卓尔|光谷',
            '长沙': r'长沙|谢子龙|李自健',
            '昆明': r'昆明|东方书店|五华',
        }
        
        for city, pattern in city_patterns.items():
            if re.search(pattern, text):
                return city
        
        return '北京'  # 默认
    
    def _guess_organizer(self, account_name: str, institutions: List[str]) -> str:
        """根据公众号名称推测所属机构"""
        for inst in institutions:
            if inst in account_name or account_name in inst:
                return inst
        
        # 特殊映射
        account_mapping = {
            'fangsuo': '方所',
            'imaginist': '理想国',
            'owspace': '单向空间',
            'ucca': 'UCCA',
            'pageone': 'PAGEONE',
            'sanlian': '三联韬奋书店',
        }
        
        for key, org in account_mapping.items():
            if key in account_name.lower():
                return org
        
        return account_name


# ============================================================
# 测试 / 使用示例
# ============================================================

if __name__ == "__main__":
    scraper = MultiSourceScraperV2()
    
    print("\n" + "=" * 60)
    print("🧪 多源爬虫测试模式")
    print("=" * 60)
    
    # 测试单个数据源
    print("\n【测试1】活动行搜索 - 方所")
    hdx_events = scraper.hdx_scraper.search_events("方所", max_pages=1)
    for e in hdx_events[:3]:
        print(f"  📌 {e.get('title', '?')} | {e.get('time', '?')}")
    
    print("\n【测试2】公众号搜索 - 理想国")
    wx_events = scraper.wechat_scraper.search_articles("理想国 新书", count=3)
    for e in wx_events[:3]:
        print(f"  📌 {e.get('title', '?')} | @{e.get('account', '?')}")
    
    print("\n【测试3】全渠道抓取（仅广州）")
    gz_events = scraper.scrape_all(cities=["广州"], institutions=["方所", "理想国"])
    for e in gz_events[:5]:
        print(f"  📌 [{e.get('organizer', '?')}] {e.get('title', '?')}")
