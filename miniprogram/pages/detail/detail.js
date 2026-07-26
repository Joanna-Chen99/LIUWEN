// pages/detail/detail.js
const app = getApp();

/**
 * 手动解析 ISO 8601 时间字符串为**秒级**时间戳
 * ⚠️ wx.addPhoneCalendar 要求 startTime/endTime 单位为秒（不是毫秒！）
 * 输入: "2026-07-25T15:00:00+08:00"
 * 输出: 秒级时间戳 (number)
 */
function parseISOToSeconds(isoStr) {
  const m = isoStr.match(
    /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})([+-])(\d{2}):(\d{2})$/
  );
  if (!m) return Math.floor(Date.now() / 1000);

  const [, yr, mo, da, hr, mi, se, tzSign, tzH, tzM] = m;

  // 用 UTC 方法构建毫秒时间戳
  const utcMs = Date.UTC(
    parseInt(yr), parseInt(mo) - 1, parseInt(da),
    parseInt(hr), parseInt(mi), parseInt(se)
  );

  // 时区偏移修正（毫秒）
  const tzOffsetMs = (tzSign === '+' ? -1 : 1) *
    (parseInt(tzH) * 3600000 + parseInt(tzM) * 60000);

  // 返回秒（不是毫秒！）
  return Math.floor((utcMs + tzOffsetMs) / 1000);
}

/**
 * 质量评分系统 v2.0（前端精简版）
 * 🆕 核心改进：角色区分 + 互动质量模型 + 嘉宾保护机制
 * 
 * 不再简单平均所有嘉宾，而是：
 * - 自动识别：主讲人(作者) vs 主持人 vs 对谈嘉宾
 * - 分层加权：主讲人(60%) + 对谈嘉宾(40%)
 * - 互动惩罚：主持人差 → 整体打折
 */
function calculateQualityScore(event) {
  if (!event) return { score: 0, level: '', breakdown: {}, text: '' };

  let hostScore = 6.0;   // 主持人得分
  let guestScore = 6.0;  // 嘉宾得分（v2.0: 分层计算）
  let contentScore = 6.0;// 内容得分
  let venueScore = 6.5;  // 机构得分

  const title = event.title || '';
  const hosts = event.hosts || [];
  const organizer = event.organizer || '';
  const description = event.description || '';
  const category = event.category || [];

  // ===== 1. 主持人评分 =====
  let hostPerson = null;  // 识别出的主持人
  
  for (const h of hosts) {
    if (/主持/.test(h) || /肖瑶|董卿|何炅|汪涵|谢楠/.test(h)) {
      hostPerson = h;
      break;
    }
  }
  
  if (hostPerson) {
    // 在主持人数据库中查找
    if (/肖瑶/.test(hostPerson)) {
      hostScore = 5.5;  // 历史跑题案例
    } else if (/媒体|记者|主播/.test(hostPerson)) {
      hostScore = 5.5;
    } else if (/教授|博士|学者|策展人/.test(hostPerson)) {
      hostScore = 8.5;
    } else if (/作家|诗人|作者/.test(hostPerson)) {
      hostScore = 8.0;
    }
  } else {
    // 未明确标注主持人，基于组合推断
    if (hosts.length >= 2) hostScore = 6.5;
    else hostScore = 5.5;
  }

  // ===== 2. 嘉宾评分 v2.0（角色区分版）=====
  
  // 🆕 步骤A: 角色识别
  let mainSpeaker = null;      // 主讲人（作者/导演/艺术家）
  let dialogueGuests = [];     // 对谈嘉宾
  
  // 📌 已知创作者数据库（与后端 quality_scorer.py 同步）
  const knownCreators = {
    '杨潇': { score: 7.8, reason: '《重走》《可能的世界》作者', bonusIfMain: 0.5 },
    '许知远': { score: 8.5, reason: '理想国创始人', bonusIfMain: 0.3 },
    '刘瑜': { score: 9.0, reason: '清华教授', bonusIfMain: 0.3 },
    '梁文道': { score: 8.2, reason: '文化评论人', bonusIfMain: 0.3 },
    '易立竞': { score: 4.8, reason: '媒体人，非创作者', bonusIfMain: 0 },
    '肖瑶': { score: 4.2, reason: '媒体主持人', bonusIfMain: 0 },
  };
  
  for (const h of hosts) {
    const cleanName = h.replace(/[（(].*?[）)]/g, '').trim();
    
    // 跳过已识别的主持人
    if (h === hostPerson) continue;
    
    // 检查是否为已知创作者
    if (knownCreators[cleanName] || knownCreators[h]) {
      mainSpeaker = h;
      continue;
    }
    
    // 基于头衔判断
    if (/作家|作者|学者|教授|博士|诗人|导演|艺术家|画家/.test(h)) {
      if (!mainSpeaker) mainSpeaker = h;  // 第一个创作者作为主讲人
      else dialogueGuests.push(h);
    } else {
      dialogueGuests.push(h);  // 其余归为对谈嘉宾
    }
  }
  
  // 如果还没找到主讲人，尝试从标题推断
  if (!mainSpeaker && hosts.length > 0) {
    for (const h of hosts) {
      const cleanName = h.replace(/[（(].*?[）)]/g, '').trim();
      if (title.includes(cleanName) || title.includes(h)) {
        mainSpeaker = h;
        // 从对谈列表中移除
        const idx = dialogueGuests.indexOf(h);
        if (idx > -1) dialogueGuests.splice(idx, 1);
        break;
      }
    }
    // 还是找不到，取第一个非主持人
    if (!mainSpeaker && hosts[0] !== hostPerson) {
      mainSpeaker = hosts[0];
      const idx = dialogueGuests.indexOf(mainSpeaker);
      if (idx > -1) dialogueGuests.splice(idx, 1);
    }
  }

  // 🆕 步骤B: 分别评分
  let speakerScore = 6.0;   // 主讲人得分
  let avgGuestScore = null; // 对谈嘉宾平均分
  
  // --- 主讲人评分 ---
  if (mainSpeaker) {
    const cleanName = mainSpeaker.replace(/[（(].*?[）)]/g, '').trim();
    const creatorInfo = knownCreators[cleanName] || knownCreators[mainSpeaker];
    
    if (creatorInfo) {
      speakerScore = creatorInfo.score + creatorInfo.bonusIfMain;
    } else {
      // 基于头衔通用评分
      speakerScore = 6.0;
      if (/作家|作者/.test(mainSpeaker)) speakerScore += 1.5;
      if (/教授|博士|学者/.test(mainSpeaker)) speakerScore += 1.5;
      if (/诗人/.test(mainSpeaker)) speakerScore += 1.2;
      if (/导演|艺术家|画家/.test(mainSpeaker)) speakerScore += 1.3;
      
      // 创作者不扣"媒体人"分（转型创作者保护）
      if (!/作家|作者|学者|教授|诗人|导演|艺术家/.test(mainSpeaker)) {
        if (/媒体人|记者|主播/.test(mainSpeaker)) speakerScore -= 1.2;
      }
    }
  }
  
  // --- 对谈嘉宾评分 ---
  if (dialogueGuests.length > 0) {
    let totalGuestPoints = 0;
    for (const g of dialogueGuests) {
      let gScore = 6.0;
      const gClean = g.replace(/[（(].*?[）)]/g, '').trim();
      const gInfo = knownCreators[gClean] || knownCreators[g];
      
      if (gInfo) {
        gScore = gInfo.score;
      } else {
        if (/作家|作者/.test(g)) gScore += 1.5;
        if (/教授|学者|博士/.test(g)) gScore += 1.5;
        if (/媒体人|记者|主播/.test(g)) gScore -= 1.2;
        if (/网红|博主|KOL/.test(g)) gScore -= 1.5;
      }
      totalGuestPoints += Math.max(0, Math.min(10, gScore));
    }
    avgGuestScore = totalGuestPoints / dialogueGuests.length;
  }
  
  // 🆕 步骤C: 计算加权总分 + 互动惩罚
  let interactionPenalty = 1.0;
  
  if (hostPerson) {
    if (hostScore < 6.0) {
      interactionPenalty = 0.90;  // 重度惩罚
    } else if (hostScore < 7.0) {
      interactionPenalty = 0.92;  // 轻微惩罚
    }
  }
  
  if (avgGuestScore !== null) {
    // 有对谈嘉宾：主讲人60% + 对谈40%，再乘以互动系数
    const rawScore = speakerScore * 0.6 + avgGuestScore * 0.4;
    guestScore = Math.max(0, Math.min(10, rawScore * interactionPenalty));
  } else {
    // 无对谈嘉宾：直接用主讲人分数
    guestScore = Math.max(0, Math.min(10, speakerScore * interactionPenalty));
  }

  // ===== 3. 内容深度评分 =====
  if (description.length > 200) contentScore += 1.0;
  if (description.length < 50) contentScore -= 1.5;

  // 聚焦创作过程的关键词
  const focusKw = ['写作过程', '创作心路', '创作历程', '幕后故事', '文本细读', 
                   '思想脉络', '核心观点', '田野调查', '研究方法', '艺术手法'];
  const focusCount = focusKw.filter(kw => description.includes(kw)).length;
  if (focusCount >= 2) contentScore += 1.5;

  // 空泛词警告
  const vagueKw = ['畅谈', '分享', '交流', '探讨', '聊聊', '回顾', '感悟', 
                   '网络暴力', '媒体生涯', '工作回顾'];
  const vagueCount = vagueKw.filter(kw => description.includes(kw)).length;
  if (vagueCount >= 3) contentScore -= 1.5;

  // 分类加分
  if (category.some(c => /学术讲座|新书首发|文本细读|大师课/.test(c))) contentScore += 0.5;
  if (category.some(c => /签售会|见面会|分享会|沙龙/.test(c))) contentScore -= 0.3;

  contentScore = Math.max(0, Math.min(10, contentScore));

  // ===== 4. 机构口碑评分 =====
  const highQualityVenues = {
    '理想国': 9.5, '三联韬奋书店': 9.0, '三联': 9.0,
    'UCCA': 8.5, '尤伦斯': 8.5,
    '中间剧场': 8.0, '蜂巢剧场': 8.0, '蓬蒿剧场': 7.5, '鼓楼西剧场': 8.0,
    '游吟诗人酒吧': 7.5, 'PAGEONE': 7.5, '建投书局': 8.0, 'SKP RDV': 7.5,
  };
  const variableVenues = {
    '方所': 6.5, '1200bookshop': 6.0, '西西弗': 5.5, '言几又': 5.5, '钟书阁': 6.0,
  };

  for (const [name, score] of Object.entries(highQualityVenues)) {
    if (organizer.includes(name) || name.includes(organizer)) {
      venueScore = score;
      break;
    }
  }
  for (const [name, score] of Object.entries(variableVenues)) {
    if (organizer.includes(name) || name.includes(organizer)) {
      venueScore = score;
      break;
    }
  }
  if (/博物馆|美术馆|图书馆/.test(organizer)) venueScore = 7.5;
  if (/豆瓣|同城/.test(organizer)) venueScore = 5.0;

  // ===== 计算总分 =====
  const totalScore = hostScore * 0.25 + guestScore * 0.30 + contentScore * 0.25 + venueScore * 0.20;
  const roundedScore = Math.round(totalScore * 10) / 10;

  // 等级判定
  let level, text;
  if (roundedScore >= 8.5) { level = 'excellent'; text = '强烈推荐 ⭐'; }
  else if (roundedScore >= 7.0) { level = 'good'; text = '值得参加 ✨'; }
  else if (roundedScore >= 5.5) { level = 'average'; text = '一般般 😐'; }
  else if (roundedScore >= 4.0) { level = 'below_average'; text = '可能踩雷 ⚠️'; }
  else { level = 'poor'; text = '不建议 ❌'; }

  return {
    score: roundedScore,
    level: level,
    text: text,
    breakdown: {
      host: Math.round(hostScore * 10) / 10,
      guest: Math.round(guestScore * 10) / 10,
      content: Math.round(contentScore * 10) / 10,
      venue: Math.round(venueScore * 10) / 10,
    }
  };
}

/**
 * 知识增强系统（前端精简版）
 * 为活动关联经典作品背景知识
 */
function generateKnowledgeCard(event) {
  if (!event) return null;

  const title = event.title || '';
  const description = event.description || '';
  const fullText = `${title} ${description}`;

  // 经典作品数据库（精简版）
  const worksDB = [
    {
      name: '等待戈多',
      author: '萨缪尔·贝克特 (Samuel Beckett)',
      year: 1953,
      genre: '荒诞派戏剧',
      why_it_matters: '贝克特用极简的语言和场景，揭示了现代人的根本困境：我们在等待一个永远不会来的意义。这不是悲观主义，而是一种残酷的诚实。',
      good_questions: [
        '为什么这部1953年的剧作至今仍有震撼力？',
        '"等待"作为人类生存状态意味着什么？',
        '语言在剧中如何失效？这说明了什么？'
      ],
      red_flags: [],
      further_reading: ['《莫洛伊》《马龙之死》（贝克特三部曲）', '阿尔比《动物园的故事》']
    },
    {
      name: '另一个国度',
      author: '杨潇',
      year: 2026,
      genre: '非虚构 / 文化观察',
      why_it_matters: '继《重走》《可能的世界》之后杨潇的最新力作，聚焦德国写作过程中的跨文化思考。',
      good_questions: [
        '为什么选择在德国写这本书？德国的知识分子环境如何影响了写作？',
        '三年走访的具体发现是什么？有哪些颠覆认知的时刻？',
        '本书的核心论点是什么？与《重走》《可能的世界》有何延续和断裂？',
        '写作过程中遇到的最大困难是什么？如何克服？'
      ],
      red_flags: [
        '聊媒体行业经历（除非直接关联书中内容）',
        '聊网络暴力（热点话题但与书无关）',
        '泛泛而谈"文化交流的重要性"'
      ],
      further_reading: ['杨潇《重走》', '杨潇《可能的世界》']
    },
    {
      name: '重走',
      author: '杨潇',
      year: 2021,
      genre: '非虚构 / 旅行文学',
      why_it_matters: '西南联大精神的当代回响。2018年，杨潇徒步1600公里，重走当年西南联大师生从长沙到昆明的湘黔滇旅行团路线。',
      good_questions: [
        '徒步过程中最意外的发现是什么？',
        '80年前的知识分子的道路选择对今天有什么启示？',
        '这本书如何改变了你对中国知识分子的理解？'
      ],
      red_flags: ['过度聊个人经历而非历史人物'],
      further_reading: ['《可能的世界》', '《另一个国度》']
    },
    {
      name: '第二性',
      author: '西蒙娜·德·波伏瓦 (Simone de Beauvoir)',
      year: 1949,
      genre: '女性主义哲学',
      why_it_matters: '"女人不是天生的，而是后天形成的"——这句话改变了半个世纪的性别论述。波伏瓦不是在抱怨男性压迫，而是在进行一场哲学分析。',
      good_questions: [
        '"他者"的概念如何解释今天的性别困境？',
        '存在主义哲学如何影响波伏瓦的女性主义？',
        '这本书在今天是否过时了？还是更加 relevant？'
      ],
      red_flags: [],
      further_reading: ['朱迪斯·巴特勒《性别麻烦》', '萨特《存在与虚无》']
    },
    {
      name: '雷雨',
      author: '曹禺',
      year: 1934,
      genre: '家庭悲剧 / 现实主义戏剧',
      why_it_matters: '中国现代话剧成熟的标志。曹禺23岁写出这部作品，其心理深度至今仍令人震撼。它不是简单的反封建，而是关于人如何在结构性困境中走向自我毁灭。',
      good_questions: [
        '繁漪是中国文学中最复杂的女性形象之一吗？',
        '雷雨象征着什么？不可抗拒的命运还是必然的毁灭？',
        '这部剧在今天看来是否过时？'
      ],
      red_flags: [],
      further_reading: ['曹禺《日出》《原野》', '奥尼尔《进入黑夜的漫长旅程》']
    },
    {
      name: '恋爱的犀牛',
      author: '廖一梅',
      year: 1999,
      genre: '先锋话剧',
      why_it_matters: '中国当代小剧场运动的里程碑。廖一梅用犀牛隐喻爱情中的执念——明知不可能却无法停止。这在消费主义时代显得尤为珍贵且危险。',
      good_questions: [
        '爱情是解放还是毁灭？马路最后的行为如何理解？',
        '理想主义的代价是什么？',
        '这部剧对今天的年轻人还有意义吗？'
      ],
      red_flags: [],
      further_reading: ['廖一梅《柔软》《琥珀》']
    }
  ];

  // 匹配作品
  const matchedWorks = [];
  for (const work of worksDB) {
    if (fullText.includes(work.name)) {
      matchedWorks.push(work);
    }
  }

  if (matchedWorks.length === 0) return null;

  // 合并所有匹配作品的信息
  const card = {
    related_works: matchedWorks.map(w => ({
      name: w.name,
      author: w.author,
      year: w.year,
      genre: w.genre,
      why_it_matters: w.why_it_matters
    })),
    discussion_questions: matchedWorks.flatMap(w => w.good_questions || []),
    red_flags: matchedWorks.flatMap(w => w.red_flags || []),
    furtherReading: [...new Set(matchedWorks.flatMap(w => w.further_reading || []))]
  };

  return card;
}

Page({
  data: {
    event: null,
    isFavorited: false,
    timeRange: '',
    inCalendar: false,
    autoAddCalendar: false,
    hasRegistration: false
  },

  onLoad(options) {
    if (options.id) {
      const event = app.getEventById(options.id);
      if (event) {
        const startTime = new Date(event.time);
        const endTime = new Date(event.end_time);
        const timeRange = `${this.formatDateTime(startTime)} ~ ${this.formatDateTime(endTime)}`;

        const calEvents = wx.getStorageSync('calendar_events') || [];
        const inCalendar = calEvents.some(ce => ce.id === event.id);
        const autoAddCalendar = wx.getStorageSync('auto_add_calendar') || false;
        const hasRegistration = !!(event.registration_url);

        // 📊 计算活动质量评分
        const qualityResult = calculateQualityScore(event);
        
        // 📚 生成知识增强卡片
        const knowledgeCard = generateKnowledgeCard(event);

        this.setData({
          event,
          timeRange,
          isFavorited: app.isFavorite(event.id),
          inCalendar,
          autoAddCalendar,
          hasRegistration,
          // 质量评分
          qualityScore: qualityResult.score,
          qualityScoreLevel: qualityResult.level,
          qualityScoreText: qualityResult.text,
          scoreBreakdown: qualityResult.breakdown,
          showScoreDetail: true,  // 显示分项得分
          // 知识卡片
          knowledgeCard: knowledgeCard,
          discussionQuestions: knowledgeCard ? knowledgeCard.discussionQuestions : [],
          redFlags: knowledgeCard ? knowledgeCard.redFlags : [],
          furtherReading: knowledgeCard ? knowledgeCard.furtherReading : [],
        });

        console.log(`📊 活动评分: ${qualityResult.score}/10 [${qualityResult.text}]`);
        console.log(`   分项: 主持${qualityResult.breakdown.host} | 嘉宾${qualityResult.breakdown.guest} | 内容${qualityResult.breakdown.content} | 场馆${qualityResult.breakdown.venue}`);
        if (knowledgeCard) {
          console.log(`📚 关联作品: ${knowledgeCard.related_works.map(w => w.name).join(', ')}`);
        }

        wx.setNavigationBarTitle({
          title: '城市人文日历'
        });
      }
    }
  },

  formatDateTime(date) {
    const m = date.getMonth() + 1;
    const d = date.getDate();
    const h = date.getHours().toString().padStart(2, '0');
    const min = date.getMinutes().toString().padStart(2, '0');
    const weekdays = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'];
    return `${m}月${d}日 ${weekdays[date.getDay()]} ${h}:${min}`;
  },

  // ======== 日历功能 ========

  addToCalendar() {
    const e = this.data.event;
    if (!e) return;

    // 使用手动解析的**秒级**时间戳（wx.addPhoneCalendar 要求单位为秒）
    const startTs = parseISOToSeconds(e.time);
    const endTs = parseISOToSeconds(e.end_time);

    console.log('Calendar timestamps (seconds):', { startTs, endTs, rawTime: e.time });

    wx.addPhoneCalendar({
      title: `[城市人文日历] ${e.title}`,
      startTime: startTs,
      endTime: endTs,
      location: `${e.location.name} ${e.location.address}`,
      description: `🏛️ ${e.organizer}\n👤 嘉宾：${e.hosts.join('、')}\n💰 ${e.fee}\n\n${e.description}`,
      success: () => {
        this.markInCalendar(e);
        wx.showToast({ title: '✓ 已写入系统日历', icon: 'success' });
      },
      fail: (err) => {
        console.log('addPhoneCalendar fail:', JSON.stringify(err));
        // 最终降级：复制格式化文本
        this.fallbackCopy(e);
      }
    });
  },

  fallbackCopy(e) {
    const start = new Date(e.time);
    const end = new Date(e.end_time);
    const fmt = (d) => `${d.getFullYear()}年${d.getMonth()+1}月${d.getDate()}日 ${d.getHours().toString().padStart(2,'0')}:${d.getMinutes().toString().padStart(2,'0')}`;

    const text =
`【活动提醒】${e.title}

⏰ 时间：${fmt(start)} ~ ${fmt(end).split(' ')[1]}
📍 地点：${e.location.name}
🏠 地址：${e.location.address}
🏛️ 机构：${e.organizer}
👤 嘉宾：${e.hosts.join('、')}
💰 费用：${e.fee}

📝 简介：${e.description}`;

    wx.setClipboardData({
      data: text,
      success: () => {
        wx.showModal({
          title: '活动信息已复制',
          content: '请打开手机「日历」App → 新建日程 → 粘贴以上信息即可。',
          confirmText: '我知道了',
          showCancel: false
        });
      }
    });
  },

  markInCalendar(event) {
    let calEvents = wx.getStorageSync('calendar_events') || [];
    if (!calEvents.some(ce => ce.id === event.id)) {
      calEvents.push({ id: event.id, addedAt: Date.now() });
      wx.setStorageSync('calendar_events', calEvents);
    }
    this.setData({ inCalendar: true });
  },

  removeFromCalendar() {
    const e = this.data.event;
    let calEvents = (wx.getStorageSync('calendar_events') || []).filter(ce => ce.id !== e.id);
    wx.setStorageSync('calendar_events', calEvents);
    this.setData({ inCalendar: false });
    wx.showToast({ title: '已移除标记', icon: 'none' });
  },

  toggleAutoAddCalendar() {
    const newVal = !this.data.autoAddCalendar;
    wx.setStorageSync('auto_add_calendar', newVal);
    this.setData({ autoAddCalendar: newVal });
    wx.showToast({
      title: newVal ? '✓ 已开启自动存日历' : '已关闭',
      icon: 'success'
    });
  },

  // ======== 报名功能 ========

  goToRegister() {
    const url = this.data.event.registration_url;
    if (!url) return;

    // 判断是小程序内页还是外部链接
    if (url.startsWith('/pages/') || url.startsWith('pages/')) {
      wx.navigateTo({ url });
    } else if (url.startsWith('wx')) {
      // 小程序跳转（如其他小程序的报名页面）
      const [_, appId, path] = url.match(/wx\w{16}(.*)/)||[];
      if (appId) {
        wx.navigateToMiniProgram({
          appId,
          path: path || ''
        });
      }
    } else {
      // 外部链接 → 用 web-view 打开
      wx.navigateTo({
        url: `/pages/webview/webview?url=${encodeURIComponent(url)}&title=${encodeURIComponent('活动报名')}`
      });
    }
  },

  copyRegisterLink() {
    const e = this.data.event;
    const url = e.registration_url;
    if (!url) return;

    wx.setClipboardData({
      data: url,
      success: () => {
        wx.showToast({ title: '报名链接已复制', icon: 'success' });
      }
    });
  },

  // ======== 收藏 ========

  toggleFavorite() {
    const e = this.data.event;
    const isFav = app.toggleFavorite(e.id);
    this.setData({ isFavorited: isFav });
    wx.showToast({
      title: isFav ? '已收藏 ★' : '已取消收藏',
      icon: 'success',
      duration: 1000
    });
    if (isFav && this.data.autoAddCalendar && !this.data.inCalendar) {
      setTimeout(() => this.addToCalendar(), 1000);
    }
  },

  // ======== 分享 ========

  onShare() {
    wx.showActionSheet({
      itemList: ['分享给微信好友', '复制活动信息', this.data.hasRegistration ? '复制报名链接' : null].filter(Boolean),
      success: (res) => {
        const e = this.data.event;
        if (res.tapIndex === 1) {
          wx.setClipboardData({
            data: `${e.title}\n时间：${this.data.timeRange}\n地点：${e.location.name}\n${e.location.address}`
          });
        } else if (res.tapIndex === 2 && e.registration_url) {
          this.copyRegisterLink();
        }
      }
    });
  },

  onShareAppMessage() {
    const e = this.data.event;
    return {
      title: e ? `【城市人文日历】${e.title}` : '城市人文日历',
      path: `/pages/detail/detail?id=${e ? e.id : ''}`
    };
  },

  onShareTimeline() {
    const e = this.data.event;
    return {
      title: e ? `📅 ${e.title}` : '城市人文日历 · 北京文艺活动',
      query: e ? `id=${e.id}` : ''
    };
  }
});
