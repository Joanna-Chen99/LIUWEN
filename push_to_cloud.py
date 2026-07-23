#!/usr/bin/env python3
"""
push_to_cloud.py — 将爬取的数据推送到微信云开发数据库
=====================================================
使用方法:
  python push_to_cloud.py                    # 推送 data/events.json 到云端
  python push_to_cloud.py --file custom.json  # 指定文件
  python push_to_cloud.py --dry-run           # 试运行（不实际写入）

依赖: pip install requests
"""

import argparse
import json
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

import requests

# ====== 配置 ======
# ⚠️ 这些值需要在云开发控制台获取后填入
CLOUD_ENV_ID = ""  # 云环境 ID
ADMIN_SECRET = "city-humanities-2026"  # 与 fetchEvents 云函数中的一致

# 如果使用 HTTP 触发方式，填写云函数的 HTTP 地址
# （在云开发控制台 → 云函数 → fetchEvents → 触发方式 中开启 HTTP 触发后获得）
FETCH_EVENTS_URL = ""

CST = timezone(timedelta(hours=8))


def load_events(file_path: str) -> list[dict]:
    """加载活动数据文件（支持 JSON 和 JSON Lines 两种格式）"""
    path = Path(file_path)
    if not path.exists():
        print(f"❌ 文件不存在: {path}")
        sys.exit(1)

    events = []

    # 尝试 JSON Lines 格式（每行一个JSON对象）
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line_num, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    event = json.loads(line)
                    events.append(event)
                except json.JSONDecodeError:
                    # 如果第一行就失败，可能是普通 JSON 数组格式
                    if line_num == 1:
                        break
                    print(f"⚠️ 第{line_num}行解析失败，跳过")
                    continue
            else:
                # 成功读取所有行（JSON Lines 格式）
                print(f"📄 已加载 {len(events)} 条活动 (JSON Lines 格式)")
                return events
    except Exception as e:
        pass

    # 回退到标准 JSON 数组格式
    try:
        with open(path, "r", encoding="utf-8") as f:
            events = json.load(f)

        # 如果是字典（旧格式），尝试提取事件列表
        if isinstance(events, dict):
            events = events.get("events", [events])

        print(f"📄 已加载 {len(events)} 条活动 (JSON 格式)")
        return events

    except Exception as e:
        print(f"❌ 文件解析失败: {e}")
        sys.exit(1)


def push_via_http(events: list[dict], dry_run: bool = False) -> dict:
    """
    通过 HTTP API 推送到云函数

    这是 GitHub Actions 推荐的方式，不需要安装 wx-server-sdk
    """
    if not FETCH_EVENTS_URL:
        print("❌ 未配置 FETCH_EVENTS_URL")
        print("   请在云开发控制台为 fetchEvents 开启 HTTP 触发方式，然后填写 URL")
        sys.exit(1)

    payload = {
        "events": events,
        "secret": ADMIN_SECRET,
        "source": "scraper",
        "timestamp": datetime.now(CST).isoformat(),
    }

    headers = {
        "Content-Type": "application/json",
        "X-Admin-Secret": ADMIN_SECRET,
        "User-Agent": "CityHumanitiesScraper/1.0",
    }

    print(f"\n📤 正在推送到云端...")
    print(f"   URL: {FETCH_EVENTS_URL}")
    print(f"   数据量: {len(events)} 条")

    if dry_run:
        print("   🔍 [试运行] 不会实际发送请求")
        print(f"\n   Payload 预览 (前 2 条):")
        for e in events[:2]:
            print(f"     - [{e.get('organizer', '?')}] {e.get('title', '?')[:50]}")
        return {"code": 0, "message": "dry-run success"}

    try:
        resp = requests.post(
            FETCH_EVENTS_URL,
            json=payload,
            headers=headers,
            timeout=30,
        )

        result = resp.json()
        return result

    except requests.exceptions.ConnectionError as e:
        return {"code": -1, "message": f"连接失败: {e}"}
    except requests.exceptions.Timeout:
        return {"code": -1, "message": "请求超时"}
    except Exception as e:
        return {"code": -1, "message": str(e)}


def push_summary(result: dict):
    """打印推送结果摘要"""
    code = result.get("code", -1)
    msg = result.get("message", "")
    data = result.get("data", {})

    print("\n" + "=" * 50)
    if code == 0:
        print("✅ 推送成功！")
        print(f"   {msg}")
        if data:
            print(f"\n   📊 统计:")
            print(f"   总接收: {data.get('totalReceived', '?')} 条")
            print(f"   新增:   {data.get('added', '?')} 条")
            print(f"   更新:   {data.get('updated', '?')} 条")
            print(f"   错误:   {data.get('errors', '?')} 条")

            errors = data.get("errorDetails", [])
            if errors:
                print(f"\n   ⚠️ 错误详情:")
                for err in errors[:5]:
                    print(f"     - {err.get('id', '?')}: {err.get('error', '?')}")
    else:
        print(f"❌ 推送失败 (code={code})")
        print(f"   {msg}")

    print("=" * 50)


def main():
    parser = argparse.ArgumentParser(
        description="📤 城市人文日历 - 数据推送工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python push_to_cloud.py              # 推送默认文件 (data/events.json)
  python push_to_cloud.py --dry-run    # 试运行
  python push_to_cloud.py --file my_events.json  # 指定文件
        """,
    )
    parser.add_argument(
        "--file", "-f",
        default="data/auto_scraped_events.jsonl",
        help="要推送的活动数据文件（默认: data/auto_scraped_events.jsonl）",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="试运行模式：只预览不发送",
    )

    args = parser.parse_args()

    # 加载数据
    events = load_events(args.file)

    if not events:
        print("⚠️ 没有可推送的数据")
        sys.exit(0)

    # 推送
    result = push_via_http(events, dry_run=args.dry_run)

    # 输出结果
    push_summary(result)

    sys.exit(0 if result.get("code") == 0 else 1)


if __name__ == "__main__":
    main()
