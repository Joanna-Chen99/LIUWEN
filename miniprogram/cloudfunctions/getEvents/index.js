// 云函数: getEvents
// ================
// 功能：从云数据库获取活动列表
// 调用方式：wx.cloud.callFunction({ name: 'getEvents', data: { city, filter } })

const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })

const db = cloud.database()
const _ = db.command
const EVENTS_COLLECTION = 'events'

exports.main = async (event, context) => {
  const { city, filter, organizer, category, page = 1, pageSize = 50 } = event

  console.log('[getEvents] 参数:', { city, filter, organizer, category })

  try {
    // 构建查询条件
    let query = {}

    // 城市筛选
    if (city && city !== '全部' && city !== 'all') {
      query.city = city
    }

    // 机构筛选
    if (organizer && organizer !== '全部' && organizer !== 'all') {
      query.organizer = organizer
    }

    // 分类筛选
    if (category && category !== '全部' && category !== 'all') {
      query.category = _.all([category])
    }

    // ⚠️ 时间筛选暂时注释掉，先确保基础查询能返回数据
    // TODO: 确认链路通畅后恢复时间过滤
    // const now = new Date()
    // if (filter === 'upcoming') { ... }
    // else if (filter === 'weekend') { ... }
    // else if (filter === 'today') { ... }
    // else { query.time = _.gte(now.toISOString()) }

    console.log('[getEvents] 查询条件:', JSON.stringify(query))

    // 执行查询
    const skipCount = (page - 1) * pageSize
    const countResult = await db.collection(EVENTS_COLLECTION).where(query).count()
    const total = countResult.total

    const result = await db.collection(EVENTS_COLLECTION)
      .where(query)
      .orderBy('time', 'asc')
      .skip(skipCount)
      .limit(pageSize)
      .get()

    // 获取所有机构列表（按优先级排序）
    const ORGANIZER_PRIORITY = {
      '理想国': 1,
      '单向空间': 2,
      '三联韬奋书店': 3,
      '方所': 4,
      'UCCA尤伦斯当代艺术中心': 5,
      'UCCA': 5,
      'PAGEONE': 6,
      'SKP RENDEZ-VOUS': 7,
      '建投书局': 8,
      '中信书店': 9,
      '首都图书馆': 10,
      '中华书局': 11,
    };
    const organizersRes = await db.collection(EVENTS_COLLECTION)
      .field({ organizer: true })
      .get()
    const uniqueOrganizers = [...new Set(organizersRes.data.map(e => e.organizer))]
      .sort((a, b) => (ORGANIZER_PRIORITY[a] || 99) - (ORGANIZER_PRIORITY[b] || 99))

    console.log('[getEvents] 返回:', result.data.length, '条, 总计:', total)

    return {
      code: 0,
      data: {
        events: result.data,
        total,
        page,
        pageSize,
        totalPages: Math.ceil(total / pageSize),
        organizers: uniqueOrganizers,
        hasMore: skipCount + result.data.length < total
      },
      message: 'success'
    }
  } catch (err) {
    console.error('[getEvents] 错误:', err)
    return {
      code: -1,
      message: err.message || '获取活动失败',
      data: { events: [], total: 0, organizers: [] }
    }
  }
}
