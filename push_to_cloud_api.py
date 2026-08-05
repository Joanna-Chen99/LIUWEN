#!/usr/bin/env python3
"""
微信云开发数据库 HTTP API 推送工具

通过微信官方 API 直接操作小程序云数据库。
适用于 GitHub Actions 自动化场景。

参考文档:
  https://developers.weixin.qq.com/miniprogram/dev/OpenApiDoc/cloudbase-cloudbaseAccess/cloudbaseAccess.databaseAdd.html

使用方法:
    # 设置环境变量后运行
    export WECHAT_APPID="wx90b81ac1399f0efe"
    export WECHAT_APPSECRET="你的AppSecret"
    export ENV_ID="cloud1-d4gfqy3l3f4c767e6"
    python push_to_cloud_api.py data/cloud_import_v2.json --clear
"""

import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests


# ====== 垃圾数据识别规则 ======
SPAM_TITLE_KEYWORDS = [
    'demo', 'test', '测试', '示例', 'sample', '若曯',
    '凡人电影',  # 低质量重复内容
    '贤Movie',  # 非文化活动
    '中国影视创意联',  # 不明来源
    '逆水行舟',  # 无意义标题
]

# 最低标题长度（低于此值视为垃圾）
MIN_VALID_TITLE_LENGTH = 3

# 非文化活动关键词（这些不是我们要的文化活动）
NON_CULTURAL_KEYWORDS = [
    '观影团', '电影票', '优惠券', '团购', '促销',
]


class WechatCloudDBClient:
    """微信云开发数据库客户端"""

    BASE_URL = "https://api.weixin.qq.com"
    
    def __init__(self, appid: str, app_secret: str, env_id: str):
        self.appid = appid
        self.app_secret = app_secret
        self.env_id = env_id
        self._access_token: Optional[str] = None

    def get_access_token(self) -> str:
        """获取 access_token（带缓存）"""
        if self._access_token:
            return self._access_token

        url = f"{self.BASE_URL}/cgi-bin/token"
        params = {
            "grant_type": "client_credential",
            "appid": self.appid,
            "secret": self.app_secret,
        }

        print(f"🔑 获取 access_token...")
        response = requests.get(url, params=params, timeout=30)
        result = response.json()

        if "access_token" not in result:
            raise Exception(f"获取 access_token 失败: {result.get('errmsg', result)}")

        self._access_token = result["access_token"]
        expires_in = result.get("expires_in", 7200)
        print(f"   ✅ 获取成功 (有效期 {expires_in} 秒)")
        
        return self._access_token

    def _api_call(self, action: str, query: str) -> Dict:
        """调用云开发数据库 API"""
        token = self.get_access_token()
        url = f"{self.BASE_URL}/tcb/{action}?access_token={token}"

        data = {
            "env": self.env_id,
            "query": query,
        }

        response = requests.post(url, json=data, timeout=30)
        result = response.json()

        if result.get("errcode", 0) != 0:
            raise Exception(f"API 错误 [{result.get('errcode')}]: {result.get('errmsg', '未知错误')}")

        return result

    def _clean_record(self, record: Dict) -> Dict:
        """
        清洗记录中的特殊字符，避免云数据库查询语法错误

        问题字符：
        - 中文引号 "" '' (U+201C/U+201D/U+2018/U+2019) → 替换为英文引号或删除
        - 其他可能导致查询解析问题的字符
        """
        cleaned = {}

        # 特殊字符替换映射
        # ⚠️ 关键：所有引号类字符（含 ASCII 双引号）必须替换为单引号/方括号
        #    因为 JSON 字符串用双引号包裹，双引号在 JS eval 时（即使转义为 \"）
        #    仍可能被错误解析为字符串结束符，导致后续中文泄露到代码层报错
        #    实测：ASCII 双引号 " (U+0022) 会导致 SyntaxError: Unexpected token 'identifier'
        CHAR_MAP = {
            '"': "'",        # ASCII双引号 → 单引号（关键修复！）
            '\u201c': "'",   # " (左双引号) → 单引号（安全）
            '\u201d': "'",   # " (右双引号) → 单引号（安全）
            '\u2018': "'",   # ' (左单引号) → 单引号（安全）
            '\u2019': "'",   # ' (右单引号) → 单引号（安全）
            '\u300c': "[",   # 「 (左白括号) → 方括号
            '\u300d': "]",   # 」 (右白括号) → 方括号
            '\u2014': "--",  # — (破折号)
            '\u2013': "-",   # – (短破折号)
            '\u2026': "...",  # … (省略号)
            '\u3000': " ",    # （全角空格）
        }

        for key, value in record.items():
            if isinstance(value, str):
                # 逐个替换特殊字符
                for old, new in CHAR_MAP.items():
                    value = value.replace(old, new)
                cleaned[key] = value
            elif isinstance(value, list):
                # 递归处理列表中的字符串
                cleaned[key] = [
                    self._clean_string_item(item, CHAR_MAP) if isinstance(item, str) else item
                    for item in value
                ]
            elif isinstance(value, dict):
                # 递归处理字典
                cleaned[key] = self._clean_record(value)
            else:
                cleaned[key] = value

        return cleaned

    def _clean_string_item(self, s: str, char_map: dict) -> str:
        """清洗单个字符串"""
        for old, new in char_map.items():
            s = s.replace(old, new)
        return s

    def create_collection(self, collection_name: str) -> bool:
        """创建集合（如果不存在）"""
        print(f"📁 创建集合 '{collection_name}'...")
        
        try:
            # 使用 databaseAddCollection 接口
            url = f"{self.BASE_URL}/tcb/databaseaddcollection?access_token={self.get_access_token()}"
            
            data = {
                "env": self.env_id,
                "collection_name": collection_name,
            }
            
            response = requests.post(url, json=data, timeout=30)
            result = response.json()
            
            if result.get("errcode", 0) == 0 or "already exist" in str(result.get("errmsg", "")).lower():
                print(f"   ✅ 集合就绪")
                return True
            else:
                print(f"   ⚠️ {result}")
                return False
                
        except Exception as e:
            print(f"   ⚠️ 创建失败: {e}")
            return False

    def delete_all(self, collection_name: str) -> int:
        """删除集合中的所有记录"""
        print(f"\n🗑️  清空集合 '{collection_name}'...")

        # 先查询总数
        count_query = 'db.collection("' + collection_name + '").count()'
        try:
            count_result = self._api_call("databasecount", count_query)
        except Exception as e:
            if "not exist" in str(e).lower() or "ResourceNotFound" in str(e):
                print(f"   集合不存在，无需清空")
                return 0
            raise e

        total = count_result.get("count", 0)

        if total == 0:
            print(f"   集合为空")
            return 0

        print(f"   共 {total} 条记录待删除")

        # 分批删除（每次最多删除 20 条）
        deleted = 0
        batch_size = 20

        while deleted < total:
            # 🔧 修复：使用 _id 存在性作为 where 条件（微信要求非空条件）
            # HTTP API 使用 MongoDB 操作符风格：$exists
            delete_query = (
                'db.collection("' + collection_name + '")'
                ".where({_id: {$exists: true}})"
                ".limit(" + str(batch_size) + ")"
                ".remove()"
            )

            try:
                del_result = self._api_call("databasedelete", delete_query)
                deleted_count = del_result.get("deleted", 0)
                deleted += deleted_count
                
                if deleted % 100 == 0 or deleted >= total:
                    print(f"   已删除: {deleted}/{total}")
                
                if deleted_count == 0 and deleted < total:
                    print(f"   ⚠️ 删除停滞于 {deleted}/{total}，可能存在权限问题")
                    break
                    
            except Exception as e:
                print(f"   ⚠️ 删除出错: {e}")
                break

        print(f"✅ 清空完成，共删除 {deleted} 条记录")
        return deleted

    def add_many(self, collection_name: str, records: List[Dict]) -> int:
        """批量添加记录"""
        print(f"\n📥 写入 {len(records)} 条记录到 '{collection_name}'...")

        success_count = 0
        errors = []

        for i, record in enumerate(records, 1):
            try:
                # 🔧 关键修复：清洗特殊字符，避免查询语法错误
                cleaned_record = self._clean_record(record)

                # 构建添加语句
                # 使用 ensure_ascii=True 避免中文字符导致查询语法错误
                data_json = json.dumps(cleaned_record, ensure_ascii=True)

                # 处理 _id 字段：如果有自定义 id，用 set；否则用 add
                if "_id" in record:
                    add_query = (
                        'db.collection("' + collection_name + '")'
                        '.doc("' + str(record['_id']) + '")'
                        ".set({data: " + data_json + "})"
                    )
                else:
                    add_query = (
                        'db.collection("' + collection_name + '")'
                        ".add({data: " + data_json + "})"
                    )

                result = self._api_call("databaseadd", add_query)
                success_count += 1

                # 每5条或最后一批打印进度
                if i % 5 == 0 or i == len(records):
                    print(f"   进度: {i}/{len(records)} ✅")

            except Exception as e:
                errors.append((i, str(e), record.get("title", "未知")[:30]))
                if len(errors) <= 3:
                    print(f"   ❌ 第{i}条失败: {e}")

        print(f"\n{'='*50}")
        print(f"写入结果: 成功 {success_count}/{len(records)} 条")
        
        if errors:
            print(f"\n⚠️ 失败详情 ({len(errors)} 条):")
            for idx, err, title in errors[:10]:
                print(f"   • [{idx}] {title}: {err}")
            if len(errors) > 10:
                print(f"   ... 还有 {len(errors)-10} 条错误")

        return success_count

    def get_count(self, collection_name: str) -> int:
        """获取集合记录数"""
        try:
            query = 'db.collection("' + collection_name + '").count()'
            result = self._api_call("databasecount", query)
            return result.get("count", 0)
        except Exception as e:
            print(f"查询数量失败: {e}")
            return -1

    def query_all(self, collection_name: str, limit: int = 100) -> List[Dict]:
        """查询集合中的所有记录"""
        print(f"📋 查询集合 '{collection_name}'...")

        all_records = []
        skip = 0

        while True:
            query = (
                'db.collection("' + collection_name + '")'
                f".skip({skip})"
                f".limit({limit})"
                ".get()"
            )

            try:
                result = self._api_call("databaseget", query)
                data_list = result.get("data", [])

                if not data_list:
                    break

                # 解码 base64 数据
                import base64
                for item in data_list:
                    if isinstance(item, str):
                        try:
                            decoded = json.loads(base64.b64decode(item).decode('utf-8'))
                            all_records.append(decoded)
                        except:
                            pass
                    elif isinstance(item, dict):
                        all_records.append(item)

                skip += limit

                if len(data_list) < limit:
                    break

            except Exception as e:
                print(f"   ⚠️ 查询出错: {e}")
                break

        print(f"   共查询到 {len(all_records)} 条记录")
        return all_records

    def delete_by_id(self, collection_name: str, doc_id: str) -> bool:
        """根据 _id 删除单条记录"""
        delete_query = (
            'db.collection("' + collection_name + '")'
            '.doc("' + doc_id + '")'
            '.remove()'
        )

        try:
            result = self._api_call("databasedelete", delete_query)
            deleted = result.get("deleted", 0)
            return deleted > 0
        except Exception as e:
            print(f"   ❌ 删除失败 (id={doc_id}): {e}")
            return False

    def is_spam_record(self, record: Dict) -> tuple:
        """
        判断是否为垃圾数据

        Returns:
            (is_spam: bool, reason: str)
        """
        title = record.get('title', '')
        organizer = record.get('organizer', '')

        # 规则1：黑名单关键词检测
        title_lower = title.lower().strip()
        for keyword in SPAM_TITLE_KEYWORDS:
            if keyword in title_lower:
                return True, f"包含垃圾关键词: '{keyword}'"

        # 规则2：标题过短（无意义）
        clean_title = re.sub(r'[\s\W_]+', '', title)
        if len(clean_title) < MIN_VALID_TITLE_LENGTH:
            return True, f"标题过短 ({len(clean_title)}字符)"

        # 规则3：纯 emoji 或无实质内容
        has_chinese = any('\u4e00' <= c <= '\u9fff' for c in clean_title)
        has_english = any('a' <= c <= 'z' or 'A' <= c <= 'Z' for c in clean_title)
        if not has_chinese and not has_english and len(clean_title) > 0:
            return True, "标题无实质内容"

        # 规则4：非文化活动
        combined = f"{title} {organizer}"
        for keyword in NON_CULTURAL_KEYWORDS:
            if keyword in combined:
                return True, f"非文化活动: '{keyword}'"

        return False, ""

    def delete_spam_records(self, collection_name: str, dry_run: bool = False) -> Dict:
        """
        自动清理垃圾数据（使用 where 条件批量删除）

        Args:
            collection_name: 集合名称
            dry_run: 是否试运行（只扫描不删除）

        Returns:
            清理结果统计
        """
        print("\n" + "=" * 60)
        print(f"🧹 自动清理垃圾数据 ({'预览模式' if dry_run else '执行模式'})")
        print("=" * 60)

        # 获取当前总数
        total_count = self.get_count(collection_name)
        if total_count <= 0:
            print("\n✅ 集合为空或无法读取，无需清理")
            return {"total": 0, "spam_count": 0, "deleted": 0, "kept": total_count}

        print(f"\n   📊 当前集合共有 {total_count} 条记录")

        # 定义垃圾数据的删除规则（使用正则表达式）
        # 注意：使用宽松匹配，因为无法查询确认确切格式
        spam_rules = [
            {
                "name": "黑名单关键词 (demo/test/若曯/凡人等)",
                # 匹配包含这些关键词的标题
                "where": {
                    "$or": [
                        {"title": {"$regex": "(demo|test|测试|示例|sample)", "$options": "i"}},
                        {"title": {"$regex": "(若曯)", "$options": "i"}},
                        {"title": {"$regex": "(凡人.*电影|凡人电影)", "$options": "i"}},
                        {"title": {"$regex": "(贤Movie|贤.*Movie)", "$options": "i"}},
                        {"title": {"$regex": "(中国影视创意联)", "$options": "i"}},
                        {"title": {"$regex": "(逆水行舟)", "$options": "i"}},
                    ]
                }
            },
            {
                "name": "非文化活动 (观影团/优惠券/团购)",
                # 匹配非文化类活动
                "where": {
                    "$or": [
                        {"title": {"$regex": "(观影团|电影票|优惠券|团购|促销)", "$options": "i"}},
                        {"organizer": {"$regex": "(观影团|电影票)", "$options": "i"}},
                    ]
                }
            },
            {
                "name": "豆瓣同城低质量数据",
                # 来源是豆瓣同城且标题过短或无意义的
                "where": {
                    "$and": [
                        {"source": {"$regex": "(豆瓣|douban)", "$options": "i"}},
                        {"$or": [
                            {"title": {"$regex": "^.{0,3}$"}},  # 标题长度<=3
                            {"title": {"$regex": "^[^\\u4e00-\\u9fff\\w]{2,}$"}},  # 非中文非英文>=2字符
                        ]}
                    ]
                }
            },
        ]

        total_deleted = 0
        deleted_details = []

        for rule in spam_rules:
            rule_name = rule["name"]
            where_clause = json.dumps(rule["where"], ensure_ascii=False)

            print(f"\n   🔍 检查规则: {rule_name}")

            if dry_run:
                print(f"      [预览] where 条件: {where_clause[:80]}...")
                # 试运行模式下模拟删除
                try:
                    count_query = (
                        'db.collection("' + collection_name + '")'
                        f".where({where_clause})"
                        ".count()"
                    )
                    result = self._api_call("databasecount", count_query)
                    match_count = result.get("count", 0)
                    print(f"      [预览] 匹配 {match_count} 条记录")
                    total_deleted += match_count
                    deleted_details.append({"rule": rule_name, "count": match_count})
                except Exception as e:
                    print(f"      ⚠️ 预览失败: {e}")
            else:
                # 实际执行删除
                try:
                    delete_query = (
                        'db.collection("' + collection_name + '")'
                        f".where({where_clause})"
                        ".remove()"
                    )

                    result = self._api_call("databasedelete", delete_query)
                    deleted_count = result.get("deleted", 0)

                    total_deleted += deleted_count
                    deleted_details.append({"rule": rule_name, "count": deleted_count})

                    if deleted_count > 0:
                        print(f"      ✅ 已删除 {deleted_count} 条记录")
                    else:
                        print(f"      ℹ️ 无匹配记录")

                except Exception as e:
                    print(f"      ❌ 删除失败: {e}")
                    deleted_details.append({"rule": rule_name, "error": str(e)})

        # 输出最终统计
        final_count = self.get_count(collection_name)

        print(f"\n{'='*60}")
        print(f"🧹 清理完成！")
        print(f"   总删除: {total_deleted} 条")
        print(f"   保留: {final_count} 条 (原来 {total_count} 条)")
        print(f"{'='*60}")

        return {
            "total": total_count,
            "deleted": total_deleted,
            "kept": final_count,
            "details": deleted_details,
            "dry_run": dry_run,
        }


def load_events_jsonl(file_path: str) -> List[Dict]:
    """加载 JSON Lines 格式的活动文件"""
    path = Path(file_path)
    if not path.exists():
        print(f"❌ 文件不存在: {path}")
        sys.exit(1)

    events = []
    with open(path, "r", encoding="utf-8") as f:
        for line_num, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
                events.append(event)
            except json.JSONDecodeError as e:
                print(f"⚠️ 第{line_num}行解析失败: {e}")

    print(f"📄 已加载 {len(events)} 条活动 (来自 {path.name})")
    return events


def main():
    """主函数"""
    import argparse

    parser = argparse.ArgumentParser(description="推送活动数据到微信云开发数据库")
    parser.add_argument("--file", "-f", default="data/cloud_import_v2.json", help="活动数据文件路径")
    parser.add_argument("--collection", "-c", default="events", help="目标集合名称")
    parser.add_argument("--clear", action="store_true", help="先清空目标集合再写入")
    parser.add_argument("--dry-run", action="store_true", help="试运行模式")
    args = parser.parse_args()

    # 从环境变量读取配置
    appid = os.environ.get("WECHAT_APPID", "wx90b81ac1399f0efe")
    app_secret = os.environ.get("WECHAT_APPSECRET", "")
    env_id = os.environ.get("ENV_ID", "cloud1-d4gfqy3l3f4c767e6")

    if not app_secret:
        print("=" * 60)
        print("❌ 缺少 WECHAT_APPSECRET 环境变量!")
        print("=" * 60)
        print()
        print("你需要获取小程序的 AppSecret:")
        print()
        print("  1. 登录 mp.weixin.qq.com")
        print("  2. 左侧菜单 → 开发 → 开发管理 → 开发设置")
        print("  3. 找到「AppSecret」→ 点击「重置」或「生成」")
        print("  4. 复制 AppSecret 到环境变量:")
        print()
        print("     export WECHAT_APPSECRET=\"你的AppSecret\"")
        print()
        sys.exit(1)

    print("=" * 60)
    print("🚀 微信云开发数据库推送工具 (v2)")
    print("=" * 60)
    print(f"   小程序 AppID: {appid}")
    print(f"   环境 ID: {env_id}")
    print(f"   目标集合: {args.collection}")
    print(f"   数据文件: {args.file}")
    print(f"   试运行: {'是' if args.dry_run else '否'}")
    print("=" * 60)

    # 加载数据
    events = load_events_jsonl(args.file)

    if not events:
        print("\n❌ 没有可用的活动数据")
        sys.exit(1)

    # 数据验证
    print("\n📊 数据验证...")
    required_fields = ["id", "title", "time"]
    valid_events = []
    
    for event in events:
        missing = [f for f in required_fields if f not in event or not event[f]]
        if missing:
            print(f"   ⚠️ 字段缺失 [{', '.join(missing)}]: {event.get('title', '未知')[:30]}")
        else:
            valid_events.append(event)

    print(f"   有效: {len(valid_events)}, 无效: {len(events) - len(valid_events)}")

    if args.dry_run:
        print("\n" + "=" * 60)
        print("🔍 试运行模式 — 不会实际修改数据库")
        print("=" * 60)
        print(f"\n将执行的操作:")
        if args.clear:
            print(f"   1. 清空集合 '{args.collection}'")
        print(f"   2. 写入 {len(valid_events)} 条活动记录")
        print("\n✅ 试运行完成，数据格式正确！")
        return

    # 实际推送
    client = WechatCloudDBClient(appid, app_secret, env_id)

    # 确保集合存在（自动创建）
    client.create_collection(args.collection)

    # 可选清空
    if args.clear:
        client.delete_all(args.collection)

    # 写入数据
    client.add_many(args.collection, valid_events)

    # 验证
    print()
    final_count = client.get_count(args.collection)
    print(f"\n🎉 推送完成！集合 '{args.collection}' 当前共有 {final_count} 条记录")


if __name__ == "__main__":
    main()
