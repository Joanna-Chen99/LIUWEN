Page({
  data: {
    agreed: false
  },

  onShow() {
    // 检查是否已同意过
    const agreed = wx.getStorageSync('user_agreed')
    if (agreed) {
      wx.switchTab({
        url: '/pages/index/index'
      })
    }
  },

  toggleCheck() {
    this.setData({
      agreed: !this.data.agreed
    })
  },

  goPrivacy() {
    wx.navigateTo({
      url: '/pages/privacy/privacy'
    })
  },

  goAgreement() {
    wx.navigateTo({
      url: '/pages/agreement/agreement'
    })
  },

  startApp() {
    if (!this.data.agreed) return

    wx.setStorageSync('user_agreed', true)
    wx.setStorageSync('agree_time', new Date().toISOString())

    wx.switchTab({
      url: '/pages/index/index'
    })
  }
})
