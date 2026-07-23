# 城市人文日历 — Phase 2 部署指南

## 📋 概述

Phase 2 实现了**自动化数据抓取 + 云端存储 + 小程序实时展示**的完整链路。

```
爬虫 (GitHub Actions) → 云数据库 (微信云开发) → 小程序 (用户)
     ↑ 自动运行              ↑ 存储                 ↑ 展示
   每周四/周日 10:00      events 集合           三级数据加载
```

---

## 🔧 第一步：开通微信云开发

### 1.1 在开发者工具中创建云环境

1. 打开**微信开发者工具**
2. 打开你的小程序项目（`miniprogram/` 目录）
3. 点击顶部菜单栏的 **「云开发」** 按钮
4. 如果是首次使用：
   - 选择「新建环境」
   - 环境名称：`city-humanities-prod`（或你喜欢的名字）
   - 点击「确定」创建
5. 创建成功后，你会看到一个类似 `cloud1-xxx` 的**环境 ID**

### 1.2 记录环境 ID

将你的环境 ID 填入以下位置：

**文件**: `miniprogram/app.js`

```javascript
wx.cloud.init({
  env: '100050944469',  // ⚠️ 替换这里！例如: cloud1-3g8x9xxx
  traceUser: true,
});
```

### 1.3 创建数据库集合

1. 打开 [微信云开发控制台](https://console.cloud.weixin.qq.com/)
2. 左侧菜单 → **数据库**
3. 点击 **「+」添加集合**
4. 集合名称填：`events`
5. 权限设置：选择 **「所有用户可读，仅管理员可写」**

### 1.4 配置环境变量（可选但推荐）

在云开发控制台 → 云函数 → fetchEvents → **环境变量** 中添加：

| 变量名            | 值                      | 说明       |
| -------------- | ---------------------- | -------- |
| `ADMIN_SECRET` | `city-humanities-2026` | 推送数据时的密钥 |

> ⚠️ 这个值必须与 `fetchEvents/index.js` 和 `push_to_cloud.py` 中的一致。

---

## 🚀 第二步：上传云函数

### 2.1 上传 getEvents

1. 在微信开发者工具左侧文件树中，找到 `cloudfunctions/getEvents/`
2. **右键** → **「上传并部署：云端安装依赖」**
3. 等待上传完成（约 30 秒）

### 2.2 上传 fetchEvents

1. 找到 `cloudfunctions/fetchEvents/`
2. **右键** → **「上传并部署：云端安装依赖」**
3. 等待上传完成

### 2.3 开启 HTTP 触发方式（用于 GitHub Actions 推送）

1. 云开发控制台 → 云函数 → **fetchEvents**
2. 点击 **「触发方式」** 标签
3. 点击 **「编辑」**
4. 开启 **「HTTP 触发」**
5. 复制生成的 **URL**（格式如：`https://xxx.ap-shanghai.app.tcloudbase.com/fetchEvents`）

> 🔑 **保存这个 URL**，下一步要用到！

---

## 🔗 第三步：配置 GitHub Secrets

### 3.1 进入仓库设置

1. 打开你的 GitHub 仓库页面
2. 点击 **Settings** → **Secrets and variables** → **Actions**
3. 点击 **「New repository secret」**

### 3.2 添加以下密钥

#### Secret 1: FETCH_EVENTS_URL

- Name: `FETCH_EVENTS_URL`
- Value: 第二步 2.3 中复制的 HTTP 触发 URL

#### Secret 2: ADMIN_SECRET

- Name: `ADMIN_SECRET`
- Value: `city-humanities-2026`
- （与 fetchEvents 云函数中的 ADMIN_SECRET 一致）

---

## ▶️ 第四步：测试完整流程

### 4.1 本地测试爬虫

```bash
cd /path/to/your/project

# 安装依赖
pip install requests beautifulsoup4 lxml

# 试运行爬虫（不保存）
python scraper/run.py --source douban --dry-run

# 正式运行（保存到 data/events.json）
python scraper/run.py --source douban
```

### 4.2 手动触发 GitHub Actions

1. 代码推送到 GitHub 后，进入 **Actions** 页面
2. 找到 **「📅 自动抓取活动数据」** 工作流
3. 点击 **「Run workflow」**
4. Source 选 `all`，取消勾选 dry_run
5. 点击 **「Run workflow」**
6. 等待运行完成（约 2-3 分钟）
7. 查看 **运行日志** 确认是否成功

### 4.3 测试小程序

1. 微信开发者工具中 **编译** 项目
2. 观察控制台日志：
   - ✅ 看到 `✅ 云开发初始化成功`
   - ✅ 看到 `☁️ 云端响应:` + 数据
   - ✅ 首页显示 **☁️ 云端实时** 状态标签
3. 下拉刷新测试重新拉取
4. 切换城市测试筛选功能

---

## 📊 第五步：验证数据流

### 数据流检查清单

| 步骤   | 操作                                  | 预期结果          |
| ---- | ----------------------------------- | ------------- |
| 爬虫   | `python scraper/run.py --dry-run`   | 控制台输出活动数量     |
| JSON | `data/events.json` 存在且非空            | 有标准格式的活动数组    |
| 推送   | `python push_to_cloud.py --dry-run` | 显示 Payload 预览 |
| 云数据库 | 控制台 → 数据库 → events 集合               | 能看到写入的数据      |
| 云函数  | 控制台 → 云函数 → getEvents → 测试          | 返回活动列表        |
| 小程序  | 开发者工具预览                             | 显示真实活动数据      |
| 定时任务 | Actions 页面查看历史运行                    | 每周四/周日自动执行    |

---

## ❓ 常见问题

### Q1: 小程序显示「内置数据」而不是云端数据？

**可能原因**：

- 云环境 ID 未正确填写
- 云函数未上传/部署失败
- 网络问题导致云调用失败

**排查方法**：

1. 检查 `app.js` 中的 `env` 是否正确
2. 开发者工具控制台是否有红色错误
3. 尝试在云开发控制台手动测试 getEvents 函数

### Q2: GitHub Actions 推送失败？

**可能原因**：

- `FETCH_EVENTS_URL` 未配置或错误
- `ADMIN_SECRET` 不匹配
- 云函数 HTTP 触发未开启

**排查方法**：

1. 查看 Actions 运行日志中的具体错误信息
2. 用 curl 手动测试推送 URL 是否可达
3. 确认 Secret 值完全一致（注意空格和大小写）

### Q3: 爬虫抓取不到数据？

**可能原因**：

- 目标网站改版，HTML 结构变化
- IP 被临时限制（频率过高）
- 网站本身不可用

**解决方法**：

1. 运行时加 `-v` 参数看详细日志
2. 单独测试某个数据源：`python scraper/run.py --source douban`
3. 如需更新解析逻辑，修改 `scraper/sources/` 对应文件

### Q4: 如何增加新的数据源？

1. 在 `scraper/sources/` 目录下创建新文件（如 `new_source.py`）
2. 参考现有源的结构实现 `fetch_xxx_events()` 函数
3. 在 `scraper/run.py` 中注册新数据源
4. 提交代码后 GitHub Actions 会自动包含新源

---

## 📈 后续优化方向

### 已完成 ✅

- [x] 豆瓣同城 HTML 爬虫（89 条/次）
- [x] 多城市支持（北京/上海/广州/杭州/成都）
- [x] 云函数 API（getEvents / fetchEvents）
- [x] 三级数据加载策略（云端→缓存→兜底）
- [x] GitHub Actions 自动化（每周四、周日）
- [x] 加载骨架屏和数据来源标识

### 可选优化 🔄

- [ ] 接入更多数据源（elvita威's 公众号、机构官网）
- [ ] 活动详情页增强（图片、地图导航）
- [ ] 用户订阅提醒（活动开始前推送通知）
- [ ] 数据质量评分系统（多源交叉验证）
- [ ] 用户反馈纠错功能

---

## 📞 技术支持

遇到问题请按以下顺序排查：

1. 查看本文档的「常见问题」部分
2. 检查各步骤的控制台/日志输出
3. 在 GitHub Issues 中搜索是否有类似问题
4. 创建新 Issue 并附上完整的错误日志

---

*最后更新: 2026-07-22*
