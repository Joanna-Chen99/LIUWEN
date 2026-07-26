#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
城市人文日历 - 活动质量评分系统 (Quality Scorer v2.0)
=====================================================
基于多维度分析，为文化活动打分（0-10分），帮助用户筛选高质量活动

🆕 v2.0 核心改进：
- 角色区分：主讲人/主持人/对谈嘉宾分别评分，不再简单平均
- 互动质量模型：主持人质量决定对话方向，但不拉低主讲人个人得分
- 嘉宾保护机制：作者/艺术家的个人贡献独立评估

评分维度：
1. 主持人水平 (权重 25%) - 提问能力、专业背景、准备程度
2. 嘉宾质量 (权重 30%) - 分层评估：主讲人(60%) + 对谈嘉宾(40%)
3. 内容深度 (权重 25%) - 聚焦度、信息密度、预期价值
4. 机构口碑 (权重 20%) - 场馆历史质量、内容定位

使用方法：
    from quality_scorer import QualityScorer
    
    scorer = QualityScorer()
    score_report = scorer.score_event(event_data)
    print(score_report['total_score'])  # 0-10分
    print(score_report['analysis'])     # 详细分析
"""

import re
import json
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field
from enum import Enum


class ScoreLevel(Enum):
    """评分等级"""
    EXCELLENT = "强烈推荐"      # 8.5-10
    GOOD = "值得参加"           # 7.0-8.4
    AVERAGE = "一般般"          # 5.5-6.9
    BELOW_AVERAGE = "可能踩雷"   # 4.0-5.4
    POOR = "不建议参加"         # 0-3.9


# ============================================================
# 主持人数据库 - 核心资产
# ============================================================
HOST_DATABASE = {
    # ⭐ 高质量主持人 (8-10分)
    "high_quality": [
        {
            "name": "理想国策展人",
            "aliases": ["理想国", "刘瑜", "梁文道", "许知远", "熊培云"],
            "score": 9.5,
            "reason": " consistently high-quality curation, deep preparation, intellectual rigor",
            "specialties": ["哲学", "政治学", "文学", "社会学"],
        },
        {
            "name": "三联主编/资深编辑",
            "aliases": ["三联", "生活·读书·新知", "李鸿谷", "舒炜"],
            "score": 9.0,
            "reason": "academic background, rigorous editorial standards",
            "specialties": ["历史", "文化研究", "思想史"],
        },
        {
            "name": "学术主持人（教授/学者）",
            "aliases": ["教授", "博士", "研究员", "学者"],
            "score": 8.5,
            "reason": "domain expertise ensures relevant questions",
            "specialties": [],  # 根据具体领域动态匹配
        },
        {
            "name": "作家/诗人互相对谈",
            "aliases": [],
            "score": 8.5,
            "reason": "peer-to-peer dialogue often yields authentic insights",
            "specialties": ["文学", "诗歌", "创作"],
        },
        {
            "name": "策展人/艺术总监",
            "aliases": ["策展人", "艺术总监", " curator"],
            "score": 8.0,
            "reason": "curatorial perspective adds depth to art discussions",
            "specialties": ["艺术", "展览", "当代艺术"],
        },
    ],
    
    # ⚠️ 需警惕的主持人 (5-7分)
    "caution": [
        {
            "name": "媒体主持人（非专业领域）",
            "aliases": ["主持人", "媒体人", "记者", "主播", "肖瑶", "易立竞", "董卿", "何炅", "汪涵"],
            "score": 5.5,
            "reason": "tendency to steer conversation toward media industry topics or personal anecdotes; may lack domain-specific knowledge",
            "warning": "容易跑题到媒体行业经历、泛泛而谈社会热点",
            "examples": "方所杨潇×易立竞对谈：聊了南方都市工作回顾、网络暴力，而非德国写作心路历程",
        },
        {
            "name": "出版方营销人员",
            "aliases": ["编辑", "出版人", "策划"],
            "score": 6.0,
            "reason": "may focus on book promotion rather than content depth",
            "warning": "可能偏向图书营销话术",
        },
        {
            "name": "网红/KOL主持人",
            "aliases": ["博主", "UP主", "网红", "KOL"],
            "score": 4.5,
            "reason": "prioritizes entertainment over substance",
            "warning": "流量导向，内容浅薄",
        },
    ],
    
    # ❌ 低质量主持人 (0-4分)
    "avoid": [
        {
            "name": "纯商业推广主持人",
            "aliases": ["品牌方", "市场部", "公关"],
            "score": 3.0,
            "reason": "purely promotional, no intellectual value",
        },
        {
            "name": "无明确主持人（自助式）",
            "aliases": [],
            "score": 5.0,
            "reason": "unstructured discussion may lack direction",
        },
    ],
}


# ============================================================
# 嘉宾评估规则
# ============================================================
GUEST_RULES = {
    # ⭐ 高质量嘉宾信号
    "positive_signals": [
        {"pattern": r"作家|作者|诗人|小说家|剧作家|剧作", "weight": +2.0, "reason": "有实质性创作作品"},
        {"pattern": r"教授|学者|研究员|博士", "weight": +1.5, "reason": "学术背景"},
        {"pattern": r"导演|编剧|艺术家|画家|摄影师", "weight": +1.5, "reason": "创作者身份"},
        {"pattern": r"译者|翻译家", "weight": +1.2, "reason": "跨文化视角"},
        {"pattern": r"诺贝尔|普利策|布克|龚古尔|茅盾|鲁迅", "weight": +3.0, "reason": "国际/国内重要奖项"},
        {"pattern": r"柏林|戛纳|威尼斯|奥斯卡|金狮|金棕榈", "weight": +2.5, "reason": "国际电影节奖项"},
        {"pattern": r"理想国|单向空间|三联|牛津|哈佛|北大|复旦", "weight": +1.0, "reason": "优质机构关联"},
    ],
    
    # ⚠️ 需警惕的嘉宾信号
    "caution_signals": [
        {"pattern": r"媒体人|记者|主播|主持人|电视", "weight": -1.5, "reason": "媒体背景可能导致话题偏移"},
        {"pattern": r"创业|CEO|创始人|投资人", "weight": -2.0, "reason": "商业背景与文艺活动主题不匹配"},
        {"pattern": r"网红|博主|UP主|达人", "weight": -2.5, "reason": "流量导向，非深度内容"},
        {"pattern": r"南方都市|新京报|澎湃|财新", "weight": -1.0, "reason": "可能过度讨论媒体行业话题"},
    ],
}


# ============================================================
# 机构口碑数据库
# ============================================================
VENUE_REPUTATION = {
    # ⭐ 优质机构 (8-10分)
    "ideal_venues": {
        "理想国": {"score": 9.5, "reason": " consistently excellent curation, deep intellectual content"},
        "单向空间": {"score": 8.5, "reason": "good literary programming, occasional variability"},
        "三联韬奋书店": {"score": 9.0, "reason": "academic rigor, serious cultural discourse"},
        "UCCA尤伦斯": {"score": 8.5, "reason": "professional art institution, high-quality talks"},
        "中间剧场": {"score": 8.0, "reason": "experimental theater, thought-provoking"},
        "蜂巢剧场": {"score": 8.0, "reason": "孟京辉团队, consistent artistic quality"},
        "蓬蒿剧场": {"score": 7.5, "reason": "fringe theater, avant-garde, hit-or-miss"},
        "鼓楼西剧场": {"score": 8.0, "reason": "literary theater, good curation"},
        "游吟诗人酒吧": {"score": 7.5, "reason": "niche venue, intimate setting, community-driven"},
        "PAGEONE": {"score": 7.5, "reason": "good space, variable programming quality"},
        "建投书局": {"score": 8.0, "reason": "serious book-talks, academic tone"},
        "SKP RDV": {"score": 7.5, "reason": "fashionable, sometimes style-over-substance"},
    },
    
    # ⚠️ 质量不稳定 (5-7分)
    "variable_venues": {
        "方所": {"score": 6.5, "reason": "popular but inconsistent quality; some events are excellent, others disappointing (e.g., 杨潇×易立竞)"},
        "1200bookshop": {"score": 6.0, "reason": "community-oriented, casual, variable depth"},
        "西西弗书店": {"score": 5.5, "reason": "commercial bookstore chain, often promotional"},
        "言几又": {"score": 5.5, "reason": "lifestyle brand, style-focused"},
        "钟书阁": {"score": 6.0, "reason": "beautiful space, content varies"},
    },
    
    # ❌ 低质量或商业化 (0-5分)
    "commercial_venues": {
        "猫眼": {"score": 2.0, "reason": "ticketing platform, not content curator"},
        "大麦": {"score": 3.0, "reason": "commercial ticketing, no quality filter"},
        "互动吧": {"score": 2.5, "reason": "social networking events, low bar"},
    },
}


@dataclass
class ScoreReport:
    """评分报告"""
    total_score: float
    level: ScoreLevel
    host_score: float
    guest_score: float
    content_score: float
    venue_score: float
    analysis: Dict[str, str]
    recommendations: List[str]
    red_flags: List[str]


class QualityScorer:
    """活动质量评分器"""
    
    def __init__(self):
        self.host_db = HOST_DATABASE
        self.guest_rules = GUEST_RULES
        self.venue_db = VENUE_REPUTATION
    
    def score_event(self, event: Dict[str, Any]) -> ScoreReport:
        """
        对单个活动进行完整评分
        
        Args:
            event: 活动数据字典，需包含:
                - title: 活动标题
                - hosts: 嘉宾列表
                - organizer: 机构名称
                - description: 活动简介
                - category: 分类标签
        
        Returns:
            ScoreReport: 完整评分报告
        """
        title = event.get("title", "")
        hosts = event.get("hosts", [])
        organizer = event.get("organizer", "")
        description = event.get("description", "")
        category = event.get("category", [])
        
        # 四个维度分别评分
        host_score, host_analysis = self._score_host(hosts, title, description)
        guest_score, guest_analysis = self._score_guests(hosts, category)
        content_score, content_analysis = self._score_content(title, description, category)
        venue_score, venue_analysis = self._score_venue(organizer)
        
        # 加权总分
        total_score = (
            host_score * 0.25 +
            guest_score * 0.30 +
            content_score * 0.25 +
            venue_score * 0.20
        )
        
        # 确定等级
        level = self._get_level(total_score)
        
        # 生成建议和警告
        recommendations = self._generate_recommendations(
            host_score, guest_score, content_score, venue_score, hosts, organizer
        )
        red_flags = self._detect_red_flags(hosts, description, organizer)
        
        return ScoreReport(
            total_score=round(total_score, 1),
            level=level,
            host_score=round(host_score, 1),
            guest_score=round(guest_score, 1),
            content_score=round(content_score, 1),
            venue_score=round(venue_score, 1),
            analysis={
                "host": host_analysis,
                "guest": guest_analysis,
                "content": content_analysis,
                "venue": venue_analysis,
            },
            recommendations=recommendations,
            red_flags=red_flags,
        )
    
    def _score_host(self, hosts: List[str], title: str, description: str) -> tuple:
        """评分：主持人水平"""
        base_score = 6.0  # 默认中等
        analysis_parts = []
        
        if not hosts:
            return 5.0, "未明确主持人信息，可能是自助式讨论"
        
        # 尝试识别主持人（通常在hosts列表最后一个，或标注为"主持人"）
        host_name = None
        for h in hosts:
            if "主持" in h or "host" in h.lower():
                host_name = h
                break
        
        # 如果没明确标注，检查描述中是否有主持人信息
        if not host_name and description:
            match = re.search(r"主持人[：:]\s*([^\n，,。]+)", description)
            if match:
                host_name = match.group(1).strip()
        
        if not host_name:
            # 无法确定主持人，基于嘉宾组合推断
            if len(hosts) >= 2:
                base_score = 6.5
                analysis_parts.append(f"多位嘉宾对谈({', '.join(hosts[:2])}...)，可能有互动")
            else:
                base_score = 5.5
                analysis_parts.append("单人分享，缺乏对话张力")
            return base_score, "；".join(analysis_parts) if analysis_parts else "主持人信息不明"
        
        # 在主持人数据库中查找
        for category, host_list in self.host_db.items():
            for host_info in host_list:
                if host_name == host_info["name"] or any(alias in host_name for alias in host_info.get("aliases", [])):
                    score = host_info["score"]
                    
                    if category == "high_quality":
                        analysis_parts.append(f"✅ {host_name}: {host_info.get('reason', '高质量主持人')}")
                        # 专业领域匹配加分
                        specialties = host_info.get("specialties", [])
                        if any(spec in title or spec in ",".join(category) for spec in specialties):
                            score += 0.5
                            analysis_parts.append(f"📌 主持人专业领域与活动主题匹配")
                    
                    elif category == "caution":
                        analysis_parts.append(f"⚠️ {host_name}: {host_info.get('warning', '需警惕')}")
                        if "example" in host_info:
                            analysis_parts.append(f"💡 类似案例: {host_info['examples']}")
                    
                    elif category == "avoid":
                        analysis_parts.append(f"❌ {host_name}: {host_info.get('reason', '低质量')}")
                    
                    return min(10, max(0, score)), "；".join(analysis_parts)
        
        # 未在数据库中找到，基于头衔推断
        if any(keyword in host_name for keyword in ["教授", "博士", "学者", "研究员"]):
            return 8.0, f"✅ {host_name}: 学术背景主持人，预期提问有深度"
        elif any(keyword in host_name for keyword in ["作家", "诗人", "作者"]):
            return 8.0, f"✅ {host_name}: 创作者身份，可能有真知灼见"
        elif any(keyword in host_name for keyword in ["媒体", "记者", "主持", "主播"]):
            return 5.5, f"⚠️ {host_name}: 媒体背景主持人，可能跑题到行业话题"
        else:
            return 6.5, f"❓ {host_name}: 未知主持人，质量不确定"
    
    def _score_guests(self, hosts: List[str], category: List[str], title: str = "") -> tuple:
        """
        🆕 v2.0 嘉宾质量评分 - 角色区分版
        
        核心改进：
        1. 自动识别角色：主讲人（作者/导演）vs 主持人 vs 对谈嘉宾
        2. 分层评分：主讲人(60%权重) + 对谈嘉宾(40%权重)
        3. 嘉宾保护：主讲人个人得分不被其他人拉低
        4. 互动惩罚：主持人差 → 对谈嘉宾整体打折
        
        Returns:
            (加权得分, 详细分析文本)
        """
        if not hosts:
            return 5.0, "无嘉宾信息"
        
        # ============================================================
        # 第一步：角色识别
        # ============================================================
        main_speaker = None      # 主讲人（作者/导演/艺术家）
        host_person = None       # 主持人
        dialogue_guests = []     # 对谈嘉宾
        
        for h in hosts:
            name = h.strip()
            
            # 明确标注为主持人
            if "主持" in name or name in ["肖瑶", "董卿", "何炅", "汪涵", "谢楠"]:
                host_person = name
            
            # 识别主讲人（基于作品线索或常见模式）
            elif self._is_main_speaker(name, title):
                main_speaker = name
            
            # 其余归为对谈嘉宾
            else:
                dialogue_guests.append(name)
        
        # 如果没找到明确的主讲人，尝试从标题推断
        if not main_speaker and len(hosts) >= 1:
            # 通常标题中出现的名字是主讲人
            for h in hosts:
                if h in title or (title and any(part in title.split()[0] if title.split() else "" for part in h.split("·"))):
                    main_speaker = h
                    if h in dialogue_guests:
                        dialogue_guests.remove(h)
                    break
            
            # 还是找不到，取第一个作为主讲人
            if not main_speaker:
                main_speaker = hosts[0]
                if main_speaker in dialogue_guests:
                    dialogue_guests.remove(main_speaker)
        
        # 如果只剩一个且没主持人，可能就是单人分享
        if not host_person and len(hosts) == 1:
            main_speaker = hosts[0]
            dialogue_guests = []
        
        # ============================================================
        # 第二步：分别评分
        # ============================================================
        analysis_parts = []
        
        # --- 主讲人评分 ---
        if main_speaker:
            speaker_score, speaker_analysis = _score_individual(main_speaker, is_main_speaker=True)
            analysis_parts.append(f"🎤 主讲人 {main_speaker}: {speaker_score:.1f}分 - {speaker_analysis}")
        else:
            speaker_score = 5.0
            analysis_parts.append("⚠️ 未识别到主讲人")
        
        # --- 对谈嘉宾评分 ---
        if dialogue_guests:
            guest_scores = []
            for g in dialogue_guests:
                g_score, g_analysis = _score_individual(g, is_main_speaker=False)
                guest_scores.append(g_score)
                analysis_parts.append(f"💬 对谈 {g}: {g_score:.1f}分 - {g_analysis}")
            avg_guest_score = sum(guest_scores) / len(guest_scores)
        else:
            avg_guest_score = None  # 无对谈嘉宾
            analysis_parts.append("✅ 无对谈嘉宾（单人分享或纯讲座）")
        
        # --- 主持人影响（互动质量系数）---
        interaction_penalty = 1.0  # 默认无惩罚
        if host_person:
            host_score_data = self._get_host_score(host_person)
            host_score = host_score_data["score"]
            
            # 主持人差 → 对话质量打折
            if host_score < 6.0:
                interaction_penalty = 0.80 + (host_score / 50)  # 5分→0.9, 4分→0.88
                analysis_parts.append(
                    f"🎙️ 主持人 {host_person}: {host_score:.1f}分 → "
                    f"互动质量×{interaction_penalty:.2f}（主持人可能跑题）"
                )
            elif host_score < 7.0:
                interaction_penalty = 0.92
                analysis_parts.append(
                    f"🎙️ 主持人 {host_person}: {host_score:.1f}分 → "
                    f"互动质量×{interaction_penalty:.2f}（需注意提问方向）"
                )
            else:
                analysis_parts.append(
                    f"🎙️ 主持人 {host_person}: {host_score:.1f}分 → 优质主持"
                )
        
        # ============================================================
        # 第三步：计算加权总分
        # ============================================================
        if avg_guest_score is not None:
            # 有对谈嘉宾：主讲人60% + 对谈嘉宾40%，再乘以互动系数
            raw_score = speaker_score * 0.6 + avg_guest_score * 0.4
            final_score = raw_score * interaction_penalty
            analysis_parts.append(
                f"📊 嘉宾得分: {speaker_score:.1f}×0.6 + {avg_guest_score:.1f}×0.4 = "
                f"{raw_score:.1f} × {interaction_penalty:.2f} = **{final_score:.1f}**"
            )
        else:
            # 无对谈嘉宾：直接用主讲人分数
            final_score = speaker_score * interaction_penalty
            analysis_parts.append(f"📊 嘉宾得分: {final_score:.1f}（主讲人单独评分）")
        
        return round(min(10, max(0, final_score)), 1), " | ".join(analysis_parts)
    
    def _is_main_speaker(self, name: str, title: str) -> bool:
        """
        🆕 v2.0 改进版 - 判断是否为主讲人（作者/导演/艺术家）
        
        优先级：
        1. 明确的创作者头衔（作家/作者/学者）
        2. 标题中出现的名字（通常是主讲人）
        3. 已知创作者数据库匹配
        """
        # 去掉括号内的修饰语，提取纯名字
        clean_name = re.sub(r"[（(].*?[）)]", "", name).strip()
        
        # ========== 第一优先级：明确创作者头衔 ==========
        author_indicators = [
            "作家", "作者", "学者", "教授", "博士", "诗人",
            "导演", "艺术家", "画家", "作曲家", "建筑师",
        ]
        
        # 检查原始名称（包含头衔）
        if any(ind in name for ind in author_indicators):
            return True
        
        # ========== 第二优先级：已知创作者数据库 ==========
        known_creators = [
            "杨潇",   # 《重走》《可能的世界》《另一个国度》作者
            "许知远", # 理想国创始人，作家
            "刘瑜",   # 清华教授，《可能的历史》作者
            "梁文道", # 作家，文化评论人
            "熊培云", # 作家，自由主义者
            "陈丹青", # 艺术家，作家
            "木心",   # 诗人，作家
            "阿乙",   # 作家
            "双雪涛", # 作家
            "班宇",   # 作家
        ]
        
        if clean_name in known_creators or name in known_creators:
            return True
        
        # ========== 第三优先级：标题匹配 ==========
        if title and clean_name and (clean_name in title or name in title):
            return True
        
        # 特殊处理：如果名字在hosts列表中且标题格式像"××新书分享"
        if title and any(kw in title for kw in ["新书", "首发", "分享会", "对谈"]):
            # 通常第一个非主持人的是主讲人
            return True
        
        return False
    
    def _get_host_score(self, host_name: str) -> dict:
        """查询主持人数据库"""
        # 在主持人数据库中查找
        for category, host_list in self.host_db.items():
            for host_info in host_list:
                if host_name == host_info["name"] or any(alias in host_name for alias in host_info.get("aliases", [])):
                    return {
                        "score": host_info["score"],
                        "category": category,
                        "reason": host_info.get("reason", ""),
                        "warning": host_info.get("warning", ""),
                    }
        
        # 未在数据库中，基于头衔推断
        if any(kw in host_name for kw in ["教授", "博士", "学者", "研究员"]):
            return {"score": 8.0, "category": "inferred", "reason": "学术背景"}
        elif any(kw in host_name for kw in ["媒体", "记者", "主持", "主播"]):
            return {"score": 5.5, "category": "inferred", "reason": "媒体背景"}
        elif any(kw in host_name for kw in ["作家", "诗人", "作者"]):
            return {"score": 7.5, "category": "inferred", "reason": "创作者"}
        else:
            return {"score": 6.5, "category": "unknown", "reason": "未知"}
    
    def _score_content(self, title: str, description: str, category: List[str]) -> tuple:
        """评分：内容深度"""
        score = 6.0
        analyses = []
        
        # 1. 描述长度和信息密度
        if len(description) > 200:
            score += 1.0
            analyses.append("✅ 活动描述详细")
        elif len(description) < 50:
            score -= 1.5
            analyses.append("❌ 活动描述过于简略")
        
        # 2. 是否聚焦作品本身
        focus_keywords = [
            "写作过程", "创作心路", "创作历程", "幕后故事",
            "文本细读", "思想脉络", "核心观点", "理论框架",
            "田野调查", "研究方法", "艺术手法", "叙事策略",
            "in Germany", "在...写作", "历时", "走访",
        ]
        focus_count = sum(1 for kw in focus_keywords if kw in description)
        if focus_count >= 2:
            score += 1.5
            analyses.append(f"✅ 聚焦创作过程/核心内容(+{focus_count}个关键词)")
        elif focus_count == 0 and len(description) > 20:
            score -= 1.0
            analyses.append("⚠️ 未明确提及创作过程或核心内容")
        
        # 3. 泛泛而谈的警告词
        vague_keywords = [
            "畅谈", "分享", "交流", "探讨", "聊聊", "对话",
            "回顾", "展望", "感悟", "心得", "经历", "故事",
            "网络暴力", "媒体生涯", "工作回顾", "从业经历",
        ]
        vague_count = sum(1 for kw in vague_keywords if kw in description)
        if vague_count >= 3:
            score -= 1.5
            analyses.append(f"❌ 描述过于空泛，可能缺乏实质内容({vague_count}个模糊词)")
        
        # 4. 分类标签质量
        high_value_categories = ["学术讲座", "新书首发", "对谈", "文本细读", "大师课"]
        low_value_categories = ["签售会", "见面会", "分享会", "沙龙"]
        
        for cat in category:
            if cat in high_value_categories:
                score += 0.5
                analyses.append(f"✅ 分类'{cat}'预期内容丰富")
            elif cat in low_value_categories:
                score -= 0.3
                analyses.append(f"⚠️ 分类'{cat}'可能较浅")
        
        # 5. 标题质量
        if "——" in title or ":" in title or "-" in title:
            score += 0.5
            analyses.append("✅ 标题结构清晰，有明确主题")
        
        return max(0, min(10, score)), "；".join(analyses) if analyses else "内容信息不足"
    
    def _score_venue(self, organizer: str) -> tuple:
        """评分：机构口碑"""
        if not organizer:
            return 5.0, "未知机构"
        
        # 在所有类别中查找
        for category, venues in self.venue_db.items():
            for venue_name, venue_info in venues.items():
                if venue_name in organizer or organizer in venue_name:
                    score = venue_info["score"]
                    reason = venue_info["reason"]
                    
                    if category == "ideal_venues":
                        return score, f"✅ {organizer}: {reason}"
                    elif category == "variable_venues":
                        return score, f"⚠️ {organizer}: {reason}"
                    elif category == "commercial_venues":
                        return score, f"❌ {organizer}: {reason}"
        
        # 未找到，基于关键词推断
        if any(kw in organizer for kw in ["博物馆", "美术馆", "图书馆"]):
            return 7.5, f"✅ {organizer}: 公共文化机构，通常质量有保障"
        elif any(kw in organizer for kw in ["书店", "书局"]):
            return 6.5, f"❓ {organizer}: 书店活动，质量取决于具体策划"
        elif any(kw in organizer for kw in ["豆瓣", "同城"]):
            return 5.0, f"⚠️ {organizer}: 平台聚合，质量参差不齐"
        else:
            return 6.0, f"❓ {organizer}: 未知机构，无法评估历史表现"
    
    def _get_level(self, score: float) -> ScoreLevel:
        """根据分数返回等级"""
        if score >= 8.5:
            return ScoreLevel.EXCELLENT
        elif score >= 7.0:
            return ScoreLevel.GOOD
        elif score >= 5.5:
            return ScoreLevel.AVERAGE
        elif score >= 4.0:
            return ScoreLevel.BELOW_AVERAGE
        else:
            return ScoreLevel.POOR
    
    def _generate_recommendations(
        self, host_score, guest_score, content_score, venue_score, hosts, organizer
    ) -> List[str]:
        """生成建议"""
        recs = []
        
        if host_score < 6:
            recs.append("⚠️ 主持人得分偏低，建议提前了解其过往主持风格")
        
        if guest_score >= 8:
            recs.append("✅ 嘉宾阵容强大，值得一去")
        
        if content_score < 5.5:
            recs.append("❌ 活动描述空泛，现场可能缺乏深度内容")
        
        if venue_score >= 8:
            recs.append(f"✅ {organizer}历史质量优秀")
        elif venue_score <= 5:
            recs.append(f"⚠️ {organizer}质量不稳定，降低期望值")
        
        # 特殊建议
        if len(hosts) >= 2:
            media_hosts = [h for h in hosts if any(kw in h for kw in ["媒体", "记者", "主持", "主播"])]
            creator_hosts = [h for h in hosts if any(kw in h for kw in ["作家", "作者", "导演", "艺术家"])]
            
            if media_hosts and creator_hosts:
                recs.append(f"💡 注意: 媒体人({', '.join(media_hosts)})可能主导话题方向，创作者({', '.join(creator_hosts)})的观点可能被稀释")
        
        return recs if recs else ["各项指标均衡，可正常期待"]
    
    def _detect_red_flags(self, hosts, description, organizer) -> List[str]:
        """检测红旗警告"""
        flags = []
        
        # 媒体人+非媒体活动的组合
        media_in_non_media = False
        if any(kw in organizer for kw in ["书店", "理想国", "三联", "UCCA", "美术馆"]):
            for h in hosts:
                if any(kw in h for kw in ["媒体人", "记者", "主播"]) and "作家" not in h and "作者" not in h:
                    media_in_non_media = True
                    break
        
        if media_in_non_media:
            flags.append("🚩 媒体主持人可能在文化场所活动中偏向媒体行业话题")
        
        # 描述中有大量模糊词但无实质内容
        vague_words = ["畅谈", "分享", "交流", "探讨", "聊聊"]
        vague_in_desc = sum(1 for w in vague_words if w in description)
        substantive_words = ["研究", "理论", "文本", "分析", "方法论", "创作"]
        sub_in_desc = sum(1 for w in substantive_words if w in description)
        
        if vague_in_desc >= 3 and sub_in_desc == 0:
            flags.append("🚩 活动描述高度空泛，可能缺乏实质内容")
        
        # 票价与内容不匹配
        if "购书" in description or "88元" in description or "128元" in description:
            if len(description) < 100:
                flags.append("🚩 付费活动但描述简短，性价比存疑")
        
        return flags
    
    def batch_score(self, events: List[Dict]) -> List[Dict]:
        """
        批量评分
        
        Returns:
            包含原始数据和评分结果的列表，按总分降序排列
        """
        results = []
        for event in events:
            report = self.score_event(event)
            results.append({
                **event,
                "quality_score": report.total_score,
                "quality_level": report.level.value,
                "score_breakdown": {
                    "host": report.host_score,
                    "guest": report.guest_score,
                    "content": report.content_score,
                    "venue": report.venue_score,
                },
                "analysis": report.analysis,
                "recommendations": report.recommendations,
                "red_flags": report.red_flags,
            })
        
        # 按总分降序
        results.sort(key=lambda x: x["quality_score"], reverse=True)
        return results


# ============================================================
# 🆕 v2.0 个人评分函数（独立于角色）
# ============================================================

def _score_individual(name: str, is_main_speaker: bool = False) -> tuple:
    """
    🆕 v2.0 改进版 - 评估单个嘉宾的个人质量
    
    核心改进：
    - 创作者身份优先：即使有媒体背景，也先按创作者评分
    - 转型创作者特殊处理：记者→作家 这类人应该得高分
    - 已知作品加成：有经典作品的更高
    """
    base_score = 6.0
    analysis_parts = []
    
    # 提取纯名字（去掉头衔）
    clean_name = re.sub(r"[（(].*?[）)]", "", name).strip()
    
    # ========== 🌟 特殊规则：已知创作者数据库（最高优先级）==========
    known_creators_db = {
        "杨潇": {
            "base_score": 7.8,
            "reason": "《重走》《可能的世界》《另一个国度》作者，非虚构写作代表人物",
            "bonus_if_main": 0.5,  # 如果是主讲人额外加分
        },
        "许知远": {
            "base_score": 8.5,
            "reason": "理想国创始人，《十三邀》主理，深度文化评论人",
            "bonus_if_main": 0.3,
        },
        "刘瑜": {
            "base_score": 9.0,
            "reason": "清华教授，《可能的历史》《民主的细节》学术著作",
            "bonus_if_main": 0.3,
        },
        "梁文道": {
            "base_score": 8.2,
            "reason": "资深文化评论人，读书会主理，《思享家》系列",
            "bonus_if_main": 0.3,
        },
        "易立竞": {
            "base_score": 4.8,
            "reason": "知名媒体人，但非创作者，提问可能偏向媒体行业话题",
            "bonus_if_main": 0.0,
        },
        "肖瑶": {
            "base_score": 4.2,
            "reason": "媒体背景主持人，历史跑题案例（方所活动）",
            "bonus_if_main": 0.0,
        },
    }
    
    # 检查是否在已知创作者数据库中
    if clean_name in known_creators_db:
        creator_info = known_creators_db[clean_name]
        base_score = creator_info["base_score"]
        analysis_parts.append(f"✅ {clean_name}: {creator_info['reason']}")
        
        if is_main_speaker and creator_info["bonus_if_main"] > 0:
            base_score += creator_info["bonus_if_main"]
            analysis_parts.append(f"+{creator_info['bonus_if_main']:.1f} 主讲人加成")
        
        return round(base_score, 1), " | ".join(analysis_parts)
    
    # ========== 正面信号（通用） ==========
    positive_signals = [
        # 创作者（高分）
        {"pattern": "作家|作者", "weight": +1.5, "reason": "有实质作品"},
        {"pattern": "学者|教授|博士", "weight": +1.5, "reason": "学术背景"},
        {"pattern": "诗人", "weight": +1.2, "reason": "诗歌创作"},
        {"pattern": "导演|艺术家|画家", "weight": +1.3, "reason": "艺术创作者"},
        
        # 国际认可
        {"pattern": "诺贝尔|普利策|布克奖|龚古尔", "weight": +2.0, "reason": "国际顶级奖项得主"},
        {"pattern": "茅盾|鲁迅|老舍", "weight": +1.8, "reason": "国内重要文学奖项"},
    ]
    
    # ========== 负面信号（通用，但不覆盖创作者身份）==========
    caution_signals = [
        {"pattern": "网红|博主|KOL", "weight": -1.5, "reason": "流量导向，内容质量不稳定"},
        {"pattern": "营销|策划|运营", "weight": -1.0, "reason": "商业角色，可能偏向推广"},
    ]
    
    # ⚠️ 特殊处理："媒体人/记者" 只有在非创作者时才扣分
    is_creator = any(re.search(p["pattern"], name) for p in positive_signals[:4])
    
    if not is_creator:
        caution_signals.append(
            {"pattern": "媒体人|记者|主播", "weight": -1.2, "reason": "传播者身份，可能缺乏原创观点"}
        )
    
    # 应用正面信号
    for signal in positive_signals:
        if re.search(signal["pattern"], name):
            base_score += signal["weight"]
            analysis_part = f"+{signal['weight']:.1f} {signal['reason']}"
            
            # 主讲人额外加成
            if is_main_speaker and signal["weight"] > 1.0:
                base_score += 0.3
                analysis_part += "(主讲+0.3)"
            
            analysis_parts.append(analysis_part)
    
    # 应用负面信号
    for signal in caution_signals:
        if re.search(signal["pattern"], name):
            base_score += signal["weight"]
            analysis_parts.append(f"{signal['weight']:.1f} {signal['reason']}")
    
    # ========== 主讲人标记 ==========
    if is_main_speaker and base_score >= 7.0:
        analysis_parts.insert(0, "✅ 主讲人身份保护：个人贡献独立评估")
    
    # 限制范围
    final_score = max(0, min(10, base_score))
    
    # 生成分析文本
    if analysis_parts:
        analysis_text = " | ".join(analysis_parts)
    else:
        analysis_text = "❓ 信息不足，基于默认分"
    
    return round(final_score, 1), analysis_text


# ============================================================
# 测试 / 使用示例
# ============================================================
if __name__ == "__main__":
    # 示例1：你参加的方所活动（反面教材）
    event_bad = {
        "title": "杨潇 × 易立竞：往后看，向前走 ——《另一个国度》新书首发对谈·北京站",
        "time": "2026-07-25T15:00:00+08:00",
        "location": {"name": "方所北京店", "address": "北京市海淀区复兴路69号五棵松万达广场二层"},
        "hosts": ["杨潇（记者、作家）", "易立竞（资深媒体人）", "肖瑶（主持人）"],
        "organizer": "方所",
        "category": ["对谈", "新书发布"],
        "description": "《另一个国度》是《重走》《可能的世界》之后杨潇继续行走在路上的重磅新作。7月25日(周六)15:00，欢迎你来。",
        "fee": "免费报名 / 购书88元（含前排席位+签售资格）",
        "city": "北京",
    }
    
    # 示例2：理想国的高质量活动（正面教材）
    event_good = {
        "title": "许知远 × 刘瑜：技术的边界与公共生活的可能性 ——《一个民族的舞蹈》新书对谈",
        "time": "2026-08-02T14:00:00+08:00",
        "location": {"name": "郎园Vintage 虞社", "address": "北京市朝阳区通惠河北路郎园Vintage"},
        "hosts": ["许知远（作家、单向空间创始人）", "刘瑜（清华大学政治学系副教授）"],
        "organizer": "理想国",
        "category": ["对谈", "新书发布", "学术讲座"],
        "description": "《一个民族的舞蹈》是许知远继《十三邀》后的最新著作。本次对谈将深入探讨：技术如何重塑我们的公共生活？在算法时代，我们如何保持独立思考？刘瑜教授将从政治哲学角度，与许知远一起审视当代中国的精神图景。讨论将围绕书中核心章节展开，包括对德国法兰克福学派思想的继承与发展，以及作者历时三年走访欧洲十余国的田野调查发现。",
        "fee": "免费（需报名）",
        "city": "北京",
    }
    
    # 示例3：游吟诗人酒吧的小众戏剧（你感兴趣的）
    event_niche = {
        "title": "游吟诗人酒吧 · 《等待戈多》沉浸式朗读会",
        "time": "2026-07-26T19:30:00+08:00",
        "location": {"name": "游吟诗人酒吧", "address": "北京市东城区"},
        "hosts": ["（演员制）", "（开放麦）"],
        "organizer": "游吟诗人酒吧",
        "category": ["戏剧", "朗读会", "小众演出"],
        "description": "贝克特经典荒诞派剧作《等待戈多》沉浸式朗读。参与者可自愿上台朗读片段，随后进行自由讨论。我们将探讨：等待的意义、存在的荒诞性、以及这部1953年首演至今仍具震撼力的原因。",
        "fee": "68元（含一杯饮品）",
        "city": "北京",
    }
    
    scorer = QualityScorer()
    
    print("=" * 70)
    print("📊 活动质量评分系统 v2.0 - 测试报告")
    print("   🆕 新增：角色区分 + 互动质量模型 + 嘉宾保护机制")
    print("=" * 70)
    
    for label, event in [
        ("❌ 方所活动（踩雷案例）", event_bad), 
        ("✅ 理想国活动（推荐）", event_good), 
        ("🎭 小众戏剧（感兴趣）", event_niche)
    ]:
        print(f"\n{'─' * 60}")
        print(f"【{label}】")
        print(f"{'─' * 60}")
        report = scorer.score_event(event)
        
        print(f"\n📌 总分: {report.total_score}/10 [{report.level.value}]")
        print(f"\n📊 分项得分:")
        print(f"   主持人: {report.host_score}/10 (权重25%)")
        print(f"   嘉宾:   {report.guest_score}/10 (权重30%) 🆕 角色区分版")
        print(f"   内容:   {report.content_score}/10 (权重25%)")
        print(f"   机构:   {report.venue_score}/10 (权重20%)")
        
        print(f"\n🔍 详细分析:")
        for key, text in report.analysis.items():
            # 嘉宾分析可能很长，分行显示
            if key == "guest" and len(text) > 80:
                lines = text.split(" | ")
                print(f"   [{key}]:")
                for line in lines:
                    print(f"      {line}")
            else:
                print(f"   [{key}] {text}")
        
        if report.recommendations:
            print(f"\n💡 建议:")
            for rec in report.recommendations:
                print(f"   • {rec}")
        
        if report.red_flags:
            print(f"\n🚩 红旗警告:")
            for flag in report.red_flags:
                print(f"   ⚠️  {flag}")
