#!/usr/bin/env python3
"""
query_database.py — 查询微信云数据库中的实际数据
===============================================
用于调试：查看 events 集合中所有记录的真实内容

使用方法:
    export WECHAT_APPSECRET="你的AppSecret"
    python query_database.py
"""

import os
import sys
import json
import base64
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent))

from push_to_cloud_api import WechatCloudDBClient


def main():
    # 从环境变量读取配置
    appid = os.environ.get("WECHAT_APPID", "wx90b81ac1399f0efe")
    app_secret = os.environ.get("WECHAT_APPSECRET", "")
    env_id = os.environ.get("ENV_ID", "cloud1-d4gfqy3l3f4c767e6")

    if not app_secret:
        print("❌ 缺少 WECHAT_APPSECRET 环境变量")
        sys.exit(1)

    print("🔍 查询数据库...")
    client = WechatCloudDBClient(appid, app_secret, env_id)
    token = client.get_access_token()

    # 使用简单的 count 查询测试连接
    count_query = 'db.collection("events").count()'
    result = client._api_call("databasecount", count_query)
    total = result.get("count", 0)
    print(f"✅ 连接成功！集合共有 {total} 条记录\n")

    # 尝试获取前5条记录（使用 get + limit）
    print("📋 尝试获取前 5 条记录...")

    query = 'db.collection("events").limit(5).get()'

    try:
        result = client._api_call("databaseget", query)
        data_list = result.get("data", [])

        print(f"\nAPI 返回的原始 data 字段类型: {type(data_list)}")
        print(f"data 列表长度: {len(data_list)}\n")

        if not data_list:
            print("⚠️ 没有返回任何数据")
            return

        # 尝试解码每条记录
        for i, item in enumerate(data_list):
            print(f"\n{'='*60}")
            print(f"📄 记录 #{i+1}")
            print(f"{'='*60}")

            if isinstance(item, str):
                print(f"类型: 字符串 (base64 编码)")
                print(f"长度: {len(item)} 字符")
                print(f"前100字符: {item[:100]}...")

                try:
                    decoded = base64.b64decode(item).decode('utf-8')
                    parsed = json.loads(decoded)
                    print(f"\n✅ 解码成功！内容:")
                    print(json.dumps(parsed, ensure_ascii=False, indent=2))
                except Exception as e:
                    print(f"\n❌ 解码失败: {e}")

            elif isinstance(item, dict):
                print(f"类型: 字典 (已解析)")
                print(f"\n内容:")
                print(json.dumps(item, ensure_ascii=False, indent=2))
            else:
                print(f"类型: {type(item)}")
                print(f"内容: {item}")

    except Exception as e:
        print(f"❌ 查询失败: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
