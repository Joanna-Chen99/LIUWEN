# -*- coding: utf-8 -*-
"""
elvita威's 数据源爬虫
======================
爬取 elvita威's 每周发布的「本周沙龙讲座推荐」文章，
提取北京地区所有文艺活动信息。

数据源说明：
- 公众号：elvita威的生活笔记
- 发布频率：每周四/周五
- 内容格式：图文混排，每条活动包含标题、时间、地点、嘉宾、报名方式等

技术方案：
1. 通过搜狗微信搜索 API 获取最新文章列表
2. 解析文章正文提取结构化活动数据
3. 输出 JSON Lines 格式，兼容云数据库导入

作者：城市人文日历项目组
日期：2026-07-23
"""

import re
import json
import logging
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from dataclasses import dataclass, asdict

import requests
from bs4 import BeautifulSoup

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


@dataclass
class Event:
    """活动数据模型"""
    id: str
    title: str
    time: str  # ISO 8601 格式
    end_time: str  # ISO 8601 格式
    location: Dict[str, str]  # {name, address}
    hosts: List[str]
    organizer: str
    category: List[str]
    tags: List[str]
    description: str
    fee: str
    registration_url: str
    city: str
    status: str = "upcoming"  # upcoming / ended / cancelled
    source: str = "elvita_weis"  # 数据来源标记


class ElvitaWeisScraper:
    """elvita威's 爬虫主类"""

    # 搜狗微信搜索 API
    SOGOU_WECHAT_SEARCH_URL = "https://weixin.sogou.com/weixin?type=2&query={query}&page={page}"
    SOGOU_BASE_URL = "https://weixin.sogou.com"

    # elvita威's 公众号标识
    ACCOUNT_NAME = "elvita威的生活笔记"
    KEYWORDS = ["elvita威", "本周沙龙", "本周讲座", "北京文艺", "沙龙推荐"]

    # 常见机构名称映射（用于标准化 organizer 字段）
    ORGANIZER_MAP = {
        "理想国": "理想国",
        "imaginist": "理想国",
        "单向空间": "单向空间",
        "单向街": "单向空间",
        "方所": "方所",
        "UCCA": "UCCA尤伦斯当代艺术中心",
        "尤伦斯": "UCCA尤伦斯当代艺术中心",
        "PAGEONE": "PAGEONE",
        "SKP": "SKP RENDEZ-VOUS",
        "RDV": "SKP RENDEZ-VOUS",
        "RENDEZ-VOUS": "SKP RENDEZ-VOUS",
        "三联": "三联韬奋书店",
        "三联韬奋": "三联韬奋书店",
        "建投书局": "建投书局",
        "中信书店": "中信书店",
        "首都图书馆": "首都图书馆",
        "首图": "首都图书馆",
        "中华书局": "中华书局",
        "中间美术馆": "中间美术馆",
        "模范书局": "模范书局",
        "Jetlag Books": "Jetlag Books",
        "naive理想国": "naive理想国",
    }

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
        })

    def search_articles(self, keyword: str = "elvita威 本周沙龙", max_pages: int = 3) -> List[Dict]:
        """
        通过搜狗微信搜索获取 elvita威's 的最新文章列表

        Args:
            keyword: 搜索关键词
            max_pages: 最大搜索页数

        Returns:
            文章列表，每项包含 {title, url, date, snippet}
        """
        articles = []

        for page in range(1, max_pages + 1):
            try:
                url = self.SOGOU_WECHAT_SEARCH_URL.format(
                    query=keyword,
                    page=page
                )
                logger.info(f"正在搜索第 {page} 页: {url}")

                response = self.session.get(url, timeout=15)
                response.encoding = 'utf-8'
                soup = BeautifulSoup(response.text, 'html.parser')

                # 解析搜索结果
                results = soup.find_all('div', class_='txt-box')
                if not results:
                    logger.warning(f"第 {page} 页没有找到结果")
                    break

                for item in results:
                    try:
                        title_tag = item.find('h3')
                        if not title_tag:
                            continue

                        a_tag = title_tag.find('a')
                        if not a_tag:
                            continue

                        title = a_tag.get_text(strip=True)
                        url = a_tag.get('href', '')

                        # 处理搜狗重定向链接
                        if url.startswith('/link?'):
                            url = self.SOGOU_BASE_URL + url

                        # 验证是否是 elvita威's 的文章
                        if not any(kw in title for kw in self.KEYWORDS):
                            continue

                        # 提取日期
                        date_str = ""
                        span_tag = item.find('span', class_='s2')
                        if span_tag:
                            date_str = span_tag.get_text(strip=True)

                        articles.append({
                            'title': title,
                            'url': url,
                            'date': date_str,
                        })

                    except Exception as e:
                        logger.warning(f"解析单条结果失败: {e}")
                        continue

                logger.info(f"第 {page} 页找到 {len(results)} 条结果")

            except Exception as e:
                logger.error(f"搜索第 {page} 页失败: {e}")
                break

        logger.info(f"共找到 {len(articles)} 篇相关文章")
        return articles

    def parse_article(self, article_url: str) -> List[Event]:
        """
        解析单篇文章，提取所有活动信息

        Args:
            article_url: 文章 URL

        Returns:
            活动列表
        """
        events = []

        try:
            logger.info(f"正在解析文章: {article_url}")

            response = self.session.get(article_url, timeout=20)
            response.encoding = 'utf-8'
            soup = BeautifulSoup(response.text, 'html.parser')

            # 找到文章正文区域
            content_div = soup.find('div', id='js_content') or soup.find('div', class_='rich_media_content')
            if not content_div:
                logger.warning("未找到文章正文区域")
                return events

            # 提取所有文本段落
            paragraphs = content_div.find_all(['p', 'section'])

            current_event = None
            event_count = 0

            for p in paragraphs:
                text = p.get_text(strip=True)

                if not text or len(text) < 5:
                    continue

                # 尝试识别活动标题（通常包含特殊符号或关键词）
                if self._is_event_title(text):
                    # 保存上一个活动
                    if current_event and current_event.get('title'):
                        event = self._build_event(current_event, event_count)
                        if event:
                            events.append(event)
                            event_count += 1

                    # 开始新活动
                    current_event = {
                        'raw_title': text,
                        'raw_text': text + "\n",
                        'paragraphs': [text],
                    }

                elif current_event:
                    # 累积活动内容
                    current_event['raw_text'] += text + "\n"
                    current_event['paragraphs'].append(text)

            # 不要忘记最后一个活动
            if current_event and current_event.get('title'):
                event = self._build_event(current_event, event_count)
                if event:
                    events.append(event)

            logger.info(f"从文章中解析出 {len(events)} 个活动")

        except Exception as e:
            logger.error(f"解析文章失败: {e}")

        return events

    def _is_event_title(self, text: str) -> bool:
        """
        判断文本是否是活动标题

        标题特征：
        - 包含嘉宾名字 × 或 ：符号
        - 包含《》书名号
        - 以时间开头（如"7月25日"）
        - 包含"分享会"、"对谈"、"讲座"、"展览"等关键词
        """
        title_patterns = [
            r'^【.*】',  # 【】包裹
            r'.*[×|×].*',  # 包含 ×
            r'.*[:：].*《.*》',  # : 《》
            r'^\d+月\d+日',  # 日期开头
            r'(分享会|对谈|讲座|展览|签售|沙龙|工作坊)',  # 活动类型
            r'《.+》',  # 书名号
        ]

        for pattern in title_patterns:
            if re.search(pattern, text):
                # 排除过短或明显非标题的文本
                if 10 < len(text) < 100:
                    return True

        return False

    def _build_event(self, raw_data: Dict, index: int) -> Optional[Event]:
        """
        从原始解析数据构建标准化的 Event 对象

        Args:
            raw_data: 原始解析数据
            index: 活动序号

        Returns:
            Event 对象或 None
        """
        try:
            text = raw_data['raw_text']
            title = raw_data['raw_title']

            # 提取时间
            time_info = self._extract_time(text)
            if not time_info:
                logger.warning(f"无法提取活动时间: {title}")
                return None

            # 提取地点
            location = self._extract_location(text)

            # 提取嘉宾
            hosts = self._extract_hosts(title, text)

            # 提取主办方
            organizer = self._extract_organizer(text)

            # 提取费用
            fee = self._extract_fee(text)

            # 提取报名方式
            reg_url = self._extract_registration_url(raw_data.get('paragraphs', []))

            # 生成 ID
            event_id = f"elvita-{datetime.now().strftime('%Y%m%d')}-{index:03d}"

            # 判断状态
            status = "upcoming"
            if time_info.get('start'):
                try:
                    start_dt = datetime.fromisoformat(time_info['start'].replace('Z', '+00:00'))
                    if start_dt < datetime.now():
                        status = "ended"
                except:
                    pass

            event = Event(
                id=event_id,
                title=self._clean_title(title),
                time=time_info['start'],
                end_time=time_info.get('end', time_info['start']),
                location=location,
                hosts=hosts,
                organizer=organizer,
                category=self._extract_category(text),
                tags=self._extract_tags(title, text),
                description=text[:200] + "..." if len(text) > 200 else text,
                fee=fee,
                registration_url=reg_url,
                city="北京",  # elvita 主要覆盖北京
                status=status,
                source="elvita_weis",
            )

            return event

        except Exception as e:
            logger.error(f"构建 Event 失败: {e}")
            return None

    def _extract_time(self, text: str) -> Optional[Dict]:
        """提取活动时间"""
        # 匹配常见时间格式
        patterns = [
            # 7月25日(周六)15:00-17:00
            r'(\d{1,2})月(\d{1,2})日[^\d]*(\d{1,2}):(\d{2})[^\d]*(\d{1,2}):(\d{2})',
            # 7月18日 14:00-16:00
            r'(\d{1,2})月(\d{1,2})日[^\d]*(\d{1,2}):(\d{2})\s*[-~至]\s*(\d{1,2}):(\d{2})',
            # 2026年7月25日
            r'(\d{4})年(\d{1,2})月(\d{1,2})日',
        ]

        year = datetime.now().year

        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                groups = match.groups()

                if len(groups) == 6:  # 完整时间
                    month, day, start_h, start_m, end_h, end_m = groups
                    start = f"{year}-{int(month):02d}-{int(day):02d}T{start_h}:{start_m}:00+08:00"
                    end = f"{year}-{int(month):02d}-{int(day):02d}T{end_h}:{end_m}:00+08:00"
                    return {'start': start, 'end': end}

                elif len(groups) == 3:  # 只有日期
                    y, month, day = groups
                    start = f"{y}-{int(month):02d}-{int(day):02d}T14:00:00+08:00"
                    return {'start': start}

        return None

    def _extract_location(self, text: str) -> Dict[str, str]:
        """提取活动地点"""
        # 常见地点关键词
        location_patterns = [
            r'(PAGEONE[^，。]+)',
            r'(方所[^，。]+)',
            r'(UCCA[^，。]*)',
            r'(SKP[^，。]*RENDEZ-VOUS[^，。]*)',
            r'(三联韬奋[^，。]*)',
            r'(建投书局[^，。]*)',
            r'(中信书店[^，。]*)',
            r'(首都图书馆[^，。]*)',
            r'(中华书局[^，。]*)',
            r'(中间美术馆[^，。]*)',
            r'(单向空间[^，。]*)',
            r'(naive理想国[^，。]*)',
            r'(Jetlag Books[^，。]*)',
            r'(模范书局[^，。]*)',
            r'地点[：:]\s*([^\n，。]+)',
            r'地址[：:]\s*([^\n，。]+)',
        ]

        for pattern in location_patterns:
            match = re.search(pattern, text)
            if match:
                name = match.group(1).strip()
                return {
                    'name': name,
                    'address': name,  # 通常文本中不包含详细地址
                }

        return {'name': '待定', 'address': ''}

    def _extract_hosts(self, title: str, text: str) -> List[str]:
        """提取嘉宾名单"""
        hosts = []

        # 从标题中提取（× 分隔）
        parts = re.split(r'[×|×|、]', title)
        for part in parts:
            part = part.strip()
            # 过滤掉明显的非人名部分
            if len(part) > 2 and len(part) < 20 and not any(kw in part for kw in ['分享会', '对谈', '讲座', '新书']):
                hosts.append(part)

        # 如果标题中没找到，尝试从正文中找
        if not hosts:
            host_patterns = [
                r'嘉宾[：:]\s*([^\n]+)',
                r'主讲人[：:]\s*([^\n]+)',
                r'主持人[：:]\s*([^\n]+)',
            ]
            for pattern in host_patterns:
                match = re.search(pattern, text)
                if match:
                    names = re.split(r'[，,、；;]', match.group(1))
                    hosts.extend([n.strip() for n in names if len(n.strip()) > 1])

        return hosts[:5]  # 最多返回5个嘉宾

    def _extract_organizer(self, text: str) -> str:
        """提取并标准化主办方"""
        for cn_name, standard_name in self.ORGANIZER_MAP.items():
            if cn_name in text:
                return standard_name

        return "其他文化机构"

    def _extract_fee(self, text: str) -> str:
        """提取活动费用"""
        if '免费' in text:
            if '需报名' in text or '预约' in text:
                return "免费（需报名）"
            return "免费"

        if '元' in text:
            match = re.search(r'(\d+)\s*元', text)
            if match:
                return f"{match.group(1)} 元"

        if '购票' in text or '门票' in text:
            return "需购票（详见官方渠道）"

        return "免费（需报名）"

    def _extract_registration_url(self, paragraphs: List[str]) -> str:
        """提取报名链接"""
        text = '\n'.join(paragraphs)

        # 查找 URL
        urls = re.findall(r'https?://[^\s<>\]\"\'\)}]+', text)

        # 过滤出可能是报名链接的 URL
        for url in urls:
            if any(domain in url for domain in [
                'huodongxing.com',  # 活动行
                'huodong.com',      # 活动行备用域名
                'ucca.org.cn',      # UCCA官网
                'clcn.net.cn',      # 首都图书馆
                'mp.weixin.qq.com', # 微信公众号文章
                'weixin.qq.com',    # 微信
            ]):
                return url

        # 如果没找到URL，返回空字符串
        return ""

    def _extract_category(self, text: str) -> List[str]:
        """提取活动分类"""
        categories = []

        category_keywords = {
            '对谈': '对谈',
            '讲座': '讲座',
            '分享会': '新书发布',
            '签售': '签售',
            '展览': '展览',
            '沙龙': '沙龙',
            '工作坊': '工作坊',
            '诗歌': '诗歌',
            '戏剧': '戏剧',
            '音乐': '音乐',
            '电影': '电影',
            '公益': '公益',
            '学术': '学术研讨',
        }

        for keyword, cat in category_keywords.items():
            if keyword in text:
                categories.append(cat)

        return list(set(categories))[:3] if categories else ['文化活动']

    def _extract_tags(self, title: str, text: str) -> List[str]:
        """提取标签"""
        tags = []

        # 从标题中提取书名（《》包裹的内容）
        book_titles = re.findall(r'《(.+?)》', title)
        tags.extend(book_titles)

        # 从文本中提取关键人物名（简单启发式）
        # 这里可以后续优化为 NER 命名实体识别

        return list(set(tags))[:5]

    def _clean_title(self, title: str) -> str:
        """清理标题文本"""
        # 移除多余空白
        title = re.sub(r'\s+', ' ', title).strip()
        # 移除首尾标点
        title = re.sub(r'^[【\[\(（]+|[】\]\)）]+$', '', title)

        return title


def scrape_elvita_weekly(output_file: str = "data/elvita_events.jsonl"):
    """
    主函数：执行完整的爬取流程

    Args:
        output_file: 输出文件路径
    """
    scraper = ElvitaWeisScraper()

    # Step 1: 搜索文章
    logger.info("=" * 60)
    logger.info("开始爬取 elvita威's 数据")
    logger.info("=" * 60)

    articles = scraper.search_articles()

    if not articles:
        logger.error("未找到任何文章，退出")
        return []

    # Step 2: 解析每篇文章
    all_events = []
    for i, article in enumerate(articles[:3]):  # 最多解析最近3篇
        logger.info(f"\n[{i+1}/{min(len(articles), 3)}] 正在解析: {article['title']}")

        events = scraper.parse_article(article['url'])
        all_events.extend(events)

    # Step 3: 去重
    seen_titles = set()
    unique_events = []
    for event in all_events:
        if event.title not in seen_titles:
            seen_titles.add(event.title)
            unique_events.append(event)

    logger.info(f"\n共获取 {len(unique_events)} 个唯一活动")

    # Step 4: 保存结果
    if unique_events:
        with open(output_file, 'w', encoding='utf-8') as f:
            for event in unique_events:
                f.write(json.dumps(asdict(event), ensure_ascii=False) + '\n')

        logger.info(f"✅ 数据已保存到: {output_file}")

        # 打印摘要
        print("\n" + "=" * 60)
        print("📊 爬取结果摘要")
        print("=" * 60)
        print(f"总活动数: {len(unique_events)}")

        organizers = {}
        for event in unique_events:
            org = event.organizer
            organizers[org] = organizers.get(org, 0) + 1

        print("\n按机构分布:")
        for org, count in sorted(organizers.items(), key=lambda x: -x[1]):
            print(f"  • {org}: {count} 场")

        print("\n近期活动:")
        for event in unique_events[:5]:
            print(f"  • [{event.time[:10]}] {event.title[:40]}...")
    else:
        logger.warning("⚠️ 未获取到任何活动数据")

    return unique_events


if __name__ == "__main__":
    import sys

    output = sys.argv[1] if len(sys.argv) > 1 else "data/elvita_events.jsonl"
    scrape_elvita_weekly(output)
