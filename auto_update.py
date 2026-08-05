#!/usr/bin/env python3
"""
auto_update.py — 城市人文日历 自动更新主入口
===============================================
一键完成：爬取数据 → 清洗去重 → 推送云端 → 生成报告

支持多城市：北京、上海、杭州、广州、成都、长沙、武汉、昆明
时间范围：自动抓取前后2周的活动数据

使用方法:
  python auto_update.py                    # 完整流程（爬取+推送，默认北京）
  python auto_update.py --cities 长沙,武汉  # 指定多个城市
  python auto_update.py --all-cities       # 抓取所有支持的城市
  python auto_update.py --dry-run          # 试运行（只爬取不推送）
  python auto_update.py --source douban    # 指定数据源
  python auto_update.py --output test.jsonl  # 指定输出文件

依赖: pip install requests beautifulsoup4

作者: 城市人文日历项目组
日期: 2026-07-24
版本: v2.0 (多城市版)
"""

import argparse
import json
import sys
import os
import re
from datetime import datetime, timezone, timedelta
from pathlib import Path

# ====== 配置 ======
CST = timezone(timedelta(hours=8))
DATA_DIR = Path(__file__).parent / "data"
DEFAULT_OUTPUT = DATA_DIR / "auto_scraped_events.jsonl"

# 🆕 多城市配置
ALL_CITIES = ["北京", "上海", "杭州", "广州", "成都", "长沙", "武汉", "昆明"]
DEFAULT_CITIES = ["北京"]  # 默认只抓取北京

# 🆕 时间范围配置（2周窗口）
# 用户要求：比如7月24日，展示7月1日~8月7日的数据
TIME_RANGE_DAYS = 14  # 前后各7天，共2周

# 云函数配置
ADMIN_SECRET = "city-humanities-2026"
FETCH_EVENTS_URL = ""  # 从环境变量或命令行参数获取

# ====== 质量过滤配置 ======
# 🎯 用户需求（2026-07-24 明确）：只要高质量人文活动
# ✅ 保留：讲座、读书会、展览、沙龙、签售、对谈、新书发布
# ❌ 排除：观影、音乐会、脱口秀、魔术、喜剧、话剧/舞台剧

# 优质机构白名单（优先保留）
QUALITY_ORGANIZERS = [
    '理想国', '单向空间', '方所', 'UCCA', 'PAGEONE',
    'SKP RDV', '三联韬奋', '建投书局', '中信书店',
    '首都图书馆', '中华书局', '中间美术馆', '蓬蒿剧场',
    '郎园', '码字人', '晓书馆', '模范书局',
    '全民畅读', '西西弗', '言几又', '钟书阁', '上海三联',
    '博集天卷', '新经典', '读库', '未读', '后浪',
    '广西师大', '中信出版', '机械工业出版社',
    # 🆕 各城市优质文化机构
    '朵云书院', '光的空间', '思南书局',  # 上海
    '1200bookshop', '广东省博物馆', '广东美术馆',  # 广州
    'A4美术馆', '成都博物馆',  # 成都
    '谢子龙影像', '李自健美术馆', '岳麓书社', '乐之书店',  # 长沙
    '卓尔书店', '物外书店', '湖北省博物馆',  # 武汉
    '东方书店', '大象书店', '云南省博物馆', 'CGK',  # 昆明
]

# 垃圾关键词黑名单（直接过滤）
SPAM_KEYWORDS = [
    'demo', 'test', '测试', '示例', 'sample',
    '若曯',  # 乱码/无意义标题
    '凡人电影', '贤Movie', '中国影视创意联', '逆水行舟',
    '猫眼', '互友旅行', '互助网', '小互', '年糕肚',
    # ❌ 用户明确不要的类型（2026-07-24 新增）
    '观影', '看电影', '观影团',  # 观影活动
    '音乐会', '演唱会', '音乐节',  # 音乐演出
    '脱口秀', '开放麦', '即兴夜',  # 脱口秀/喜剧
    '魔术', '心灵魔术', '近景魔术',  # 魔术表演
    '喜剧', '爆笑', '解压', '搞笑',  # 喜剧娱乐
    '话剧', '舞台剧', '音乐剧', '沉浸式戏剧',  # 舞台剧（非人文讲座）
    '剧本杀', '密室逃脱',  # 游戏类
    '社交', '脑暴', '创业者', '创业',  # 商业社交
    '相亲', '交友', '脱单',  # 婚恋社交
    '派对', '聚会', '酒局',  # 派对聚会
    '旅游', '旅行', '一日游', '周边游',  # 旅游类
    '徒步', '登山', '骑行',  # 运动户外
]

# 垃圾机构黑名单（这些"机构"发布的都是垃圾）
SPAM_ORGANIZERS = [
    '猫眼', '互友旅行', '互助网', 'site.douban.com',
    # 🆕 非人文机构（2026-07-24 新增）
    '贤Movie', '凡人',  # 观影团
    # 🆕 豆瓣相关非真实机构（2026-07-25 新增）
    '豆瓣小组',  # 不展示豆瓣小组作为机构名（但保留豆瓣同城活动）
]

# 最低标题长度（字符数）
MIN_TITLE_LENGTH = 4

# 必须包含的关键信息（至少满足一项）— 🎯 只保留纯人文活动
REQUIRED_INFO_PATTERNS = [
    # ✅ 讲座/分享/对谈类（核心）
    r'讲座', r'分享会', r'对谈', r'沙龙', r'读书会', r'签售',
    r'新书', r'发布', r'发布会', r'见面会', r'读者见面',
    r'作者', r'作家', r'诗人', r'学者', r'教授', r'嘉宾',

    # ✅ 展览/艺术类（美术馆/博物馆）
    r'展览', r'展出', r'艺术展', r'画展', r'摄影展',
    r'文献展', r'回顾展', r'个展', r'群展',
    r'开幕', r'导览', r'策展人', r'艺术家',

    # ✅ 文化机构/场所（🆕 精简为纯人文场馆）
    r'美术馆', r'博物馆', r'图书馆', r'书店', r'画廊',
    r'艺术中心', r'文化馆', r'纪念馆',

    # ✅ 人文主题关键词
    r'文学', r'诗歌', r'历史', r'哲学', r'建筑', r'设计',
    r'摄影', r'非遗', r'民俗', r'传统', r'古典',
    r'理想国', r'单向', r'方所', r'三联',  # 知名文化品牌
]


def run_scraper(source: str = "all", output_file: Path = DEFAULT_OUTPUT,
                 cities: list = None) -> int:
    """
    运行多源爬虫抓取活动数据（支持多城市）

    Args:
        source: 数据源（all/douban/huodongxing/elvita/multi_v2）
                - multi_v2: 使用新的多源聚合爬虫（公众号+微博+活动行+官网）⭐推荐
        output_file: 输出文件路径
        cities: 要抓取的城市列表（默认 ["北京"]）

    Returns:
        获取到的活动数量
    """
    if cities is None:
        cities = DEFAULT_CITIES

    print("\n" + "=" * 60)
    print("🕷️ 第一步：运行爬虫抓取数据")
    print("=" * 60)
    print(f"   📍 目标城市: {', '.join(cities)}")

    try:
        # 动态导入多源爬虫
        scraper_dir = Path(__file__).parent / "scraper" / "sources"
        sys.path.insert(0, str(scraper_dir))
        # 🔧 项目根目录也加入 path，便于以包方式导入 douban_html（其内部用相对导入）
        sys.path.insert(0, str(Path(__file__).parent))

        # 🆕 v2.0 多源聚合爬虫（公众号+微博+活动行+官网）
        if source in ["all", "multi_v2", "official"]:
            all_events = []

            # 🔧 架构决策（2026-08-05）：
            #   source="all"（GitHub Actions 默认）只跑【豆瓣HTML】这一条可靠主干。
            #   原因：v2 多源爬虫（微博/公众号/活动行/官网）在 CI 环境极不稳定，
            #   返回大量旧文(2016-2023)、非活动内容(招聘/销量排行)、空时间数据，
            #   严重污染数据库。公众号内容改为「人工投喂」模式：
            #   用户发链接 → AI 解析 → 手动入库（见 cloud_import / app.js 兜底）。
            #   如需测试 v2，可显式指定 --source multi_v2。

            if source == "all":
                try:
                    from scraper.sources.douban_html import fetch_douban_events
                    print("\n   📚 抓取豆瓣同城（可靠主干）...")
                    for city in cities:
                        try:
                            city_events = fetch_douban_events(city, max_pages=3)
                            # 去掉内部 _meta 字段，保持格式一致
                            city_events = [
                                {k: v for k, v in e.items() if k != "_meta"}
                                for e in city_events
                            ]
                            all_events.extend(city_events)
                            print(f"   ✅ 豆瓣({city}): {len(city_events)} 条")
                        except Exception as ce:
                            print(f"   ⚠️ 豆瓣({city})抓取失败: {ce}")
                except Exception as e:
                    print(f"   ⚠️ 豆瓣爬虫导入/运行失败: {e}")

            else:
                # multi_v2 / official 模式：跑 v2（需人工确认质量）
                try:
                    print("\n   🆕 使用多源聚合爬虫 v2.0（公众号+微博+活动行+官网）")
                    from scraper.sources.multi_source_scraper_v2 import MultiSourceScraperV2
                    scraper_v2 = MultiSourceScraperV2()
                    v2_events = scraper_v2.scrape_all(cities=cities)
                    # 只保留有有效时间的事件（过滤空时间/旧文）
                    v2_valid = [e for e in v2_events if e.get("time")]
                    all_events.extend(v2_valid)
                    print(f"   ℹ️ v2 抓到 {len(v2_valid)} 条（含有效时间）")
                except Exception as e:
                    print(f"   ⚠️ v2 爬虫失败: {e}")

            # 内存去重（避免 v2 与豆瓣抓到同一场活动重复写入）
            seen = set()
            deduped = []
            for ev in all_events:
                key = (ev.get("title", "")[:20], ev.get("time", "")[:10])
                if key in seen:
                    continue
                seen.add(key)
                deduped.append(ev)
            all_events = deduped

            # 保存结果
            if all_events:
                with open(output_file, 'w', encoding='utf-8') as f:
                    for event in all_events:
                        f.write(json.dumps(event, ensure_ascii=False) + '\n')

            return len(all_events)

        # v1.0 传统爬虫（兼容旧逻辑）
        from multi_source_scraper import MultiSourceScraper, run_scraper as run_multi

        if source != "all":
            print(f"   📌 指定数据源: {source}")

        # 🆕 多城市抓取
        print(f"\n   🚀 开始爬取 {len(cities)} 个城市...")

        all_events = []
        for city in cities:
            print(f"\n   {'─' * 40}")
            print(f"   🏙️ 正在抓取 [{city}] 的活动...")
            print(f"   {'─' * 40}")

            try:
                # 为每个城市运行爬虫
                city_output = output_file.parent / f"{output_file.stem}_{city}{output_file.suffix}"
                city_events = run_multi(source=source, output_file=str(city_output), city=city)

                # 🔧 修复：将 Event 对象转换为字典，并添加城市标记
                from dataclasses import asdict
                city_event_dicts = []
                for event in city_events:
                    event_dict = asdict(event) if hasattr(event, '__dataclass_fields__') else event
                    if 'city' not in event_dict or not event_dict.get('city'):
                        event_dict['city'] = city
                    city_event_dicts.append(event_dict)

                all_events.extend(city_event_dicts)
                print(f"   ✅ {city}: 获取 {len(city_events)} 条活动")

            except Exception as e:
                print(f"   ⚠️ {city} 抓取失败: {e}")
                continue

        # 合并所有城市的数据到统一输出文件
        if all_events:
            _save_jsonl(all_events, output_file)

        print(f"\n{'=' * 60}")
        print(f"✅ 爬取完成！共获取 {len(all_events)} 条活动（{len(cities)} 个城市）")

        count = len(all_events) if all_events else 0
        print(f"\n   ✅ 爬取完成！共获取 {count} 条活动")

        return count

    except ImportError as e:
        print(f"❌ 导入爬虫模块失败: {e}")
        print("   请确保 scraper/sources/multi_source_scraper.py 存在")
        return 0
    except Exception as e:
        print(f"❌ 爬虫运行失败: {e}")
        import traceback
        traceback.print_exc()
        return 0


def _save_jsonl(events: list, output_file: Path):
    """保存事件列表到 JSON Lines 文件"""
    output_file.parent.mkdir(parents=True, exist_ok=True)
    with open(output_file, 'w', encoding='utf-8') as f:
        for event in events:
            f.write(json.dumps(event, ensure_ascii=False) + '\n')
    print(f"   📁 已保存到: {output_file}")


def load_scraped_data(file_path: Path) -> list:
    """加载爬虫输出的 JSON Lines 文件"""
    if not file_path.exists():
        print(f"❌ 数据文件不存在: {file_path}")
        return []

    events = []
    with open(file_path, 'r', encoding='utf-8') as f:
        for line_num, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
                events.append(event)
            except json.JSONDecodeError as e:
                print(f"⚠️ 第{line_num}行解析失败: {e}")

    return events


def filter_quality(events: list) -> tuple:
    """
    质量过滤：只保留高质量的文化活动

    过滤规则：
    1. 白名单机构优先保留
    2. 黑名单关键词直接过滤
    3. 标题长度检查
    4. 内容相关性检查（是否为文化活动）

    Returns:
        (高质量事件列表, 被过滤的事件列表)
    """
    print("\n" + "=" * 60)
    print("🎯 第二步（增强）：质量过滤与清洗")
    print("=" * 60)

    high_quality = []
    filtered = []

    for i, event in enumerate(events):
        title = event.get('title', '')
        organizer = event.get('organizer', '')
        description = event.get('description', '')

        # 规则1：黑名单关键词检测
        title_lower = title.lower().strip()
        is_spam = False
        spam_reason = ""

        for keyword in SPAM_KEYWORDS:
            if keyword in title_lower:
                is_spam = True
                spam_reason = f"包含垃圾关键词: '{keyword}'"
                break

        # 规则1.5：🆕 垃圾机构检测（2026-07-24 新增）
        if not is_spam:
            for spam_org in SPAM_ORGANIZERS:
                if spam_org in organizer or spam_org in title_lower:
                    is_spam = True
                    spam_reason = f"来自垃圾机构: '{spam_org}'"
                    break

        if is_spam:
            filtered.append({
                'index': i,
                'title': title,
                'reason': spam_reason,
                'level': 'spam'
            })
            continue

        # 规则2：标题长度检查
        if len(title.strip()) < MIN_TITLE_LENGTH:
            filtered.append({
                'index': i,
                'title': title,
                'reason': f"标题过短 ({len(title.strip())}字符)",
                'level': 'low_quality'
            })
            continue

        # 规则3：纯 emoji 或无意义内容检测
        # 移除空格和标点后，检查是否只剩下 emoji
        clean_title = re.sub(r'[\s\W_]+', '', title)
        if len(clean_title) == 0 or (len(clean_title) < 2 and not any('\u4e00' <= c <= '\u9fff' for c in clean_title)):
            filtered.append({
                'index': i,
                'title': title,
                'reason': "标题无实质内容",
                'level': 'low_quality'
            })
            continue

        # 规则4：白名单机构优先 + 文化活动相关性
        is_quality_org = any(org in organizer for org in QUALITY_ORGANIZERS)

        # 检查是否为文化活动（标题/描述中包含文化相关关键词）
        combined_text = f"{title} {organizer} {description}"
        is_cultural_event = any(
            re.search(pattern, combined_text)
            for pattern in REQUIRED_INFO_PATTERNS
        )

        # 判断质量等级
        if is_quality_org or is_cultural_event:
            event['_quality_score'] = 100 if is_quality_org else 80
            high_quality.append(event)
        else:
            # 不是明确的文化活动，标记为低质量
            filtered.append({
                'index': i,
                'title': title[:40],
                'reason': "非文化活动或来源不明",
                'level': 'unclear'
            })

    # 输出统计
    print(f"\n   📊 质量过滤结果:")
    print(f"   ✅ 高质量数据: {len(high_quality)} 条")
    print(f"   ❌ 被过滤: {len(filtered)} 条")

    if filtered:
        # 按过滤原因分组统计
        spam_count = sum(1 for f in filtered if f['level'] == 'spam')
        low_count = sum(1 for f in filtered if f['level'] == 'low_quality')
        unclear_count = sum(1 for f in filtered if f['level'] == 'unclear')

        print(f"\n   📋 过滤详情:")
        print(f"      - 垃圾内容: {spam_count} 条")
        print(f"      - 低质量: {low_count} 条")
        print(f"      - 非文化活动: {unclear_count} 条")

        print(f"\n   ⚠️ 被过滤的示例 (前5条):")
        for f in filtered[:5]:
            print(f"     - [{f['level']}] {f['title']} : {f['reason']}")

    return high_quality, filtered


def deduplicate_events(events: list, client) -> list:
    """
    去重：移除数据库中已存在的重复数据

    去重规则：
    - 相同标题 + 相同时间 → 视为重复

    Args:
        events: 待写入的事件列表
        client: WechatCloudDBClient 实例

    Returns:
        去重后的事件列表
    """
    if not events:
        return []

    # 构建去重键集合（从数据库查询）
    try:
        # 使用 count 查询每个事件是否已存在
        unique_events = []
        duplicate_titles = set()

        for event in events:
            title = event.get('title', '').strip()
            time_str = event.get('time', '').strip()

            if not title:
                unique_events.append(event)
                continue

            # 构建查询条件（转义特殊字符）
            escaped_title = title.replace('"', r'\"')

            # 查询是否存在相同标题的记录
            where_clause = json.dumps({"title": escaped_title}, ensure_ascii=False)
            count_query = (
                'db.collection("events")'
                f".where({where_clause})"
                ".count()"
            )

            try:
                result = client._api_call("databasecount", count_query)
                exists_count = result.get("count", 0)

                if exists_count > 0:
                    # 已存在，跳过
                    duplicate_titles.add(title[:30])
                    continue
                else:
                    # 不存在，保留
                    unique_events.append(event)

            except Exception as e:
                # 查询失败时保守处理：保留该条数据
                print(f"     ⚠️ 去重查询失败 ({title[:20]}...): {e}")
                unique_events.append(event)

        return unique_events

    except Exception as e:
        print(f"   ⚠️ 去重过程出错: {e}")
        print(f"   💡 保留所有数据以避免丢失")
        return events


def validate_events(events: list) -> tuple:
    """
    验证并清洗活动数据

    Returns:
        (有效事件列表, 错误列表)
    """
    print("\n" + "=" * 60)
    print("🔍 第二步：数据验证与清洗")
    print("=" * 60)

    valid = []
    errors = []
    required_fields = ['id', 'title', 'time', 'location', 'organizer', 'city']

    for i, event in enumerate(events):
        # 检查必填字段
        missing = [f for f in required_fields if f not in event or not event[f]]
        if missing:
            errors.append({
                'index': i,
                'title': event.get('title', '未知'),
                'error': f'缺少必填字段: {missing}'
            })
            continue

        # 验证时间格式
        time_str = event.get('time', '')
        if not time_str or len(time_str) < 10:
            errors.append({
                'index': i,
                'title': event.get('title', '未知'),
                'error': '时间格式无效'
            })
            continue

        valid.append(event)

    print(f"\n   📊 验证结果:")
    print(f"   ✅ 有效数据: {len(valid)} 条")
    print(f"   ❌ 无效数据: {len(errors)} 条")

    if errors:
        print(f"\n   ⚠️ 错误详情 (前5条):")
        for err in errors[:5]:
            print(f"     - [{err['index']}] {err['title'][:30]}... : {err['error']}")

    return valid, errors


def push_to_cloud(events: list, dry_run: bool = False) -> dict:
    """
    推送数据到微信云开发数据库（使用微信官方 HTTP API）

    Args:
        events: 活动数据列表
        dry_run: 是否试运行

    Returns:
        推送结果字典
    """
    print("\n" + "=" * 60)
    print("☁️ 第三步：推送到云数据库")
    print("=" * 60)

    # 检查必要的环境变量
    appid = os.environ.get("WECHAT_APPID", "wx90b81ac1399f0efe")
    app_secret = os.environ.get("WECHAT_APPSECRET", "")
    env_id = os.environ.get("ENV_ID", "cloud1-d4gfqy3l3f4c767e6")

    if not app_secret:
        print("\n   ⚠️ 未配置 WECHAT_APPSECRET 环境变量")
        print("   跳过云端推送")
        print("\n   💡 要启用推送功能:")
        print("      export WECHAT_APPSECRET=\"你的AppSecret\"")
        return {"code": 0, "message": "skipped (no AppSecret)", "dry_run": True}

    from push_to_cloud_api import WechatCloudDBClient

    client = WechatCloudDBClient(appid, app_secret, env_id)

    print(f"\n   📤 推送信息:")
    print(f"   环境: {env_id}")
    print(f"   数据量: {len(events)} 条")

    if dry_run:
        print(f"\n   🔍 [试运行] 不实际写入数据库")
        print(f"\n   📋 数据预览 (前5条):")
        for e in events[:5]:
            org = e.get('organizer', '?')
            title = e.get('title', '?')[:40]
            print(f"     • [{org}] {title}")
        return {"code": 0, "message": "dry-run success", "dry_run": True}

    try:
        # 确保集合存在
        client.create_collection("events")

        # ====== 新增：自动清理垃圾数据 ======
        print("\n🧹 推送前清理垃圾数据...")
        cleanup_result = client.delete_spam_records("events", dry_run=False)

        spam_deleted = cleanup_result.get("deleted", 0)
        if spam_deleted > 0:
            print(f"   ✅ 已清理 {spam_deleted} 条垃圾数据")

        # ====== 新增：去重检查 ======
        print("\n🔄 检查重复数据...")
        original_count = len(events)
        events = deduplicate_events(events, client)
        dedup_count = original_count - len(events)

        if dedup_count > 0:
            print(f"   ✅ 去重完成，移除 {dedup_count} 条重复数据")
            print(f"   📊 待写入: {len(events)} 条 (原来 {original_count} 条)")
        else:
            print(f"   ℹ️ 无重复数据")

        # 注意：不再清空旧数据，改为增量更新
        # 这样可以保留已有的优质机构数据
        # client.delete_all("events")  # 已注释：不清空

        # 写入新数据（增量模式）
        if len(events) > 0:
            success_count = client.add_many("events", events)
        else:
            print("\n⚠️ 所有数据都是重复的，跳过写入")
            success_count = 0

        # 验证
        final_count = client.get_count("events")

        if success_count > 0:
            print(f"\n   ✅ 推送成功！")
            print(f"   成功写入: {success_count} 条")
            print(f"   集合总数: {final_count} 条")
            return {"code": 0, "message": f"success ({success_count} records)", "count": success_count}
        else:
            # ⚠️ 没有新数据写入 ≠ 错误（可能只是数据已存在）
            print(f"\n   ℹ️ 无新数据写入（数据已存在或全部重复）")
            print(f"   集合总数: {final_count} 条（未变）")
            return {"code": -2, "message": "no new records (all exist)"}  # -2 = 跳过，非错误

    except Exception as e:
        error_msg = str(e)
        print(f"\n   ❌ 推送异常: {error_msg}")
        return {"code": -1, "message": error_msg}


def generate_report(event_count: int, valid_count: int, push_result: dict, duration: float,
                    filtered_count: int = 0):
    """生成运行报告"""
    print("\n" + "=" * 60)
    print("📊 运行报告")
    print("=" * 60)

    push_code = push_result.get("code", -1)
    push_status = "✅ 成功" if push_code == 0 else ("⏭️ 跳过" if push_code in [-2] or push_result.get("dry_run") else "❌ 失败")

    report = f"""
┌─────────────────────────────────────────────┐
│         城市人文日历 自动更新报告             │
├─────────────────────────────────────────────┤
│ 运行时间: {datetime.now(CST).strftime('%Y-%m-%d %H:%M:%S')}
│ 总耗时:   {duration:.1f} 秒
├─────────────────────────────────────────────┤
│ 爬取数据: {event_count} 条
│ 质量过滤: ✅ {valid_count} 条 / ❌ {filtered_count} 条被过滤
│ 推送状态: {push_status}
│ 推送详情: {push_result.get('message', 'N/A')}
└─────────────────────────────────────────────┘
"""
    print(report)

    # 保存报告到文件
    report_file = DATA_DIR / f"update_report_{datetime.now(CST).strftime('%Y%m%d_%H%M%S')}.txt"
    try:
        with open(report_file, 'w', encoding='utf-8') as f:
            f.write(report)
        print(f"📄 报告已保存: {report_file}")
    except Exception as e:
        print(f"⚠️ 保存报告失败: {e}")


def main():
    parser = argparse.ArgumentParser(
        description="🚀 城市人文日历 - 自动更新工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python auto_update.py                  # 完整流程
  python auto_update.py --dry-run        # 只爬取不推送
  python auto_update.py --source douban  # 只用豆瓣数据源
  python auto_update.py --output out.jsonl  # 自定义输出路径

环境变量:
  FETCH_EVENTS_URL   云函数 HTTP 触发地址（推送时需要）
        """,
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="试运行模式：只爬取和验证，不推送到云端"
    )
    parser.add_argument(
        "--source", "-s",
        default="all",
        choices=["all", "douban", "huodongxing", "elvita"],
        help="指定数据源（默认: all）"
    )
    parser.add_argument(
        "--output", "-o",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"输出文件路径（默认: {DEFAULT_OUTPUT}）"
    )
    parser.add_argument(
        "--url", "-u",
        default="",
        help="云函数 HTTP 触发地址（也可用环境变量 FETCH_EVENTS_URL）"
    )
    # 🆕 多城市参数
    parser.add_argument(
        "--cities", "-c",
        default="",
        help="指定要抓取的城市（逗号分隔），如: 长沙,武汉,昆明"
    )
    parser.add_argument(
        "--all-cities",
        action="store_true",
        help="抓取所有支持的城市（北京、上海、杭州、广州、成都、长沙、武汉、昆明）"
    )

    args = parser.parse_args()

    # 🆕 解析城市参数
    target_cities = None
    if args.all_cities:
        target_cities = ALL_CITIES
    elif args.cities:
        # 解析逗号分隔的城市列表
        target_cities = [c.strip() for c in args.cities.split(",") if c.strip()]
        # 验证城市名称
        invalid_cities = [c for c in target_cities if c not in ALL_CITIES]
        if invalid_cities:
            print(f"❌ 不支持的城市: {', '.join(invalid_cities)}")
            print(f"   支持的城市: {', '.join(ALL_CITIES)}")
            sys.exit(1)
    else:
        target_cities = DEFAULT_CITIES

    # 全局设置 URL
    global FETCH_EVENTS_URL
    FETCH_EVENTS_URL = args.url or os.environ.get("FETCH_EVENTS_URL", "")

    start_time = datetime.now()

    print("\n" + "🚀" * 30)
    print("       城市人文日历 自动更新系统 v2.0 (多城市版)")
    print("🚀" * 30)
    print(f"\n⏰ 开始时间: {datetime.now(CST).strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"📌 数据源: {args.source}")
    print(f"🏙️ 目标城市: {', '.join(target_cities)}")
    print(f"📁 输出文件: {args.output}")
    print(f"🔁 试运行: {'是' if args.dry_run else '否'}")
    print(f"📅 时间范围: 前后 {TIME_RANGE_DAYS//2} 天（共2周窗口）")

    # Step 1: 运行爬虫（传入城市列表）
    event_count = run_scraper(source=args.source, output_file=args.output, cities=target_cities)

    if event_count == 0:
        print("\n⚠️ 未获取到任何数据，终止流程")
        generate_report(0, 0, {"code": 0, "message": "no data"}, 0)
        sys.exit(0)

    # Step 2: 加载并质量过滤
    events = load_scraped_data(args.output)
    quality_events, filtered_events = filter_quality(events)

    if not quality_events:
        print("\n⚠️ 所有数据都被质量过滤器拦截，终止流程")
        print("💡 提示：可能需要调整爬虫目标或放宽过滤规则")
        generate_report(event_count, 0, {"code": -2, "message": "all filtered by quality check"}, 0)
        sys.exit(0)

    # Step 3: 数据格式验证
    valid_events, errors = validate_events(quality_events)

    if not valid_events:
        print("\n❌ 所有数据都未通过验证，终止流程")
        generate_report(event_count, 0, {"code": -1, "message": "validation failed"},
                       (datetime.now() - start_time).total_seconds())
        sys.exit(1)

    # Step 3: 推送到云端
    push_result = push_to_cloud(valid_events, dry_run=args.dry_run)

    # 生成报告
    duration = (datetime.now() - start_time).total_seconds()
    generate_report(event_count, len(valid_events), push_result, duration,
                    filtered_count=len(filtered_events))

    # 返回退出码
    exit_code = 0 if push_result.get("code") in [0, -2] else 1
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
