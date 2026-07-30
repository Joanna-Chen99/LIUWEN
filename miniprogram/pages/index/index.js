// pages/index/index.js — 首页（Phase 2: 云开发版）
const app = getApp();

Page({
  data: {
    weekDays: [],
    filteredEvents: [],
    organizers: [],
    cities: [],
    currentCity: '北京',
    currentFilter: 'all',
    selectedOrganizer: 'all',
    selectedDate: null,
    // 新增：加载状态和数据来源显示
    loading: true,
    dataSource: '',
    dataSourceLabel: '',
    lastUpdateText: '',
    refreshing: false,
  },

  onLoad() {
    this.initCalendar();

    // 设置初始 UI 状态
    this.setData({
      organizers: app.globalData.organizers,
      cities: app.globalData.cities,
      currentCity: app.globalData.currentCity,
      dataSource: app.globalData.dataSource,
      dataSourceLabel: this._getDataSourceLabel(app.globalData.dataSource),
    });

    // 注册数据就绪回调
    var self = this;
    app.dataReadyCallback = function(events, source) {
      self._onDataReady(events, source);
    };

    // 如果数据已经加载完成（云响应很快的情况），直接渲染
    if (app.globalData.events && app.globalData.events.length > 0) {
      this.applyFilters();
      this.setData({ loading: false });
    }
  },

  onShow() {
    // 每次显示时刷新收藏状态
    if (!this.data.loading) {
      this.applyFilters();
    }
  },

  onPullDownRefresh() {
    this.setData({ refreshing: true });

    // 强制从云端刷新（忽略缓存）
    if (app.globalData.cloudReady) {
      app.loadFromCloud({
        city: this.data.currentCity,
        filter: this.data.currentFilter,
        organizer: this.data.selectedOrganizer,
      });
    }

    // 设置超时停止下拉动画
    setTimeout(() => {
      this.setData({ refreshing: false });
      wx.stopPullDownRefresh();
    }, 3000);
  },

  /**
   * 数据就绪回调处理
   */
  _onDataReady(events, source) {
    console.log('[index] 数据就绪:', events.length, '条, 来源:', source);

    // 🔍 调试：打印前3条数据的关键字段
    if (events && events.length > 0) {
      console.log('[index] 🔍 前3条数据字段检查:');
      for (let i = 0; i < Math.min(3, events.length); i++) {
        const e = events[i];
        console.log(`  [${i+1}] city=${e.city || '❌空'} | time=${e.time || '❌空'} | organizer=${e.organizer || '❌空'}`);
        console.log(`       title=${(e.title || '').substring(0, 40)}`);
      }
    }

    this.setData({
      loading: false,
      refreshing: false,
      dataSource: source,
      dataSourceLabel: this._getDataSourceLabel(source),
      lastUpdateText: this._formatLastUpdate(app.globalData.lastUpdateTime),
    });

    // 更新机构列表（如果云端返回了新的）
    if (app.globalData.organizers !== this.data.organizers) {
      this.setData({ organizers: app.globalData.organizers });
    }

    this.initCalendar();
    this.applyFilters();

    wx.stopPullDownRefresh();
  },

  _getDataSourceLabel(source) {
    const labels = {
      'cloud': '☁️ 云端实时',
      'cache': '📦 本地缓存',
      'fallback': '🛡️ 内置数据'
    };
    return labels[source] || '';
  },

  _formatLastUpdate(isoStr) {
    if (!isoStr) return '';
    try {
      const d = new Date(isoStr);
      const h = d.getHours().toString().padStart(2, '0');
      const m = d.getMinutes().toString().padStart(2, '0');
      return `更新于 ${h}:${m}`;
    } catch {
      return '';
    }
  },

  initCalendar() {
    const days = [];
    const today = new Date();
    const weekdays = ['日', '一', '二', '三', '四', '五', '六'];

    for (let i = -2; i < 9; i++) {
      const d = new Date(today);
      d.setDate(d.getDate() + i);

      const dateStr = d.toISOString().split('T')[0];
      const dayEvents = (app.globalData.events || []).filter(e =>
        e.time.startsWith(dateStr) && e.status !== 'ended'
      );

      days.push({
        date: dateStr,
        day: d.getDate(),
        weekday: weekdays[d.getDay()],
        isToday: i === 0,
        isWeekend: d.getDay() === 0 || d.getDay() === 6,
        hasEvent: dayEvents.length > 0
      });
    }

    this.setData({ weekDays: days });
  },

  applyFilters() {
    let events = app.getFilteredEvents(
      this.data.currentFilter,
      this.data.selectedOrganizer,
      'all'
    );

    // 🔍 调试：打印过滤结果
    console.log(`[index] 🔍 过滤后: ${events.length}条 (城市=${this.data.currentCity}, 筛选=${this.data.currentFilter}, 机构=${this.data.selectedOrganizer})`);

    const now = new Date();

    events = events.map(event => {
      const d = new Date(event.time);
      const timeStr = `${d.getMonth()+1}月${d.getDate()}日 ${this.formatTime(d)}`;
      // 🆕 检测是否已结束
      const isEnded = (event.status === 'ended') || (d < now);
      return {
        ...event,
        timeStr,
        isEnded: isEnded,  // 用于前端显示【已结束】标签
        hostsStr: event.hosts ? event.hosts.slice(0, 3).join(' / ') + (event.hosts.length > 3 ? ' 等' : '') : '',
        isFavorited: app.isFavorite(event.id)
      };
    });

    this.setData({ filteredEvents: events });
  },

  formatTime(date) {
    const h = date.getHours().toString().padStart(2, '0');
    const m = date.getMinutes().toString().padStart(2, '0');
    return `${h}:${m}`;
  },

  onFilterTap(e) {
    const filter = e.currentTarget.dataset.filter;
    this.setData({ currentFilter: filter });
    this.applyFilters();
  },

  onOrganizerTap(e) {
    const organizer = e.currentTarget.dataset.organizer;
    this.setData({ selectedOrganizer: organizer });
    this.applyFilters();
  },

  onCityTap(e) {
    const city = e.currentTarget.dataset.city;

    this.setData({
      currentCity: city,
      selectedOrganizer: 'all',
      loading: true  // 切换城市时显示加载状态
    });

    // 使用全局方法切换城市（会触发云端重载）
    app.switchCity(city);
    wx.showToast({ title: `已切换到${city}`, icon: 'none', duration: 1000 });
  },

  onDateTap(e) {
    const date = e.currentTarget.dataset.date;
    const now = new Date();

    let events = (app.globalData.events || [])
      .filter(e => e.time.startsWith(date))
      .sort((a, b) => {
        // 排序规则：未开始 > 已结束
        const aTime = new Date(a.time);
        const bTime = new Date(b.time);
        const aEnded = (a.status === 'ended') || aTime < now;
        const bEnded = (b.status === 'ended') || bTime < now;

        if (!aEnded && bEnded) return -1;
        if (aEnded && !bEnded) return 1;

        // 未开始：时间升序（即将开始的在前）
        if (!aEnded && !bEnded) return aTime - bTime;
        // 已结束：时间降序（最近结束的在前）
        return bTime - aTime;
      })
      .map(event => {
        const d = new Date(event.time);
        return {
          ...event,
          timeStr: `${d.getMonth()+1}月${d.getDate()}日 ${this.formatTime(d)}`,
          isEnded: (event.status === 'ended') || (d < now),
          hostsStr: event.hosts ? event.hosts.slice(0, 3).join(' / ') + (event.hosts.length > 3 ? ' 等' : '') : '',
          isFavorited: app.isFavorite(event.id)
        };
      });

    this.setData({ filteredEvents: events });
  },

  toggleFavorite(e) {
    const id = e.currentTarget.dataset.id;
    const isFav = app.toggleFavorite(id);

    const events = this.data.filteredEvents.map(ev => {
      if (ev.id === id) {
        return { ...ev, isFavorited: isFav };
      }
      return ev;
    });

    this.setData({ filteredEvents: events });

    wx.showToast({
      title: isFav ? '已收藏' : '已取消',
      icon: 'success',
      duration: 1000
    });
  },

  goToDetail(e) {
    const id = e.currentTarget.dataset.id;
    wx.navigateTo({
      url: `/pages/detail/detail?id=${id}`
    });
  },

  onShareAppMessage() {
    return {
      title: `城市人文日历 · ${this.data.currentCity}文艺活动`,
      path: '/pages/index/index'
    };
  }
});
