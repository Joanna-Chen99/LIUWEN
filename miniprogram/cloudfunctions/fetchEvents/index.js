// 云函数: fetchEvents
// ==================
// 功能：接收爬虫抓取的活动数据，写入云数据库（支持增量更新）
// 调用方式：
//   - GitHub Actions: POST 请求，body 中包含 events 数组
//   - 管理后台: wx.cloud.callFunction({ name: 'fetchEvents', data: { events, secret } })
//
// 安全说明：
//   - 需要 adminSecret 验证才能写入
//   - secret 在云开发环境变量中配置 (ADMIN_SECRET)

const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })

const db = cloud.database()
const EVENTS_COLLECTION = 'events'
const ADMIN_SECRET = process.env.ADMIN_SECRET || 'city-humanities-2026'

exports.main = async (event, context) => {
  console.log('[fetchEvents] 收到请求, event keys:', Object.keys(event))

  // ====== 安全验证 ======
  const secret = event.secret || event.admin_secret
  if (secret !== ADMIN_SECRET) {
    // 也支持 HTTP 触发时的 header 验证
    const httpInfo = event.httpInfo || {}
    if ((httpInfo.headers || {})['x-admin-secret'] !== ADMIN_SECRET) {
      console.warn('[fetchEvents] ❌ 密钥验证失败')
      return { code: 403, message: '未授权：密钥无效' }
    }
  }

  const events = event.events || event.data
  if (!Array.isArray(events) || events.length === 0) {
    return { code: 400, message: '参数错误：events 必须是非空数组' }
  }

  console.log(`[fetchEvents] 接收到 ${events.length} 条活动数据`)

  try {
    let added = 0
    let updated = 0
    let skipped = 0
    const errors = []

    // 批量处理（每次最多 20 条，云数据库限制）
    const BATCH_SIZE = 20
    for (let i = 0; i < events.length; i += BATCH_SIZE) {
      const batch = events.slice(i, i + BATCH_SIZE)

      const promises = batch.map(async (eventData) => {
        try {
          // 标准化数据字段
          const doc = normalizeEvent(eventData)

          // 检查是否已存在（按 source_id 去重）
          const existingQuery = await db.collection(EVENTS_COLLECTION)
            .where({ id: doc.id })
            .limit(1)
            .get()

          if (existingQuery.data.length > 0) {
            // 已存在 → 更新
            await db.collection(EVENTS_COLLECTION).doc(existingQuery.data[0]._id).update({
              data: doc
            })
            updated++
          } else {
            // 不存在 → 新增
            await db.collection(EVENTS_COLLECTION).add({ data: doc })
            added++
          }
        } catch (err) {
          errors.push({
            id: eventData.id || eventData.title || 'unknown',
            error: err.message
          })
        }
      })

      await Promise.all(promises)
    }

    console.log(`[fetchEvents] ✅ 完成: +${added} 更新:${updated} 跳过:${skipped}`)

    // 清理超过 90 天的已结束活动
    try {
      const cutoffDate = new Date()
      cutoffDate.setDate(cutoffDate.getDate() - 90)
      const delResult = await db.collection(EVENTS_COLLECTION)
        .where({
          time: _.command.lt(cutoffDate.toISOString())
        })
        .remove()
      console.log(`[fetchEvents] 🧹 清理了 ${delResult.stats.removed} 条过期活动`)
    } catch (e) {
      console.warn('[fetchEvents] 清理过期活动失败:', e.message)
    }

    return {
      code: 0,
      data: {
        totalReceived: events.length,
        added,
        updated,
        skipped,
        errors: errors.length,
        errorDetails: errors.slice(0, 10)  // 最多返回前10条错误
      },
      message: `成功导入 ${added} 条，更新 ${updated} 条`
    }
  } catch (err) {
    console.error('[fetchEvents] 致命错误:', err)
    return {
      code: -1,
      message: err.message || '服务器内部错误'
    }
  }
}

/**
 * 标准化活动数据格式
 * 确保写入数据库的字段与小程序前端期望的一致
 */
function normalizeEvent(raw) {
  return {
    id: raw.id || `evt-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    title: raw.title || '未知活动',
    time: raw.time || new Date().toISOString(),
    end_time: raw.end_time || raw.time || new Date().toISOString(),
    location: raw.location || { name: '待定', address: '' },
    hosts: raw.hosts || [],
    organizer: raw.organizer || '其他',
    category: raw.category || ['其他'],
    tags: raw.tags || [],
    description: raw.description || '',
    fee: raw.fee || '待定',
    city: raw.city || '北京',
    registration_url: raw.registration_url || '',
    // 元数据（不暴露给前端）
    source: raw._meta?.source || raw.source || 'unknown',
    source_id: raw._meta?.source_id || raw.source_id || '',
    scraped_at: raw._meta?.scraped_at || new Date().toISOString(),
    status: raw._meta?.status || computeStatus(raw.time),
    created_at: db.serverDate(),
    updated_at: db.serverDate()
  }
}

function computeStatus(timeStr) {
  try {
    const t = new Date(timeStr)
    const now = new Date()
    if (t < now) return 'ended'
    const diffDays = Math.ceil((t - now) / (1000 * 60 * 60 * 24))
    if (diffDays <= 3) return 'upcoming'
    return 'future'
  } catch {
    return 'unknown'
  }
}
