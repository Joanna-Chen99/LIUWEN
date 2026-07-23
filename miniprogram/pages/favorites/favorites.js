// pages/favorites/favorites.js
const app = getApp();

Page({
  data: {
    favorites: []
  },

  onShow() {
    this.loadFavorites();
  },

  loadFavorites() {
    const favoriteIds = app.globalData.favorites;
    const events = app.globalData.events;
    
    const favoriteEvents = favoriteIds
      .map(id => events.find(e => e.id === id))
      .filter(e => e !== undefined)
      .sort((a, b) => new Date(a.time) - new Date(b.time))
      .map(event => {
        const d = new Date(event.time);
        return {
          ...event,
          timeStr: `${d.getMonth()+1}月${d.getDate()}日 ${this.formatTime(d)}`
        };
      });

    this.setData({ favorites: favoriteEvents });
  },

  formatTime(date) {
    const h = date.getHours().toString().padStart(2, '0');
    const m = date.getMinutes().toString().padStart(2, '0');
    return `${h}:${m}`;
  },

  removeFavorite(e) {
    const id = e.currentTarget.dataset.id;
    app.toggleFavorite(id);
    this.loadFavorites();
    
    wx.showToast({
      title: '已取消收藏',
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

  goHome() {
    wx.switchTab({
      url: '/pages/index/index'
    });
  }
});
