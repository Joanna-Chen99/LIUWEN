// app.js — 城市人文日历（Phase 2: 云开发版 · 精品文化机构版）
// =====================================================
// 数据加载策略（三级）：
//   Level 1: 云端实时数据（wx.cloud.callFunction → getEvents）
//   Level 2: 本地缓存（上次成功请求的数据，存 Storage）
//   Level 3: 内联兜底数据（确保无网络也能展示）
//
// 机构优先级：理想国 > 单向空间 > 方所 > UCCA > PAGEONE
//              > SKP RENDEZ-VOUS > 三联韬奋 > 建投书局
//              > 中信书店 > 首都图书馆 > 中华书局

App({
  globalData: {
    events: [],
    favorites: [],
    // ⭐ 机构列表（按用户指定优先级排序）
    organizers: [
      "理想国",
      "单向空间",
      "方所",
      "UCCA尤伦斯当代艺术中心",
      "PAGEONE",
      "SKP RENDEZ-VOUS",
      "三联韬奋书店",
      "建投书局",
      "中信书店",
      "首都图书馆",
      "中华书局"
    ],
    cities: [
      { code: 'beijing', name: '北京', active: true },
      { code: 'changsha', name: '长沙', active: false },
      { code: 'wuhan', name: '武汉', active: false },
      { code: 'kunming', name: '昆明', active: false },
      { code: 'hangzhou', name: '杭州', active: false },
      { code: 'shanghai', name: '上海', active: false },
      { code: 'guangzhou', name: '广州', active: false },
      { code: 'chengdu', name: '成都', active: false }
    ],
    currentCity: '北京',
    currentFilter: 'all',
    selectedOrganizer: 'all',
    selectedCategory: 'all',
    cloudReady: false,
    dataSource: 'fallback',
    lastUpdateTime: null,
  },

  // ====== 兜底数据（精品文化机构活动 · 基于公开信息核实）=====
  _FALLBACK_EVENTS: [

    // ============================================
    // ★★★ 理想国 imagine（优先级 #1）
    // ============================================
    {
      id: 'img-20260716-001',
      title: '三部作家论，一个文学人 ——《许子东文集》研讨会',
      time: '2026-07-16T14:30:00+08:00',
      end_time: '2026-07-16T17:30:00+08:00',
      location: { name: '中间美术馆会议室', address: '北京市海淀区杏石口路50号中间美术馆' },
      hosts: [
        '许子东（香港大学中文学院荣誉教授）',
        '卢迎华（北京中间美术馆馆长）',
        '黄乔生（中国鲁迅研究会会长）',
        '李洱（北京大学文学讲习所教授）',
        '张洁宇（中国人民大学文学院教授）',
        '张莉（北京师范大学文学院教授）'
      ],
      organizer: '理想国',
      category: ['学术研讨', '文学'],
      tags: ['许子东', '现代文学', '学术', '理想国'],
      description: '围绕许子东教授的学术生涯、代表著作、研究方法与社会意义展开讨论，总结其经验与启示，共同探索文学研究的时代价值与未来可能。"中国作为问题"系列学术活动。',
      fee: '免费（需报名）',
      registration_url: '',
      city: '北京',
      status: 'ended'
    },
    {
      id: 'img-20260712-001',
      title: '人生就是一场化学 ——伊乔玛·乌切格布《人生就是一场化学》对谈',
      time: '2026-07-12T19:00:00+08:00',
      end_time: '2026-07-12T21:00:00+08:00',
      location: { name: '建投书局', address: '北京市朝阳区光华路5号院世纪财富中心东座' },
      hosts: ['伊乔玛·乌切格布（作者）', '携隐Melody（《纵横四海》主播）'],
      organizer: '理想国',
      category: ['对谈', '新书发布'],
      tags: ['科学', '传记', '女性', '理想国'],
      description: '化学如何渗透我们的日常？她如何从尼日利亚走向世界顶尖学府？在没有退路的时候，勇气从何而来？让我们一同走近这位先锋女性的化学人生。',
      fee: '免费（需报名）',
      registration_url: '',
      city: '北京',
      status: 'ended'
    },

    // ============================================
    // ★★★ 单向空间 OWSPACE（优先级 #2）
    // ============================================
    {
      id: 'ows-20260722-001',
      title: '招商玺 × 单向空间联名空间揭幕 ——许知远签售会',
      time: '2026-07-22T15:00:00+08:00',
      end_time: '2026-07-22T17:00:00+08:00',
      location: { name: '招商玺 × 单向空间联名空间', address: '北京市亦庄经济开发区' },
      hosts: ['许知远（单向空间创始人、作家）'],
      organizer: '单向空间',
      category: ['签售', '开幕'],
      tags: ['许知远', '单向空间', '开幕', '签售'],
      description: '单向空间在北京亦庄的新空间正式揭幕。许知远亲临现场签售，与读者面对面交流。',
      fee: '免费',
      registration_url: '',
      city: '北京'
    },
    {
      id: 'ows-20260718-001',
      title: '许知远 × 吕磊：二十五年后，那些忧伤的年轻人',
      time: '2026-07-18T19:00:00+08:00',
      end_time: '2026-07-18T21:00:00+08:00',
      location: { name: '单向空间·杭州良渚大仓店', address: '杭州市余杭区良渚文化村' },
      hosts: ['许知远（作家）', '吕磊'],
      organizer: '单向空间',
      category: ['对谈', '文学'],
      tags: ['许知远', '那些忧伤的年轻人', '二十五周年'],
      description: '《那些忧伤的年轻人》出版二十五周年，许知远与好友吕磊回望来时路。',
      fee: '免费（需报名）',
      registration_url: 'https://www.huodongxing.com/event/owspace-20260718',
      city: '杭州',
      status: 'ended'
    },

    // ============================================
    // ★★★ 方所 Fangsuo（优先级 #3）
    // ============================================
    {
      id: 'fs-20260725-001',
      title: '杨潇 × 易立竞：往后看，向前走 ——《另一个国度》新书首发对谈·北京站',
      time: '2026-07-25T15:00:00+08:00',
      end_time: '2026-07-25T17:00:00+08:00',
      location: { name: '方所北京店', address: '北京市海淀区复兴路69号五棵松万达广场二层' },
      hosts: ['杨潇（记者、作家，《重走》《另一个国度》作者）', '易立竞（资深媒体人）'],
      organizer: '方所',
      category: ['对谈', '新书发布'],
      tags: ['非虚构', '德国', '历史', '杨潇', '理想国'],
      description: '《另一个国度》是《重走》作者杨潇的重磅新作——三次德国之行，去看一个战败国如何纪念它的历史，关于希望与恐惧的故事。7月25日下午，杨潇将携新书做客北京方所，对谈多年老友、媒体人易立竞。',
      fee: '免费（需报名）',
      registration_url: '',
      city: '北京'
    },
    {
      id: 'fs-20260710-001',
      title: '方所北京店暑期特别企划 —— 在科技、艺术与科幻之间',
      time: '2026-07-10T10:00:00+08:00',
      end_time: '2026-09-07T22:00:00+08:00',
      location: { name: '方所北京店', address: '北京市海淀区复兴路69号五棵松万达广场二层' },
      hosts: ['方所北京店'],
      organizer: '方所',
      category: ['展览', '书展', '主题活动'],
      tags: ['暑期', '科技', '艺术', '科幻', '书展', '工作坊', '音乐会'],
      description: '方所北京店的夏天属于科技、艺术与科幻！📖书展 | 对谈 | 工作坊 | 音乐会 🌌图书 | 🧸小方所 | ✍️美学。满268元赠图书福袋，ACG类指定图书79折。',
      fee: '免费参观（部分活动需报名）',
      registration_url: 'https://weibo.com/7878681449',
      city: '北京'
    },
    {
      id: 'fs-beijing-zhongshu-arendt-20260801',
      title: '跟着仲树谈「阿伦特」：在友谊中，我们辨认自己',
      time: '2026-08-01T15:00:00+08:00',
      end_time: '2026-08-01T17:00:00+08:00',
      location: { name: '方所北京店', address: '北京市海淀区复兴路69号五棵松万达广场二层' },
      hosts: ['仲树（《黑暗时代的人们》《在坠落中持续飞行》译者，播客"独树不成林"主播）', '赵宇飞（政治哲学学者，波士顿学院博士候选人）'],
      organizer: '方所',
      category: ['新书发布', '哲学', '政治哲学', '对谈'],
      tags: ['汉娜·阿伦特', '黑暗时代的人们', '在坠落中持续飞行', '友谊', '流亡知识分子', '野望BOOK'],
      description: '当世界再次变暗，我们围聚在人性、友谊与思想之火旁取暖。《黑暗时代的人们》描绘了11个伟大灵魂的肖像，《在坠落中持续飞行》收录阿伦特横跨38年的71首诗作。从仲树与赵宇飞的友谊出发，重新理解阿伦特笔下的"友谊"——一种始终指向世界的关系。',
      fee: '免费 / 购书入场46元',
      registration_url: 'https://mp.weixin.qq.com/s/SEDtJ4qCnwijxQVafX7h2A',
      city: '北京'
    },

    // ============================================
    // ★★★ UCCA 尤伦斯当代艺术中心（优先级 #4）
    // ============================================
    {
      id: 'ucca-20260704-001',
      title: '卡斯滕·霍勒：双 —— UCCA 年度重磅大展',
      time: '2026-07-04T10:00:00+08:00',
      end_time: '2027-01-31T19:00:00+08:00',
      location: { name: 'UCCA 尤伦斯当代艺术中心', address: '北京市朝阳区酒仙桥路4号798艺术区' },
      hosts: ['卡斯滕·霍勒（艺术家）', '田霏宇（策展人）', '邹嘉澍（策展人）'],
      organizer: 'UCCA尤伦斯当代艺术中心',
      category: ['展览', '当代艺术'],
      tags: ['年度大展', '卡斯滕·霍勒', '德国', '装置艺术', '互动体验', '关系美学'],
      description: '拥有农业科学博士学位的卡斯滕·霍勒常常以科学家的思维方式介入艺术，将展览空间转化为"怀疑实验室"。你可以现场体验搬进展厅的《倾斜旋转飞椅》、攀爬进入巨型大理石《骰子》内部、围观《胶囊时钟》。18岁以下青少年免费观展。',
      fee: '成人票（详情请关注UCCA官方渠道）',
      registration_url: 'https://ucca.org.cn/',
      city: '北京'
    },
    {
      id: 'ucca-20260501-001',
      title: '段建宇：雏菊，微风，没有亲戚在写诗',
      time: '2026-05-01T10:00:00+08:00',
      end_time: '2026-08-30T18:00:00+08:00',
      location: { name: 'UCCA 尤伦斯当代艺术中心', address: '北京市朝阳区酒仙桥路4号798艺术区' },
      hosts: ['段建宇（艺术家）'],
      organizer: 'UCCA尤伦斯当代艺术中心',
      category: ['展览', '当代艺术'],
      tags: ['段建宇', '绘画', '个展', '北京首展'],
      description: '中国画家段建宇在北京的首个机构个展，展出其过去十年重要作品系列与部分最新创作。',
      fee: '含于UCCA主馆门票',
      registration_url: 'https://ucca.org.cn/',
      city: '北京'
    },
    {
      id: 'ucca-20260715-001',
      title: '「卡斯滕·霍勒：双」开幕对话（线上直播）',
      time: '2026-07-15T15:00:00+08:00',
      end_time: '2026-07-15T17:00:00+08:00',
      location: { name: '线上直播', address: '' },
      hosts: ['卡斯滕·霍勒（艺术家）', '田霏宇（UCCA馆长）'],
      organizer: 'UCCA尤伦斯当代艺术中心',
      category: ['讲座', '直播'],
      tags: ['开幕对话', '线上', '免费'],
      description: '"卡斯滕·霍勒:双"展览系列开幕对话，邀请观众在持续变化的感受中探索意想不到的时空关系。',
      fee: '免费',
      registration_url: 'https://ucca.org.cn/',
      city: '北京',
      status: 'ended'
    },
    {
      id: 'ucca-tao-20260718-001',
      title: '粗犷现代主义：当代阿科莱陶 —— UCCA 陶美术馆开幕导览与对话',
      time: '2026-07-18T14:00:00+08:00',
      end_time: '2026-07-18T17:00:00+08:00',
      location: { name: 'UCCA 陶美术馆', address: '江苏省宜兴市' },
      hosts: ['法方策展人', '中方策展人', '展陈设计师'],
      organizer: 'UCCA尤伦斯当代艺术中心',
      category: ['展览开幕', '导览', '陶瓷艺术'],
      tags: ['阿科莱陶', '法国陶瓷', '宜兴', '开幕'],
      description: '展览通过124件法国阿科莱工坊陶瓷作品及8位当代艺术家的创作并置呈现，探讨工艺过程、材料属性与自由创作精神。开幕当日法方策展人、中方策展人与展陈设计师将共同带来导览。',
      fee: '免费（需预约）',
      registration_url: 'https://ucca.org.cn/',
      city: '宜兴'
    },
    {
      id: 'ucca-sand-20260419-001',
      title: '杨心广：幽暗地表',
      time: '2026-04-19T10:00:00+08:00',
      end_time: '2026-10-11T18:00:00+08:00',
      location: { name: 'UCCA 沙丘美术馆', address: '河北省秦皇岛市北戴河新区阿那亚社区' },
      hosts: ['杨心广（艺术家）'],
      organizer: 'UCCA尤伦斯当代艺术中心',
      category: ['展览', '当代艺术'],
      tags: ['杨心广', '植物', '材料', '风景', '沙丘美术馆'],
      description: '中国观念艺术家杨心广围绕植物降解、材料和风景相关思考的创作，聚焦具有探索精神和开创性的艺术家。',
      fee: '需购票',
      registration_url: 'https://ucca.org.cn/',
      city: '秦皇岛'
    },

    // ============================================
    // ★★★ PAGEONE（优先级 #5）
    // ============================================
    {
      id: 'pageone-20260718-001',
      title: '汪剑钊 × 李峥：诗与乐的互译 ——《D大调的纯响》新书分享会',
      time: '2026-07-18T14:00:00+08:00',
      end_time: '2026-07-18T16:00:00+08:00',
      location: { name: 'PAGEONE 北京坊店 3F', address: '北京市西城区廊房头条13号院北京坊东区E11楼' },
      hosts: ['汪剑钊（诗人、翻译家、北京外国语大学教授）', '李峥（诗人）'],
      organizer: 'PAGEONE',
      category: ['诗歌', '新书发布'],
      tags: ['诗歌', '古典音乐', '翻译', '花城出版社'],
      description: '如果说生活是一张磨损的乐谱，诗歌就是那个让旋律重新响起的演奏者。李峥把古典音乐的玲珑质感与异国旅行的鲜活现场感融为一炉。7月18日，聊聊这本"会唱歌"的诗集，聊聊诗如何成为现实的译者。',
      fee: '免费（需报名）',
      registration_url: '',
      city: '北京'
    },
    {
      id: 'pageone-20260719-001',
      title: '丝绒陨：《不被召唤，不受差遣》新书分享会',
      time: '2026-07-19T14:00:00+08:00',
      end_time: '2026-07-19T16:00:00+08:00',
      location: { name: 'PAGEONE 北京坊店 3F', address: '北京市西城区廊房头条13号院北京坊东区E11楼' },
      hosts: ['丝绒陨（诗人）', '陆源（作家）'],
      organizer: 'PAGEONE',
      category: ['诗歌', '新书发布'],
      tags: ['诗歌', '丝绒陨', '诗集'],
      description: '《不被召唤，不受差遣》是诗人丝绒陨继《年轻人，请忍受一下》之后的最新个人诗集，收录2022至2024年间创作的百余首诗作。',
      fee: '免费（需报名）',
      registration_url: '',
      city: '北京'
    },
    {
      id: 'pageone-20260711-001',
      title: '袁子弹 × 张菁 × 张天翼 × 张超：世间所有的水，终将重逢 ——《鱼水》新书发布会',
      time: '2026-07-11T19:00:00+08:00',
      end_time: '2026-07-11T21:00:00+08:00',
      location: { name: 'PAGEONE 五道口店 2F', address: '北京市海淀区成府路28号' },
      hosts: [
        '袁子弹（编剧、《山花烂漫时》《欢乐颂》）',
        '张菁（《青年文学》主编）',
        '张天翼（青年作家）',
        '张超（播客《文化有限》主播）'
      ],
      organizer: 'PAGEONE',
      category: ['新书发布', '文学对谈'],
      tags: ['小说', '长篇', '女性写作', '人民文学出版社'],
      description: '张天翼蛰伏沉淀后交出首部长篇《鱼水》，以细腻锋利的笔触剖开藏在"鱼水"二字下层层缠绕的痛与温柔共生的生命隐喻。',
      fee: '免费（需报名）',
      registration_url: 'https://edianzu.huodongxing.com/event/5865391658400',
      city: '北京',
      status: 'ended'
    },

    // ============================================
    // ★★★ SKP RENDEZ-VOUS（优先级 #6）
    // ============================================
    {
      id: 'skp-20260726-001',
      title: '800年前的南宋人，比我们会吃吗？——《隐士的餐桌》分享会',
      time: '2026-07-26T15:00:00+08:00',
      end_time: '2026-07-26T17:00:00+08:00',
      location: { name: 'SKP RENDEZ-VOUS', address: '北京市朝阳区大望桥北京SKP 4F' },
      hosts: ['林卫辉（美食文化作家、《隐士的餐桌》作者）', '夏铭（北京交通广播主持人）', '胡同喵书屋（文化博主）'],
      organizer: 'SKP RENDEZ-VOUS',
      category: ['文化对谈', '美食', '新书发布'],
      tags: ['美食', '宋代', '山家清供', '饮食文化'],
      description: '从《山家清供》这本仅两万余字的古籍里，寻找800年前南宋隐士的"吃"。他们吃山野，我们吃全球；他们讲究"清"与"雅"，我们追求"快"与"爽"。钱穆先生曾说："中国人生活上的最长处，在能运用一切艺术到日常生活中来，使生活艺术化。"',
      fee: '免费（需报名）',
      registration_url: '',
      city: '北京'
    },
    {
      id: 'skp-20260711-001',
      title: '十年公益，十年坚持，爱是信仰 ——"小天才绘画大赛"十年公益实践录',
      time: '2026-07-11T19:00:00+08:00',
      end_time: '2026-07-11T20:30:00+08:00',
      location: { name: 'SKP RENDEZ-VOUS', address: '北京市朝阳区大望桥北京SKP 4F' },
      hosts: [
        '艾敬（艺术家/歌手/作家）',
        '何韵兰（著名版画家/美术教育家）',
        '汪家明（资深出版人/作家）',
        '肖戈（策展人/凤凰艺术副总裁）'
      ],
      organizer: 'SKP RENDEZ-VOUS',
      category: ['公益', '美育', '新书发布'],
      tags: ['儿童美育', '公益', '艾敬', '十年'],
      description: '2014年艺术家艾敬发起"我爱颜色——小天才绘画大赛"，十年来始终坚持免费参与、免费评审、免费展览。如今十年的积累终于凝结成这本书，系统梳理项目历程，收录数百幅儿童作品与珍贵档案。',
      fee: '免费（需报名）',
      registration_url: 'https://huodong.com/event/detail/eyfzG',
      city: '北京',
      status: 'ended'
    },
    {
      id: 'skp-20260705-001',
      title: '软纤维的身体诗学 —— 织物与菌丝的自愈思辨',
      time: '2026-07-05T15:00:00+08:00',
      end_time: '2026-07-05T17:00:00+08:00',
      location: { name: 'SKP RENDEZ-VOUS', address: '北京市朝阳区大望桥北京SKP 4F' },
      hosts: [
        '吴文芳（软体雕塑艺术家）',
        '刘辉（中华女子学院教授、纤维艺术家）',
        '杨帆（今日美术馆创新事业部总监）',
        '陈瑜（策展人、Youm Studio主理人）'
      ],
      organizer: 'SKP RENDEZ-VOUS',
      category: ['圆桌沙龙', '艺术', '纤维艺术'],
      tags: ['纤维艺术', '菌丝', '自愈', '身体', '女性'],
      description: '以织物与菌丝两种软纤维为诗意载体，从身体触感、自然肌理、艺术美学的维度，温柔拆解当下的情绪困境。柔软从不是脆弱，感知从来不是多余。',
      fee: '免费（需报名）',
      registration_url: 'https://huodong.com/event/detail/eyf0z',
      city: '北京',
      status: 'ended'
    },

    // ============================================
    // ★★ 建投书局 JIC Books（优先级 #7）
    // ============================================
    {
      id: 'jic-20260725-001',
      title: '金钱、选择与自由：如何与钱好好相处',
      time: '2026-07-25T14:00:00+08:00',
      end_time: '2026-07-25T16:30:00+08:00',
      location: { name: '建投书局·北京国贸店', address: '北京市朝阳区光华路5号院1号楼二楼' },
      hosts: [
        '雨白（有知有行主编、播客《知行小酒馆》主播）',
        '六层楼先生（前北京三甲医院妇产科医生、女性健康科普博主）'
      ],
      organizer: '建投书局',
      category: ['对谈', '生活'],
      tags: ['金钱观', '理财', '女性健康', '播客'],
      description: '如果你也曾在深夜算过自己的存款，也在"该省还是该花"之间反复横跳过，欢迎来建投书局坐坐。聊聊金钱、选择与自由。',
      fee: '免费（需报名）',
      registration_url: '',
      city: '北京'
    },
    {
      id: 'jic-20260712-001',
      title: '伊乔玛·乌切格布：人生就是一场化学（建投书局 × 理想国）',
      time: '2026-07-12T19:00:00+08:00',
      end_time: '2026-07-12T21:00:00+08:00',
      location: { name: '建投书局', address: '北京市朝阳区光华路5号院世纪财富中心东座' },
      hosts: ['伊乔玛·乌切格布（作者）', '携隐Melody（《纵横四海》主播）'],
      organizer: '建投书局',
      category: ['对谈', '新书发布'],
      tags: ['科学', '传记', '女性', '理想国', '化学'],
      description: '从尼日利亚走向世界顶尖学府的先锋女性，讲述她的化学人生与勇气来源。',
      fee: '免费（需报名）',
      registration_url: '',
      city: '北京',
      status: 'ended'
    },

    // ============================================
    // ★★ 中信书店 CITIC Books（优先级 #8）
    // ============================================
    {
      id: 'citic-20260719-001',
      title: '抗癌8年，唯有行动带来勇气 —— 师永刚《终活——无国界病人2》北京发布会',
      time: '2026-07-19T19:00:00+08:00',
      end_time: '2026-07-19T21:00:00+08:00',
      location: { name: '中信书店·朝阳大悦城旗舰店 9F', address: '北京市朝阳区朝阳北路101号朝阳大悦城9层' },
      hosts: [
        '李敬泽（作家、评论家、中国作协副主席）',
        '郎永淳（知名主持人、郎臻探创始人）',
        '王一方（北京大学医学人文学院教授）',
        '师永刚（作家、《凤凰周刊》前主编）'
      ],
      organizer: '中信书店',
      category: ['新书发布', '对谈'],
      tags: ['师永刚', '无国界病人', '医疗', '生命教育', '李敬泽', '郎永淳'],
      description: '《圣经》中有一句话：信就是所望之事的实底，是未见之事的确据。于师永刚而言，所谓"信"就是讲述那些在身体里发生的病痛灾祸，以及人类在癌症之战中脆弱无力又苦苦争战的姿态与重建的决心。这本书其实是他自我救赎的努力与证据。',
      fee: '免费（需报名）',
      registration_url: '',
      city: '北京',
      status: 'ended'
    },
    {
      id: 'citic-20260717-001',
      title: '低谷时，往哪走都是上坡 —— 苏东坡的人生智慧与当下启示',
      time: '2026-07-17T19:00:00+08:00',
      end_time: '2026-07-17T20:40:00+08:00',
      location: { name: '中信书店·朝阳大悦城旗舰店 9F', address: '北京市朝阳区朝阳北路101号朝阳大悦城9层' },
      hosts: ['度阴山（历史文化作家、《苏东坡传》作者）', '张萌（作家）'],
      organizer: '中信书店',
      category: ['讲座', '历史'],
      tags: ['苏东坡', '历史', '人生智慧', '度阴山'],
      description: '7月17日晚，邀请《苏东坡传》作者度阴山与张萌，一同分享苏东坡多面而立体的人生。',
      fee: '免费（需报名）',
      registration_url: '',
      city: '北京',
      status: 'ended'
    },
    {
      id: 'citic-20260712-001',
      title: '大地的回响 ——《袁隆平传》新书分享会',
      time: '2026-07-12T14:00:00+08:00',
      end_time: '2026-07-12T16:00:00+08:00',
      location: { name: '中信书店·朝阳大悦城旗舰店 9F', address: '北京市朝阳区朝阳北路101号朝阳大悦城9层' },
      hosts: [
        '周桦（人物传记作家）',
        '李文娟（中国农业科学院研究员）',
        '李成才（纪录片导演）',
        '殷智贤（媒体人）',
        '奕丹（北京广播电视台主持人）'
      ],
      organizer: '中信书店',
      category: ['新书发布', '传记'],
      tags: ['袁隆平', '传记', '农业', '科普'],
      description: '《袁隆平传》由袁隆平院士生前独家授权，著名传记作家周桦历时五年实地走访、田野调查创作而成。',
      fee: '免费（需报名）',
      registration_url: '',
      city: '北京',
      status: 'ended'
    },

    // ============================================
    // ★★ 首都图书馆 Capital Library（优先级 #9）
    // ============================================
    {
      id: 'caplib-20260718-001',
      title: '从文渊阁到太和殿：故宫建筑的营造之道',
      time: '2026-07-18T14:00:00+08:00',
      end_time: '2026-07-18T16:00:00+08:00',
      location: { name: '首都图书馆 A座报告厅', address: '北京市朝阳区东三环南路88号（华威桥馆）' },
      hosts: ['周乾（故宫博物院研究馆员、古建专家）'],
      organizer: '首都图书馆',
      category: ['讲座', '建筑', '历史文化'],
      tags: ['故宫', '古建筑', '营造学社', '太和殿', '周乾'],
      description: '一座紫禁城，半部中国建筑史。7月18日，故宫古建专家、曾亲身参与太和殿百年大修工程的周乾老师做客首都图书馆，带领我们重回中国营造学社的测绘现场，从文渊阁走到太和殿，读懂六百年不变的中国营造之心。"重走营造学社之路——中国古建筑系列讲座"首场。',
      fee: '免费（需预约）',
      registration_url: '',
      city: '北京'
    },
    {
      id: 'caplib-20260726-001',
      title: '解开卡夫卡的线团，走进现代性的迷宫',
      time: '2026-07-26T14:00:00+08:00',
      end_time: '2026-07-26T15:30:00+08:00',
      location: { name: '北京城市图书馆 文化交流区道和厅', address: '北京市通州区' },
      hosts: ['卢冶（辽宁大学新闻与传播学院副教授、北京大学中文系现当代文学博士）'],
      organizer: '首都图书馆',
      category: ['讲座', '文学'],
      tags: ['卡夫卡', '现代文学', '变形记', '城堡', '异化', '卢冶'],
      description: '当现代焦虑与百年文学相遇，卡夫卡依旧是绕不开的精神坐标。本次讲座将结合卡夫卡的生平、布拉格城市底色，串联现代艺术、哲学与社会思潮。深度解析《变形记》《城堡》等经典，探讨现代社会的异化、孤独与精神困境。同时结合文化研究视角，重新思辨经典的定义与雅俗文学的边界。"京城博谈·城市漫谈"系列。',
      fee: '免费（需预约）',
      registration_url: 'https://www.clcn.net.cn/event/activity/detail?event_id=12513',
      city: '北京'
    },
    {
      id: 'caplib-20260726-002',
      title: '来，一起收集云彩吧',
      time: '2026-07-26T10:00:00+08:00',
      end_time: '2026-07-26T12:00:00+08:00',
      location: { name: '首都图书馆 A座报告厅', address: '北京市朝阳区东三环南路88号（华威桥馆）' },
      hosts: ['张超（天体物理硕士、科普作家、科学摄影师、国际赏云协会会员）'],
      organizer: '首都图书馆',
      category: ['讲座', '科普'],
      tags: ['云彩', '气象', '天文', '摄影', '科普'],
      description: '中国科学院国家天文台科普作家带你认识天空中的云——从积云到卷云，从荚状云到乳状云。如何拍摄云？云的名字怎么来？一场关于天空的浪漫科普。',
      fee: '免费（需预约）',
      registration_url: '',
      city: '北京'
    },
    {
      id: 'caplib-20260725-001',
      title: '黄金台在哪里？——北京建都之谜',
      time: '2026-07-25T10:00:00+08:00',
      end_time: '2026-07-25T12:00:00+08:00',
      location: { name: '首都图书馆 A座报告厅', address: '北京市朝阳区东三环南路88号（华威桥馆）' },
      hosts: ['王洪波（北京市社会科学院历史研究所副所长、副研究员）'],
      organizer: '首都图书馆',
      category: ['讲座', '历史'],
      tags: ['北京历史', '建都', '金中都', '黄金台', '燕京'],
      description: '"京师讲堂"系列：北京是从什么时候开始成为一座伟大城市的？"黄金台"的传说背后隐藏着怎样的建都密码？',
      fee: '免费（线上直播+线下预约）',
      registration_url: '',
      city: '北京'
    },

    // ============================================
    // ★★ 中华书局伯鸿书店（优先级 #10）
    // ============================================
    {
      id: 'zhonghua-20260718-001',
      title: '行迹可追：《妩媚的忠臣——隋唐变局中的魏徵》新书分享会',
      time: '2026-07-18T14:30:00+08:00',
      end_time: '2026-07-18T16:30:00+08:00',
      location: { name: '中华书局伯鸿书店', address: '北京市丰台区太平桥西里38号' },
      hosts: [
        '赵帅淇（清华大学人文学院历史系助理研究员）',
        '张向荣（作家、书评人）',
        'ruc猫cat（历史读书博主）'
      ],
      organizer: '中华书局',
      category: ['新书发布', '历史'],
      tags: ['魏徵', '隋唐', '贞观之治', '历史人物', '赵帅淇'],
      description: '辅佐唐太宗李世民成就"贞观之治"的唐初名臣魏徵，自古以来被视为忠臣典范。本书爬梳和考证基本史料，结合前沿研究成果，力图重绘魏徵的生命史。',
      fee: '免费（需报名）',
      registration_url: '',
      city: '北京'
    },

    // ============================================
    // ★★ 三联韬奋书店 SDL（优先级 #7.5）
    // ============================================
    {
      id: 'sdl-20260704-001',
      title: '昕智大讲堂 —— 彭凯平 × 鲍鹏山：心理与经典的对谈',
      time: '2026-07-04T19:00:00+08:00',
      end_time: '2026-07-04T21:00:00+08:00',
      location: { name: '三联韬奋书店', address: '北京市东城区美术馆东街22号' },
      hosts: [
        '彭凯平（清华大学心理与认知科学系教授、中国积极心理学发起人）',
        '鲍鹏山（上海文史研究馆馆员、孔子研究院特聘研究员、浦江学堂创办人）'
      ],
      organizer: '三联韬奋书店',
      category: ['对谈', '心理学', '经典'],
      tags: ['彭凯平', '鲍鹏山', '积极心理学', '经典阅读', '青年成长'],
      description: '当下教育功利化倾向凸显、社会竞争加剧，"四无"青年群体（学习无动力、对真实世界无兴趣、社交无能力、生命无感知）的精神空心化趋势加剧。两位学者围绕当代青年情绪困境、经典中的心灵解法展开深度对谈。',
      fee: '免费',
      registration_url: '',
      city: '北京',
      status: 'ended'
    },
    {
      id: 'sdl-20260705-001',
      title: '如何让一篇字看起来有美感？——《章法九讲》分享会',
      time: '2026-07-05T15:00:00+08:00',
      end_time: '2026-07-05T17:00:00+08:00',
      location: { name: '三联韬奋书店 二层活动区', address: '北京市东城区美术馆东街22号' },
      hosts: [
        '方建勋（《章法九讲：书法布局的艺术》作者、"北大书法公开课"主讲人）',
        '俞力莎（三联生活传媒有限公司三联中读内容总监）'
      ],
      organizer: '三联韬奋书店',
      category: ['讲座', '艺术'],
      tags: ['书法', '章法', '美学', '方建勋'],
      description: '笔法、字法与章法，被认为是书法的"三要素"。章法就是将整篇的字做出有美感的布局。从观念和技法两个层面入手，带你深入章法的世界。',
      fee: '免费（开放式活动）',
      registration_url: 'https://huodong.com/event/detail/eyf0B',
      city: '北京',
      status: 'ended'
    },

    // ============================================
    // ★★★ 梁文道系列活动（跨城市）
    // ============================================
    {
      id: 'liang-20260725-001',
      title: '废墟之上，未止的日常生活 ——《废墟是一座桥：巴尔干半岛的前世今生》新书分享会',
      time: '2026-07-25T14:00:00+08:00',
      end_time: '2026-07-25T16:00:00+08:00',
      location: { name: '前檐书店·檐语多功能厅', address: '深圳市南山区科苑南路深圳湾万象城A区L3' },
      hosts: [
        '梁文道（"建本"创始人、媒体人）',
        '柏琳（作家、独立记者、《废墟是一座桥》作者）'
      ],
      organizer: '理想国',
      category: ['新书发布', '对谈'],
      tags: ['梁文道', '巴尔干', '非虚构', '历史', '旅行'],
      description: '书写的不只是一个已经消失的国家，更是巴尔干普通人的生活。当南斯拉夫成为历史，一个共同体的旧梦随之破碎。聊聊怀旧与失落、迁徙与身份、希望与现实。',
      fee: '免费（需报名）',
      registration_url: '',
      city: '深圳'
    },
    {
      id: 'liang-20260726-001',
      title: '梁文道 × 索耳：伶仃世界的迁徙与离散 ——《伶仃世》新书分享会',
      time: '2026-07-26T15:00:00+08:00',
      end_time: '2026-07-26T17:00:00+08:00',
      location: { name: '方所广州店', address: '广州市天河区天河路123号天河城商场负一层' },
      hosts: [
        '梁文道（媒体人、作家）',
        '索耳（《伶仃世》作者）'
      ],
      organizer: '方所',
      category: ['新书发布', '对谈'],
      tags: ['梁文道', '索耳', '南洋', '非虚构', '离散'],
      description: '梁文道说："我最想给南洋写游记。我心里南洋的区域非常大，不只是东南亚诸国，还包括福建广东沿海、旧时代连成一体的南海海域。"借着《伶仃世》新书分享的机会，聊一聊那些散落在南洋的传奇往事与伶仃众生相。',
      fee: '免费（需报名）',
      registration_url: '',
      city: '广州'
    },

    // ============================================
    // ★★ 其他重要文化空间
    // ============================================
    {
      id: 'other-20260720-001',
      title: '中间美术馆艺术家创作谈暨双展开幕式',
      time: '2026-07-20T14:00:00+08:00',
      end_time: '2026-07-20T17:00:00+08:00',
      location: { name: '中间美术馆', address: '北京市海淀区杏石口路50号' },
      hosts: ['颜达夫（参展艺术家）', '里亚尔·里扎尔迪（参展艺术家）', '张丽方（策展人）'],
      organizer: '中间美术馆',
      category: ['展览开幕', '艺术家讲座'],
      tags: ['当代艺术', '影像', '殖民', '社区艺术'],
      description: '双展"事故"与"如果这些墙会说话——从殖民啤酒厅到社区艺术空间"的首场活动暨迟来的双展开幕式。',
      fee: '免费',
      registration_url: '',
      city: '北京'
    },
    {
      id: 'other-20260718-002',
      title: '「漆之音」诗歌音乐快闪 —— 以诗乐为翼，奔赴画展听觉快闪',
      time: '2026-07-18T15:00:00+08:00',
      end_time: '2026-07-18T16:30:00+08:00',
      location: { name: '模范书局（康有为故居）', address: '北京市西城区德胜门内大街3/9号院内' },
      hosts: [' poets & musicians（自由演绎）'],
      organizer: '模范书局',
      category: ['诗歌', '音乐', '快闪'],
      tags: ['漆画', '诗歌', '音乐', '快闪', '公益'],
      description: '「漆之音」快闪是「漆象」徐国华漆画展的艺术场域中特别活动，以乐入画、以诗释漆，绽放动态的艺术生命力。诚邀每一位热爱艺术、心怀诗意的观者驻足。',
      fee: '免费参与',
      registration_url: '',
      city: '北京'
    },
    // ============================================
    // ★★ 昆明 Kunming
    // ============================================
    {
      id: 'kunming-dfs-20260718',
      title: '书香盛夏 文润五华 -- 暑期阅读集章打卡活动',
      time: '2026-07-18T09:00:00+08:00',
      end_time: '2026-08-18T21:00:00+08:00',
      location: { name: '东方书店', address: '昆明市五华区文明街52号' },
      hosts: ['五华区新闻出版局', '五华区文化和旅游局'],
      organizer: '东方书店',
      category: ['文化活动', '阅读推广'],
      tags: ['集章打卡', '书店漫游', '暑期活动', '昆明文化'],
      description: '以漫步城市文化空间 解锁暑期书香之旅为主题 在沉浸式阅读打卡中感受昆明文脉底蕴 甄选19家优质文旅空间作为官方打卡点 涵盖老牌人文书店 网红文艺书咖 社区城市书房等',
      fee: '免费',
      registration_url: '',
      city: '昆明'
    },
    {
      id: 'kunming-yunbo-20260725',
      title: '云南省博物馆暑期特展 -- 古滇文明与青铜时代',
      time: '2026-07-01T09:00:00+08:00',
      end_time: '2026-08-31T17:00:00+08:00',
      location: { name: '云南省博物馆', address: '昆明市广福路6393号' },
      hosts: [],
      organizer: '云南省博物馆',
      category: ['展览', '历史', '考古'],
      tags: ['古滇文明', '青铜器', '云南历史', '博物馆展览'],
      description: '云南省博物馆暑期重磅特展 系统展示古滇文明的起源与发展 通过青铜器 文字记载 考古发现等多维度呈现云南地区悠久的历史文化',
      fee: '免费(需预约)',
      registration_url: '',
      city: '昆明'
    },

    // ============================================
    // ★★ 长沙 Changsha
    // ============================================
    {
      id: 'changsha-xzl-20260725',
      title: '亨利 路特威勒摄影艺术展 -- 缺席的在场',
      time: '2026-05-16T10:00:00+08:00',
      end_time: '2026-09-20T18:00:00+08:00',
      location: { name: '谢子龙影像艺术馆三楼6展厅', address: '长沙市岳麓区洋湖街道潇湘南路387号' },
      hosts: ['亨利 路特威勒(摄影师)'],
      organizer: '谢子龙影像艺术馆',
      category: ['展览', '摄影'],
      tags: ['摄影艺术', '肖像摄影', '国际大师', '影像艺术馆'],
      description: '从被摄影学院拒绝 到在巴黎纽约的艰难探索 他在困境中不断前行 此次展览走进亨利 路特威勒构建的缺席的在场艺术世界',
      fee: '成人票80元',
      registration_url: 'http://www.lizijianmsg.com/',
      city: '长沙'
    },
    {
      id: 'changsha-xzl-m-20260501',
      title: '马 谢子龙摄影艺术展',
      time: '2026-05-01T10:00:00+08:00',
      end_time: '2026-08-30T18:00:00+08:00',
      location: { name: '谢子龙影像艺术馆二楼1 2 3展厅', address: '长沙市岳麓区洋湖街道潇湘南路387号' },
      hosts: ['谢子龙(艺术家)'],
      organizer: '谢子龙影像艺术馆',
      category: ['展览', '摄影'],
      tags: ['马主题', '生命哲思', '影像献礼', '动物摄影'],
      description: '谢子龙先生通过马影像艺术 将自己人生积淀 精神与灵魂 投射于马这一古老而高贵的生灵之上 呈现出属马的我 马亦是我 马即是人 人即是马的影像哲思',
      fee: '含通票',
      registration_url: 'http://www.lizijianmsg.com/',
      city: '长沙'
    },
    {
      id: 'changsha-lzj-gbh-20260613',
      title: '2026首届当代中国工笔画作品展',
      time: '2026-06-13T09:30:00+08:00',
      end_time: '2026-07-26T17:30:00+08:00',
      location: { name: '李自健美术馆C1展厅', address: '长沙市岳麓区潇湘南路一段385号' },
      hosts: [],
      organizer: '李自健美术馆',
      category: ['展览', '绘画'],
      tags: ['工笔画', '当代艺术', '中国画', '美术馆十周年'],
      description: '李自健美术馆开馆十周年巨献 汇聚161位艺术家的263件精品力作 系统梳理近四十年来工笔画的创新脉络 免费向公众开放',
      fee: '免费',
      registration_url: 'http://www.lizijianmsg.com/',
      city: '长沙'
    },
    {
      id: 'changsha-syz-20260801',
      title: '王沂东油画艺术展',
      time: '2026-08-01T09:30:00+08:00',
      end_time: '2026-09-13T17:30:00+08:00',
      location: { name: '李自健美术馆', address: '长沙市岳麓区潇湘南路一段385号' },
      hosts: ['王沂东(艺术家)'],
      organizer: '李自健美术馆',
      category: ['展览', '油画'],
      tags: ['王沂东', '写实油画', '沂蒙少女', '东方情韵'],
      description: '展览系统梳理王沂东油画力作 以沂蒙少女 红袄与雪景为典型意象 于精准造型与温润光影中透出含蓄的东方情韵 彰显写实油画本土化探索的独特价值',
      fee: '免费',
      registration_url: 'http://www.lizijianmsg.com/',
      city: '长沙'
    },
    {
      id: 'changsha-syy-mdt-20260618',
      title: '磨刀不误砍柴工 -- 莫立唐艺术展',
      time: '2026-06-18T09:30:00+08:00',
      end_time: '2026-08-30T17:30:00+08:00',
      location: { name: '长沙美术馆四楼', address: '长沙市开福区湘江北路滨江文化园' },
      hosts: ['莫立唐(艺术家)'],
      organizer: '长沙美术馆',
      category: ['展览', '书画'],
      tags: ['莫立唐', '书法', '绘画', '湖南艺术'],
      description: '莫立唐先生是湖南著名书法家 画家 本次展览集中展示其代表作品 呈现其独特的艺术风格与深厚的传统功底',
      fee: '免费(需预约)',
      registration_url: '',
      city: '长沙'
    },

    // ============================================
    // ★★ 武汉 Wuhan
    // ============================================
    {
      id: 'wuhan-hbbo-lq-20260711',
      title: '陶叙岁月 瓷话春秋 -- 李奇研究馆员十讲古陶瓷',
      time: '2026-07-11T15:00:00+08:00',
      end_time: '2026-07-11T17:00:00+08:00',
      location: { name: '湖北省博物馆北二楼极目楚天展览入口处', address: '武汉市武昌区东湖路160号' },
      hosts: ['李奇(湖北省博物馆副馆长 研究馆员)'],
      organizer: '湖北省博物馆',
      category: ['讲座', '导览', '文物'],
      tags: ['陶瓷文物', '荆楚文化', '对外交流史', '馆长导览'],
      description: '湖北省博物馆副馆长 研究馆员李奇 将带领观众走进极目楚天湖北古代文明展览 近距离感受荆楚陶瓷文化魅力',
      fee: '免费(需预约进馆)',
      registration_url: '',
      city: '武汉'
    },
    {
      id: 'wuhan-hbbo-wc-20260623',
      title: '文创赋能 美好生活 -- 全国博物馆文创推进工作十周年文创产品展',
      time: '2026-06-23T09:00:00+08:00',
      end_time: '2026-07-22T17:00:00+08:00',
      location: { name: '湖北省博物馆南馆4楼书画展厅', address: '武汉市武昌区东湖路160号' },
      hosts: [],
      organizer: '湖北省博物馆',
      category: ['展览', '文创'],
      tags: ['博物馆文创', '故宫文创', '文创产品', '集章'],
      description: '一个下午就能把大半个中国的顶流博物馆好物逛一遍 故宫千里江山系列 中国国家博物馆李静训系列 甘肃省博物馆铜奔马等50家博物馆顶流文创 参展的50家博物馆馆章将分时分批设置在展区内供你免费集章',
      fee: '免费(需预约进馆)',
      registration_url: '',
      city: '武汉'
    },
    {
      id: 'wuhan-whbwg-fxr-20260715',
      title: '浮生一日凉 -- 古代消夏文化展',
      time: '2026-07-15T09:00:00+08:00',
      end_time: '2026-09-15T17:00:00+08:00',
      location: { name: '武汉博物馆一楼珍藏厅', address: '武汉市江汉区青年路373号' },
      hosts: [],
      organizer: '武汉博物馆',
      category: ['展览', '历史文化'],
      tags: ['古人消夏', '荷花', '竹林', '文人雅趣', '跨馆文物'],
      description: '汇集近200件套跨馆文物 包括名家书画 玉器 瓷器 青铜器等 借由器物讲述古人纳凉避暑的智慧 与以往文博展览以时间地域为脉络不同 本次展览紧扣消夏主题 特意选取荷花 竹林 湖山等意象的书画器物集中展出',
      fee: '免费(需预约)',
      registration_url: '',
      city: '武汉'
    },
    {
      id: 'wuhan-zesd-20260725',
      title: '卓尔书店夏季读书会 -- 文学与城市的对话',
      time: '2026-07-25T14:30:00+08:00',
      end_time: '2026-07-25T16:30:00+08:00',
      location: { name: '卓尔书店', address: '武汉市江岸区惠济路3号' },
      hosts: [],
      organizer: '卓尔书店',
      category: ['读书会', '文学'],
      tags: ['读书会', '文学对谈', '城市文化', '夏季阅读'],
      description: '卓尔书店夏季系列活动 邀请作家 学者与读者面对面交流 探讨文学与城市的关系 分享阅读心得与创作感悟',
      fee: '免费',
      registration_url: '',
      city: '武汉'
    },

    // ============================================
    // ★★ 成都 Chengdu
    // ============================================
    {
      id: 'chengdu-a4-yplus-20260613',
      title: 'Y+Project青年艺术家项目 -- 韩智同个展',
      time: '2026-06-13T10:00:00+08:00',
      end_time: '2026-08-09T18:00:00+08:00',
      location: { name: 'A4美术馆', address: '成都市天府新区麓镇山顶广场' },
      hosts: ['韩智同(艺术家)'],
      organizer: 'A4美术馆',
      category: ['展览', '当代艺术'],
      tags: ['青年艺术家', '绘画', '影像', '编织', '装置'],
      description: '韩智同作为A4美术馆第二届Y+Project青年艺术家展览项目的入选艺术家 此次展览将呈现韩智同12组作品的创作 作品类型涵盖绘画 影像 编织 装置等',
      fee: '含门票',
      registration_url: 'https://www.a4artmuseum.com',
      city: '成都'
    },
    {
      id: 'chengdu-a4-q-20260711',
      title: '气 -- 邓筱个展',
      time: '2026-07-11T10:00:00+08:00',
      end_time: '2026-09-06T18:00:00+08:00',
      location: { name: 'A4美术馆1F展厅', address: '成都市天府新区麓镇山顶广场' },
      hosts: ['邓筱(艺术家)'],
      organizer: 'A4美术馆',
      category: ['展览', '装置艺术'],
      tags: ['邓筱', '动力装置', '公共雕塑', '身体参与'],
      description: '气是贯穿邓筱创作的核心观念 将那些气息 呼吸 光线 重力 时间 身体与宇宙间难以量化的流动 转化为切实可感的体验 展览还将呈现多件观众参与型作品 引导观众以身体直观参与作品',
      fee: '含门票',
      registration_url: 'https://www.a4artmuseum.com',
      city: '成都'
    },
    {
      id: 'chengdu-a4-jhj-20260711',
      title: '隐匿于几何之下 -- 金炳昊个展',
      time: '2026-07-11T10:00:00+08:00',
      end_time: '2026-09-06T18:00:00+08:00',
      location: { name: 'A4美术馆B1F展厅', address: '成都市天府新区麓镇山顶广场' },
      hosts: ['金炳昊(艺术家)'],
      organizer: 'A4美术馆',
      category: ['展览', '装置艺术'],
      tags: ['金炳昊', '几何秩序', '金属装置', '工业零件'],
      description: '作品中呈现的不尽其数的工业零件由计算机程序准确设计 批量产出 并以精密的无缝拼接组装而成 艺术家将几何模块 极致节制的系统性秩序 金属的光泽等元素 用作诱导人们对存在与环境产生怀疑的某种装置',
      fee: '含门票',
      registration_url: 'https://www.a4artmuseum.com',
      city: '成都'
    },
    {
      id: 'chengdu-a4-syc-20260417',
      title: '孙彦初新展 山影显相',
      time: '2026-04-17T10:00:00+08:00',
      end_time: '2026-09-20T18:00:00+08:00',
      location: { name: 'A4美术馆三楼5展厅', address: '成都市天府新区麓镇山顶广场' },
      hosts: ['孙彦初(艺术家)'],
      organizer: 'A4美术馆',
      category: ['展览', '摄影'],
      tags: ['孙彦初', '影绘诗学', '摄影绘画融合', '手工书'],
      description: '孙彦初的作品结合了他个人生活经验与他对摄影 绘画 图像编辑的多方面理解 一方面他自主拍摄那些苍劲孤独的画面 另一方面他长期关注摄影与绘画的媒介融合和边界探索 通过摄影 绘画 手工书等多媒介实践 构建起独特的影绘诗学体系',
      fee: '含门票',
      registration_url: 'https://www.a4artmuseum.com',
      city: '成都'
    },
    {
      id: 'chengdu-fs-tqsh-20260718',
      title: '街头卖艺人的把式 江湖与往事 -- 天桥艺人新书分享会',
      time: '2026-07-18T14:30:00+08:00',
      end_time: '2026-07-18T16:30:00+08:00',
      location: { name: '方所成都店', address: '成都市锦江区中纱帽街8号远洋太古里M68 70号' },
      hosts: [],
      organizer: '方所',
      category: ['新书发布', '民俗文化'],
      tags: ['天桥艺人', '民间艺术', '江湖文化', '非遗传承'],
      description: '讲述街头艺人的生存状态与技艺传承 揭示江湖文化的独特魅力 方所成都店7月特别活动',
      fee: '免费(需报名)',
      registration_url: '',
      city: '成都'
    },

    // ============================================
    // ★★ 杭州 Hangzhou
    // ============================================
    {
      id: 'hangzhou-sbh-20260724',
      title: '第34届全国图书交易博览会主会场展览',
      time: '2026-07-24T09:00:00+08:00',
      end_time: '2026-07-27T17:00:00+08:00',
      location: { name: '杭州国际博览中心', address: '杭州市萧山区奔竞大道353号' },
      hosts: ['李敬泽(中国作协副主席)', '葛剑雄(学者)', '曹文轩(儿童文学作家)', '沈石溪(动物小说作家)'],
      organizer: '全国图书交易博览会组委会',
      category: ['书展', '文化活动'],
      tags: ['书博会', '名家分享', '图书展览', '阅读推广'],
      description: '第34届全国图书交易博览会在杭州举行 主会场设有九大不同主题展览 包括芸阁流芳江南藏书楼专题展 特色书店展等 近三十位知名作家现场分享活动 以新书分享 专题讲座 名家领读等多种形式为读者带来思想碰撞的文化盛宴',
      fee: '免费(需预约)',
      registration_url: '',
      city: '杭州'
    },
    {
      id: 'hangzhou-lzgg-20260701',
      title: '一城风雅 十年书灯 -- 钟书阁杭州店告别季特别活动',
      time: '2026-07-01T10:00:00+08:00',
      end_time: '2026-08-31T21:00:00+08:00',
      location: { name: '钟书阁杭州店', address: '杭州市滨江区星光大道2楼' },
      hosts: [],
      organizer: '钟书阁',
      category: ['文化活动', '告别季'],
      tags: ['钟书阁', '十年纪念', '告别活动', '杭州文化地标'],
      description: '陪伴杭州读者十年的网红书店即将于8月底闭店 一系列特别活动将在近期陆续呈现 关于书 关于杭州 关于记忆 关于告别 在正式告别前 把最后的时间认真留给杭州和每一位曾与钟书阁杭州店共读一页的你',
      fee: '部分活动免费',
      registration_url: '',
      city: '杭州'
    },
    {
      id: 'hangzhou-lz-20260708',
      title: '西北诗风吹入江南 -- 卢山诗集大风喊我分享会',
      time: '2026-07-08T14:30:00+08:00',
      end_time: '2026-07-08T16:30:00+08:00',
      location: { name: '良渚文化艺术中心', address: '杭州市余杭区良渚街道良祥路1044号' },
      hosts: ['卢山(诗人)'],
      organizer: '良渚文化艺术中心',
      category: ['诗歌', '分享会'],
      tags: ['卢山', '诗集', '西北诗歌', '江南诗会'],
      description: '诗人卢山携新作大风喊我做客良渚文化艺术中心 与读者分享创作心得 西北的诗风吹入江南 在良渚这片古老土地上展开一场跨越地域的诗歌对话',
      fee: '免费(需预约)',
      registration_url: '',
      city: '杭州'
    },

    // ============================================
    // ★★★ 方所 Fangsuo（广州店）
    // ============================================
    {
      id: 'fangsuo-zhongshu-arendt-20260809',
      title: '人工智能时代的思与无思 ——《人的境况》《心智生活》新书分享会',
      time: '2026-08-09T14:00:00+08:00',
      end_time: '2026-08-09T16:00:00+08:00',
      location: { name: '方所（广州店）', address: '广州市天河区天河路383号太古汇MU35号' },
      hosts: ['仲树（《人的境况》《心智生活》译者，"独树不成林"播客主播）'],
      organizer: '方所',
      category: ['新书发布', '哲学', '政治哲学'],
      tags: ['汉娜·阿伦特', '人的境况', '心智生活', '理想国', '政治哲学', '思考与行动'],
      description: '当人工智能能够快速生成答案、处理信息，甚至参与创作，我们是否正在把"思考"也交给机器？汉娜·阿伦特始终认为，思考不是为了获得标准答案，而是为了保持判断、行动与承担责任的能力。《人的境况》重新审视劳动、工作与行动，追问人在现代世界中的位置；《心智生活》则深入探讨思考、意志与判断，提醒我们：真正的危险，并非无知，而是停止思考。在AI不断重塑世界的今天，重新阅读阿伦特，也是在重新思考：什么才是真正属于人的能力。',
      fee: '免费（需报名，7月27日15:00开放报名）',
      registration_url: '',
      city: '广州',
      source: '微博@方所广州店'
    }
  ],

  onLaunch() {
    console.log('🚀 城市人文日历 启动');
    this.loadFavorites();
    this.initCloud();
  },

  // ====== 云开发初始化 ======
  initCloud() {
    if (!wx.cloud) {
      console.warn('⚠️ 当前微信版本不支持云开发，使用本地数据');
      this.useFallbackData();
      return;
    }

    wx.cloud.init({
      env: 'cloud1-d4gfqy3l3f4c767e6',
      traceUser: true,
    });

    this.globalData.cloudReady = true;
    console.log('✅ 云开发初始化成功');
    this.loadFromCloud();
  },

  // ====== 数据加载策略 ======

  loadFromCloud(options) {
    var self = this;
    options = options || {};

    if (!this.globalData.cloudReady) {
      console.log('云未就绪，尝试缓存...');
      this.loadFromCache();
      return;
    }

    console.log('📡 正在从云端获取活动数据...');

    wx.cloud.callFunction({
      name: 'getEvents',
      data: {
        city: options.city || this.globalData.currentCity,
        filter: options.filter || 'all',
        organizer: options.organizer || 'all',
        category: options.category || 'all',
        page: 1,
        pageSize: 100,
      },
      success: function(res) {
        console.log('☁️ 云端响应:', res.result);

        if (res.result && res.result.code === 0 && res.result.data.events.length > 0) {
          self.onDataLoaded(res.result.data.events, 'cloud');

          if (res.result.data.organizers && res.result.data.organizers.length > 0) {
            // 🎯 前端强制按优先级排序（不依赖云函数）
            var ORG_PRIORITY = {
              '理想国': 1, '单向空间': 2, '三联韬奋书店': 3,
              '三联书店': 3, '方所': 4, 'UCCA尤伦斯当代艺术中心': 5,
              'UCCA': 5, 'UCCA Edge': 5, 'PAGEONE': 6, 'SKP RDV': 7,
              '建投书局': 8, '中信书店': 9, '首都图书馆': 10,
              '中华书局': 11, '中间美术馆': 12
            };
            var sortedOrgs = res.result.data.organizers.slice().sort(function(a, b) {
              return (ORG_PRIORITY[a] || 99) - (ORG_PRIORITY[b] || 99);
            });
            self.globalData.organizers = sortedOrgs;
          }

          self.saveToCache(res.result.data.events);
        } else {
          console.log('云端返回空数据，尝试缓存...');
          self.loadFromCache();
        }
      },
      fail: function(err) {
        console.error('❌ 云端请求失败:', err);
        self.loadFromCache();
      }
    });
  },

  loadFromCache() {
    try {
      var cached = wx.getStorageSync('cached_events');
      var cacheTime = wx.getStorageSync('cache_time');

      if (cached && Array.isArray(cached) && cached.length > 0) {
        var now = Date.now();
        var maxAge = 2 * 60 * 60 * 1000;

        if (cacheTime && (now - cacheTime) < maxAge) {
          console.log('📦 使用缓存数据 (' + cached.length + ' 条)');
          this.onDataLoaded(cached, 'cache');
          return;
        } else {
          console.log('⏰ 缓存已过期');
        }
      }
    } catch (e) {
      console.error('读取缓存失败:', e);
    }

    this.useFallbackData();
  },

  useFallbackData() {
    console.log('🛡️ 使用内置兜底数据 (' + this._FALLBACK_EVENTS.length + ' 条)');
    this.onDataLoaded(this._FALLBACK_EVENTS, 'fallback');
  },

  onDataLoaded(events, source) {
    this.globalData.events = events || [];
    this.globalData.dataSource = source;
    this.globalData.lastUpdateTime = new Date().toISOString();

    console.log('✅ 数据加载完成: ' + events.length + ' 条 [来源: ' + source + ']');

    if (this.dataReadyCallback) {
      this.dataReadyCallback(events, source);
    }
  },

  saveToCache(events) {
    try {
      wx.setStorageSync('cached_events', events);
      wx.setStorageSync('cache_time', Date.now());
    } catch (e) {
      console.error('保存缓存失败:', e);
    }
  },

  // ====== 收藏功能 ======

  loadFavorites() {
    try {
      const favorites = wx.getStorageSync('favorites') || [];
      this.globalData.favorites = favorites;
    } catch (e) {
      this.globalData.favorites = [];
    }
  },

  saveFavorites() {
    try {
      wx.setStorageSync('favorites', this.globalData.favorites);
    } catch (e) {
      console.error('Failed to save favorites:', e);
    }
  },

  toggleFavorite(eventId) {
    const index = this.globalData.favorites.indexOf(eventId);
    if (index > -1) {
      this.globalData.favorites.splice(index, 1);
    } else {
      this.globalData.favorites.push(eventId);
    }
    this.saveFavorites();
    return this.globalData.favorites.includes(eventId);
  },

  isFavorite(eventId) {
    return this.globalData.favorites.includes(eventId);
  },

  // ====== 数据筛选 ======

  getFilteredEvents(filter, organizer, category) {
    let events = this.globalData.events;
    var currentCity = this.globalData.currentCity || '北京';

    console.log(`[filter] 输入: ${events.length}条, 当前城市: ${currentCity}`);

    // 城市筛选
    events = events.filter(function(e) {
      return (e.city || '北京') === currentCity;
    });

    console.log(`[filter] 城市过滤后: ${events.length}条`);

    if (filter === 'weekend') {
      const now = new Date();
      events = events.filter(function(e) {
        var d = new Date(e.time);
        var day = d.getDay();
        var diff = Math.ceil((d - now) / (1000 * 60 * 60 * 24));
        return (day === 0 || day === 6) && diff >= 0 && diff <= 7;
      });
    } else if (filter === 'today') {
      var today = new Date().toISOString().split('T')[0];
      events = events.filter(function(e) { return e.time.startsWith(today); });
    } else if (filter === 'upcoming') {
      var now2 = new Date();
      events = events.filter(function(e) { return new Date(e.time) >= now2; });
    }

    if (organizer && organizer !== 'all') {
      events = events.filter(function(e) { return e.organizer === organizer; });
    }

    if (category && category !== 'all') {
      events = events.filter(function(e) { return e.category && e.category.indexOf(category) > -1; });
    }

    // 🎯 排序规则（v4.0）：
    //   1. 所有未开始的活动排在已结束活动之前
    //   2. 未开始的活动：时间越早（即将开始）排越前（升序）
    //   3. 已结束的活动：时间越靠近现在（最近结束）排越前（降序）
    var now = new Date();

    events.sort(function(a, b) {
      var aTime = new Date(a.time);
      var bTime = new Date(b.time);
      var aEnded = (a.status === 'ended') || aTime < now;
      var bEnded = (b.status === 'ended') || bTime < now;

      // 规则1: 未开始 > 已结束
      if (!aEnded && bEnded) return -1;
      if (aEnded && !bEnded) return 1;

      // 规则2&3: 同状态内按时间排序
      if (!aEnded && !bEnded) {
        // 未开始：时间升序（即将开始的在前）
        return aTime - bTime;
      } else {
        // 已结束：时间降序（最近结束的在前）
        return bTime - aTime;
      }
    });

    return events;
  },

  getEventById(eventId) {
    var events = this.globalData.events;
    for (var i = 0; i < events.length; i++) {
      if (events[i].id === eventId) {
        return events[i];
      }
    }
    return null;
  },

  // ====== 城市切换 ======
  switchCity(cityName) {
    this.globalData.currentCity = cityName;

    this.globalData.cities.forEach(function(c) {
      c.active = c.name === cityName;
    });

    if (this.globalData.dataSource === 'cloud' && this.globalData.cloudReady) {
      this.loadFromCloud({ city: cityName });
    } else {
      this.loadFromCache();
    }
  }
});
