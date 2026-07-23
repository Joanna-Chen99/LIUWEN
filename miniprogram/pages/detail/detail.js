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

        this.setData({
          event,
          timeRange,
          isFavorited: app.isFavorite(event.id),
          inCalendar,
          autoAddCalendar,
          hasRegistration
        });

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
