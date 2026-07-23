// pages/webview/webview.js
Page({
  data: {
    url: ''
  },

  onLoad(options) {
    if (options.url) {
      this.setData({ url: decodeURIComponent(options.url) });
    }
    if (options.title) {
      wx.setNavigationBarTitle({ title: decodeURIComponent(options.title) });
    }
  },

  onMessage(e) {
    // 接收 web-view 发来的消息
    console.log('webview message:', e.detail);
  },

  onLoad() {
    console.log('webview loaded');
  },

  onError(e) {
    console.error('webview error:', e);
    wx.showModal({
      title: '页面加载失败',
      content: '无法打开该链接，请稍后重试或复制链接在浏览器中打开。',
      showCancel: false
    });
  }
});
