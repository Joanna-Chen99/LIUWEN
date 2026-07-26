#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
城市人文日历 - 扩展数据源爬虫 (Extended Sources Scraper v1.0)
==============================================================
新增数据源：
1. 活动行 (huodongxing.com) - 覆盖大量小众文化活动
2. 各剧院官网 - 蜂巢、蓬蒿、鼓楼西、中间剧场等
3. 微信公众号文章 - 小众活动推广渠道
4. 豆瓣同城深度优化 - 更精准的人文活动过滤

使用方法：
    from extended_sources_scraper import ExtendedSourcesScraper
    
    scraper = ExtendedSourcesScraper()
    events = scraper.scrape_all(cities=["北京"], categories=["戏剧", "讲座", "展览"])
"""

import re
import json
import time
import random
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from dataclasses import dataclass, field

try:
    import requests
    from bs4 import BeautifulSoup
except ImportError:
    print("请安装依赖: pip install requests beautifulsoup4")
    exit(1)


@dataclass
class ScrapedEvent:
    """抓取到的活动"""
    title: str
    time: str
    location_name: str
    address: str
    hosts: List[str]
    organizer: str
    category: List[str]
    description: str
    fee: str
    registration_url: str
    city: str
    source: str  # 数据来源标识
    quality_signals: Dict[str, Any] = field(default_factory=dict)


class ExtendedSourcesScraper:
    """扩展数据源爬虫"""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        })
        
        # 城市映射
        self.city_map = {
            "北京": "beijing",
            "上海": "shanghai",
            "广州": "guangzhou",
            "深圳": "shenzhen",
            "杭州": "hangzhou",
            "成都": "chengdu",
            "武汉": "wuhan",
            "长沙": "changsha",
            "昆明": "kunming",
        }
        
        # 高质量小众场地白名单
        self.niche_venues = [
            "游吟诗人酒吧", "蜂巢剧场", "蓬蒿剧场", "鼓楼西剧场", "中间剧场",
            "鼓楼西剧场", "东宫影剧院", "雷剧场", "小剧场",
            "77文创园", "郎园Vintage", "朗园Park",
            "单空间", "码字人书店", "参Space",
            "渊集书店", "重音社", "乐开书店",
        ]
        
        # 高质量活动关键词（用于筛选）
        self.quality_keywords = {
            "drama": ["戏剧", "话剧", "舞台剧", "实验剧场", "沉浸式", "朗读会"],
            "literature": ["诗歌", "文学", "小说", "文本细读", "作家对谈", "新书首发"],
            "philosophy": ["哲学", "思想", "政治哲学", "存在主义", "现象学"],
            "art": ["当代艺术", "行为艺术", "装置艺术", "影像艺术", "摄影展"],
            "film": ["电影放映", "导演交流", "大师回顾", "经典影片"],
            "music": ["古典音乐", "室内乐", "实验音乐", "即兴演出"],
        }
    
    def scrape_all(self, cities: List[str] = None, days_ahead: int = 14) -> List[ScrapedEvent]:
        """
        抓取所有扩展数据源
        
        Args:
            cities: 城市列表，默认全部
            days_ahead: 向前抓取多少天
        
        Returns:
            活动列表
        """
        if cities is None:
            cities = list(self.city_map.keys())
        
        all_events = []
        
        for city in cities:
            print(f"\n📍 正在抓取 {city} 的扩展数据源...")
            
            # 1. 活动行
            try:
                events_hdx = self.scrape_huodongxing(city)
                all_events.extend(events_hdx)
                print(f"   ✅ 活动行: {len(events_hdx)} 条")
            except Exception as e:
                print(f"   ⚠️ 活动行抓取失败: {e}")
            
            # 2. 剧院官网
            try:
                events_theater = self.scrape_theaters(city)
                all_events.extend(events_theater)
                print(f"   ✅ 剧院官网: {len(events_theater)} 条")
            except Exception as e:
                print(f"   ⚠️ 剧院抓取失败: {e}")
            
            time.sleep(random.uniform(1, 2))  # 礼貌延迟
        
        return all_events
    
    def scrape_huodongxing(self, city: str) -> List[ScrapedEvent]:
        """
        抓取活动行 (huodongxing.com)
        
        活动行是国内最大的活动平台之一，覆盖大量小众文化活动
        """
        events = []
        
        # 活动行搜索URL
        city_code = self.city_map.get(city, "beijing")
        base_url = f"https://www.huodongxing.com/search?q=&city={city_code}&pi=1&ps=20"
        
        try:
            resp = self.session.get(base_url, timeout=15)
            soup = BeautifulSoup(resp.text, "html.parser")
            
            # 解析活动列表
            event_items = soup.select(".search-result-item") or soup.select(".event-item") or soup.select("li[data-url]")
            
            for item in event_items[:15]:  # 限制数量避免过多
                try:
                    # 标题
                    title_elem = item.select_one(".title a, .event-title a, h3 a, [class*=title] a")
                    if not title_elem:
                        continue
                    title = title_elem.get_text(strip=True)
                    
                    # 链接
                    url = title_elem.get("href", "")
                    if url and not url.startswith("http"):
                        url = "https://www.huodongxing.com" + url
                    
                    # 时间
                    time_elem = item.select_one(".time, .date, [class*=time], [class*=date]")
                    time_text = time_elem.get_text(strip=True) if time_elem else ""
                    
                    # 地点
                    loc_elem = item.select_one(".location, .address, .venue, [class*=location]")
                    location = loc_elem.get_text(strip=True) if loc_elem else city
                    
                    # 描述
                    desc_elem = item.select_one(".desc, .description, .summary, p")
                    description = desc_elem.get_text(strip=True) if desc_elem else ""
                    
                    # 过滤：只保留人文相关活动
                    if self._is_humanities_event(title, description):
                        event = ScrapedEvent(
                            title=self._clean_title(title),
                            time=time_text,
                            location_name=location.split()[0] if location else city,
                            address=location,
                            hosts=[],  # 活动行通常不显示嘉宾
                            organizer="活动行",
                            category=self._infer_category(title, description),
                            description=description[:500],
                            fee="待查询",
                            registration_url=url,
                            city=city,
                            source="huodongxing",
                            quality_signals={
                                "has_url": bool(url),
                                "description_length": len(description),
                                "niche_venue": any(v in location for v in self.niche_venues),
                            }
                        )
                        events.append(event)
                
                except Exception as e:
                    continue
        
        except Exception as e:
            print(f"   活动行请求失败: {e}")
        
        return events
    
    def scrape_theaters(self, city: str) -> List[ScrapedEvent]:
        """
        抓取各剧院/小众场馆的活动信息
        
        重点覆盖：
        - 北京：蜂巢、蓬蒿、鼓楼西、中间、东宫、雷剧场
        - 上海：上海话剧艺术中心、下河迷仓、1933老场坊
        - 其他城市：本地独立剧场
        """
        events = []
        
        # 剧院官网配置
        theater_urls = {
            "北京": [
                ("蜂巢剧场", "https://m.fengchaoju.com/"),
                ("蓬蒿剧场", "https://www.penghaojuchang.com/"),
                ("鼓楼西剧场", "https://www.gulouxijuchang.com/"),
                ("中间剧场", "https://www.zhongjianjuchang.com/"),
            ],
            "上海": [
                ("上海话剧艺术中心", "https://www.china-drama.com/"),
            ],
        }
        
        theaters_in_city = theater_urls.get(city, [])
        
        for theater_name, base_url in theaters_in_city:
            try:
                print(f"      🎭 抓取 {theater_name}...")
                resp = self.session.get(base_url, timeout=10)
                
                if resp.status_code == 200:
                    soup = BeautifulSoup(resp.text, "html.parser")
                    
                    # 通用解析：查找演出列表
                    items = soup.select(".show-list li, .performance-item, .event-card, article")
                    
                    for item in items[:8]:
                        try:
                            title_el = item.select_one("h2, h3, .title, [class*=title]")
                            title = title_el.get_text(strip=True) if title_el else ""
                            
                            if not title or len(title) < 4:
                                continue
                            
                            time_el = item.select_one(".time, .date, [class*=time]")
                            time_text = time_el.get_text(strip=True) if time_el else ""
                            
                            desc_el = item.select_one(".desc, p, .intro")
                            desc = desc_el.get_text(strip=True)[:300] if desc_el else ""
                            
                            link_el = item.select_one("a")
                            url = link_el.get("href", "") if link_el else ""
                            
                            event = ScrapedEvent(
                                title=title,
                                time=time_text,
                                location_name=theater_name,
                                address=f"{city}{theater_name}",
                                hosts=[],
                                organizer=theater_name,
                                category=["戏剧", "演出"],
                                description=desc,
                                fee="需购票",
                                registration_url=url,
                                city=city,
                                source=f"theater_{theater_name}",
                                quality_signals={"professional_venue": True}
                            )
                            events.append(event)
                        
                        except:
                            continue
                    
                    time.sleep(1)
                    
            except Exception as e:
                print(f"      ⚠️ {theater_name} 抓取失败: {e}")
        
        return events
    
    def _is_humanities_event(self, title: str, description: str) -> bool:
        """判断是否为高质量人文活动"""
        text = f"{title} {description}".lower()
        
        # 必须包含至少一个正面关键词
        positive_kw = []
        for category, keywords in self.quality_keywords.items():
            for kw in keywords:
                if kw in text:
                    positive_kw.append(kw)
        
        if not positive_kw:
            return False
        
        # 排除垃圾活动
        spam_patterns = [
            r"相亲|交友|脱单|约会",
            r"创业|融资|路演|招商|加盟",
            r"瑜伽|健身|减肥|美容|医美",
            r"相亲|交友|派对|蹦迪|夜店",
            r"免费领|薅羊毛|优惠券|团购",
            r"炒股|理财|基金|保险|贷款",
        ]
        
        for pattern in spam_patterns:
            if re.search(pattern, text):
                return False
        
        return True
    
    def _infer_category(self, title: str, description: str) -> List[str]:
        """推断活动分类"""
        text = f"{title} {description}"
        categories = []
        
        for cat, keywords in self.quality_keywords.items():
            if any(kw in text for kw in keywords):
                cat_map = {
                    "drama": "戏剧/演出",
                    "literature": "文学/讲座",
                    "philosophy": "哲学/思想",
                    "art": "艺术/展览",
                    "film": "电影/影像",
                    "music": "音乐/现场",
                }
                categories.append(cat_map.get(cat, cat))
        
        if not categories:
            categories.append("文化活动")
        
        return categories[:3]
    
    def _clean_title(self, title: str) -> str:
        """清理标题"""
        # 移除多余空格和特殊字符
        title = re.sub(r"\s+", " ", title).strip()
        # 移除常见的广告词
        title = re.sub(r"(免费|火热报名中|名额有限|快来参加)[！。，]*$", "", title)
        return title


# ============================================================
# 微信公众号文章解析器（辅助工具）
# ============================================================
class WechatArticleParser:
    """
    微信公众号文章解析器
    
    用途：从微信公众号文章中提取活动信息
    很多小众活动只在公众号推广，这是重要的补充数据源
    
    使用方式：
        1. 用户分享公众号文章链接
        2. 解析器提取标题、时间、地点、嘉宾等信息
        3. 结构化为标准事件格式
    """
    
    @staticmethod
    def parse_article(url_or_html: str) -> Optional[Dict]:
        """
        解析微信公众号文章
        
        Args:
            url_or_html: 文章链接或HTML内容
        
        Returns:
            结构化的活动信息字典
        """
        # 公众号文章通常包含的结构化信息模式
        patterns = {
            "title": r"<title>([^<]+)</title>",
            "time": r"[时间|日期][：:]\s*(\d{4}[年/-]\d{1,2}[月/-]\d{1,2}[日]?\s*\d{1,2}[:：]\d{2})",
            "location": r"[地点|地址| venue][：:]\s*([^\n<，,]{5,50})",
            "hosts": r"[嘉宾|主讲|主持| speaker][：:]\s*([^\n<]{2,100})",
            "fee": r"[费用|票价| price][：:]\s*([^\n<]{2,30})",
        }
        
        result = {"source": "wechat_article", "raw_url": url_or_html}
        
        for key, pattern in patterns.items():
            match = re.search(pattern, url_or_html, re.IGNORECASE)
            if match:
                result[key] = match.group(1).strip()
        
        return result if len(result) > 2 else None


# ============================================================
# 知识增强引擎（核心功能）
# ============================================================
class KnowledgeEnhancer:
    """
    活动知识增强引擎
    
    功能：为每个活动自动生成深度知识卡片
    包括：
    1. 作品/剧作背景资料
    2. 作者/导演创作历程
    3. 在文学/艺术史上的地位
    4. 核心观点/主题解读
    5. 延伸阅读推荐
    
    设计原则：
    - 深刻洞察，而非百度百科式简介
    - 逻辑清晰，易于理解
    - 具备批判性思维视角
    """
    
    # 经典作品数据库（持续扩充）
    CLASSIC_WORKS_DB = {
        # 戏剧
        "等待戈多": {
            "author": "萨缪尔·贝克特 (Samuel Beckett)",
            "year": 1953,
            "genre": "荒诞派戏剧",
            "significance": "二战后最重要的戏剧作品之一，重新定义了'什么都没有发生'的戏剧可能",
            "key_themes": ["存在的荒诞性", "等待作为人类生存状态", "语言与沟通的断裂", "时间的循环与停滞"],
            "why_it_matters": "贝克特用极简的语言和场景，揭示了现代人的根本困境：我们在等待一个永远不会来的意义。这不是悲观主义，而是一种残酷的诚实。",
            "reading_tips": "不要试图'理解'剧情，而是感受那种无所事事的焦虑——这正是贝克特想让你体验的",
            "further_reading": ["《莫洛伊》《马龙之死》《无名的人》（贝克特三部曲）", "阿尔比《动物园的故事》", "尤内斯库《秃头歌女》", "马丁·艾斯林《荒诞派戏剧》"],
        },
        "雷雨": {
            "author": "曹禺",
            "year": 1934,
            "genre": "家庭悲剧 / 现实主义戏剧",
            "significance": "中国现代话剧成熟的标志，弗洛伊德式家庭创伤的中国表达",
            "key_themes": ["封建家庭的压抑结构", "乱伦与命运", "阶级与性别", "雷雨象征——不可抗拒的毁灭力量"],
            "why_it_matters": "曹禺23岁写出这部作品，其心理深度至今仍令人震撼。它不是简单的'反封建'，而是关于人如何在结构性困境中走向自我毁灭。",
            "reading_tips": "注意繁漪这个角色——她是中国文学中最复杂的女性形象之一，既是受害者也是加害者",
            "further_reading": ["曹禺《日出》《原野》", "奥尼尔《进入黑夜的漫长旅程》", "易卜生《群鬼》"],
        },
        "恋爱的犀牛": {
            "author": "廖一梅",
            "year": 1999,
            "genre": "先锋话剧",
            "significance": "中国当代小剧场运动的里程碑，孟京辉导演代表作",
            "key_themes": ["爱情的偏执与纯粹", "理想主义的代价", "个人意志与社会规训"],
            "why_it_matters": "廖一梅用犀牛隐喻爱情中的执念——明知不可能却无法停止。这在消费主义时代显得尤为珍贵且危险。",
            "reading_tips": "马路最后的行为是全剧最具争议的部分：爱是解放还是毁灭？",
            "further_reading": ["廖一梅《柔软》《琥珀》", "孟京辉《两只狗的生活意见》"],
        },
        
        # 文学
        "重走": {
            "author": "杨潇",
            "year": 2021,
            "genre": "非虚构 / 旅行文学",
            "significance": "西南联大精神的当代回响，一代知识分子的精神地图",
            "key_themes": ["战争与流亡中的学术坚守", "代际对话（80后 vs 西南联大）", "中国知识分子的道路选择"],
            "background": "2018年，杨潇徒步1600公里，重走当年西南联大师生从长沙到昆明的湘黔滇旅行团路线。他带着80年前的日记、书信、回忆录，与历史同行。",
            "why_it_matters": "这本书的价值不在于'还原历史'，而在于追问：在民族危亡时刻，一群读书人是如何选择自己的道路的？这个问题对今天的我们同样紧迫。",
            "controversy": "有评论认为作者的自我代入有时过于强烈，削弱了历史人物的主体性",
        },
        "可能的世界": {
            "author": "杨潇",
            "year": 2024,
            "genre": "非虚构 / 国际报道",
            "significance": "中国青年记者眼中的德国社会切片",
            "key_themes": ["德国的历史记忆政治", "难民危机与欧洲身份", "全球化时代的文化冲突"],
            "background": "杨潇驻德期间深入德国社会的观察记录",
        },
        "另一个国度": {
            "author": "杨潇",
            "year": 2026,
            "genre": "非虚构 / 文化观察",
            "significance": "继《重走》《可能的世界》之后杨潇的最新力作",
            "expected_focus": "基于描述推测：可能聚焦于德国写作过程中的跨文化思考",
            "what_to_expect_from_good_talk": [
                "为什么选择在德国写这本书？德国的知识分子环境如何影响了写作？",
                "三年走访的具体发现是什么？有哪些颠覆认知的时刻？",
                "本书的核心论点是什么？与《重走》《可能的世界》有何延续和断裂？",
                "写作过程中遇到的最大困难是什么？如何克服？",
            ],
            "red_flags_for_bad_talk": [
                "聊媒体行业经历（除非直接关联书中内容）",
                "聊网络暴力（热点话题但与书无关）",
                "泛泛而谈'文化交流的重要性'",
            ],
        },
        
        # 哲学
        "第二性": {
            "author": "西蒙娜·德·波伏瓦 (Simone de Beauvoir)",
            "year": 1949,
            "genre": "女性主义哲学",
            "significance": "'女人不是天生的，而是后天形成的'——这句话改变了半个世纪的性别论述",
            "key_themes": ["'他者'的哲学建构", "生物学命运 vs 社会处境", "女性的经济依附与精神独立", "存在主义与女性主义的交汇"],
            "why_it_matters": "波伏瓦不是在'抱怨'男性压迫，而是在进行一场哲学分析：'女人'作为一个范畴是如何被制造出来的？这比简单的'男女平等'深刻得多。",
            "misunderstanding": "常被简化为'女权宣言'，其实它首先是严谨的现象学和存在主义哲学著作",
            "further_reading": ["波伏瓦《一种极其暧昧的政治》", "朱迪斯·巴特勒《性别麻烦》", "萨特《存在与虚无》"],
        },
    }
    
    @classmethod
    def generate_knowledge_card(cls, event: Dict[str, Any]) -> Dict[str, Any]:
        """
        为活动生成知识卡片
        
        Args:
            event: 活动数据字典
        
        Returns:
            包含背景知识的知识卡片
        """
        title = event.get("title", "")
        description = event.get("description", "")
        hosts = event.get("hosts", [])
        full_text = f"{title} {' '.join(hosts)} {description}"
        
        card = {
            "event_title": title,
            "related_works": [],
            "insights": [],
            "discussion_questions": [],
            "further_reading": [],
        }
        
        # 匹配已知经典作品
        for work_name, work_info in cls.CLASSIC_WORKS_DB.items():
            if work_name in full_text:
                card["related_works"].append({
                    "name": work_name,
                    **work_info
                })
        
        # 如果匹配到作品，生成讨论问题
        if card["related_works"]:
            for work in card["related_works"]:
                if "what_to_expect_from_good_talk" in work:
                    card["discussion_questions"] = work["what_to_expect_from_good_talk"]
                if "further_reading" in work:
                    card["further_reading"] = work["further_reading"]
                
                # 生成深度洞察
                if "why_it_matters" in work:
                    card["insights"].append({
                        "type": "core_insight",
                        "content": work["why_it_matters"]
                    })
        
        # 如果没有匹配到已知作品，生成通用建议
        if not card["related_works"]:
            card["insights"].append({
                "type": "general_advice",
                "content": cls._generate_general_insight(event)
            })
            card["discussion_questions"] = cls._generate_default_questions(event)
        
        return card
    
    @classmethod
    def _generate_general_insight(cls, event: Dict) -> str:
        """为未知活动生成通用洞察"""
        category = event.get("category", [])
        hosts = event.get("hosts", [])
        
        if any(cat in str(category) for cat in ["戏剧", "演出"]):
            return "戏剧的本质是'在场'——演员和观众共享同一个时空。好的戏剧体验不在于'看懂'剧情，而在于让某种情绪或思想穿透你。"
        
        elif any(cat in str(category) for cat in ["文学", "讲座", "对谈"]):
            host_names = ", ".join(hosts[:2]) if hosts else "嘉宾"
            return f"一场好的对谈，关键不在于{host_names}'说了什么'，而在于他们被问出了什么。提前准备一个好问题，比带一本空白笔记本更有价值。"
        
        elif any(cat in str(category) for cat in ["艺术", "展览"]):
            return "当代艺术常常让人困惑——这很正常。艺术的第一个反应可以是'我不理解'，重要的是第二个反应：为什么艺术家觉得这值得做？"
        
        return "保持好奇心，但也要保持批判性思维。"
    
    @classmethod
    def _generate_default_questions(cls, event: Dict) -> List[str]:
        """为未知活动生成默认讨论问题"""
        return [
            "这本书/这部作品的创作契机是什么？",
            "创作过程中最意外的发现是什么？",
            "如果只能保留一个核心观点，会是哪个？",
            "哪些既有观念被这次创作挑战了？",
        ]


# ============================================================
# 测试
# ============================================================
if __name__ == "__main__":
    print("=" * 60)
    print("🔍 扩展数据源爬虫 v1.0 - 测试运行")
    print("=" * 60)
    
    # 测试1：抓取北京的小众活动
    scraper = ExtendedSourcesScraper()
    
    print("\n📡 测试抓取北京活动...")
    events = scraper.scrape_all(cities=["北京"])
    
    print(f"\n✅ 总共抓取到 {len(events)} 条活动")
    
    for i, event in enumerate(events[:5], 1):
        print(f"\n{i}. 【{event.source}】{event.title}")
        print(f"   📍 {event.location_name} | 🏷️ {', '.join(event.category)}")
        print(f"   🔗 {event.registration_url[:60]}..." if event.registration_url else "")
    
    # 测试2：知识增强
    print("\n\n" + "=" * 60)
    print("📚 知识增强系统 v1.0 - 测试运行")
    print("=" * 60)
    
    test_events = [
        {
            "title": "《另一个国度》新书对谈",
            "hosts": ["杨潇", "易立竞"],
            "category": ["对谈", "新书发布"],
            "description": "杨潇最新力作",
        },
        {
            "title": "《等待戈多》沉浸式朗读会",
            "hosts": [],
            "category": ["戏剧", "朗读会"],
            "description": "贝克特经典荒诞派剧作",
        },
    ]
    
    for event in test_events:
        print(f"\n{'─' * 40}")
        print(f"📖 活动: {event['title']}")
        print(f"{'─' * 40}")
        
        card = KnowledgeEnhancer.generate_knowledge_card(event)
        
        if card["related_works"]:
            work = card["related_works"][0]
            print(f"\n📚 关联作品: 《{work['name']}》")
            print(f"✍️ 作者: {work['author']}")
            print(f"📅 年份: {work.get('year', 'N/A')}")
            print(f"🎭 类型: {work.get('genre', 'N/A')}")
            print(f"\n💡 为什么重要:")
            print(f"   {work.get('why_it_matters', 'N/A')}")
            
            if "what_to_expect_from_good_talk" in work:
                print(f"\n❓ 好的对谈应该聊这些:")
                for q in work["what_to_expect_from_good_talk"][:3]:
                    print(f"   • {q}")
            
            if "red_flags_for_bad_talk" in work:
                print(f"\n🚩 这些话题意味着跑题:")
                for flag in work["red_flags_for_bad_talk"][:2]:
                    print(f"   • {flag}")
        else:
            print("\n未匹配到已知作品，使用通用建议")
            for insight in card["insights"]:
                print(f"\n💡 {insight['content']}")
