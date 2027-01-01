;(function () {
  try {
    var saved = localStorage.getItem('mousehole.theme')
    var theme = saved === 'dark' || saved === 'light' ? saved : 'light'
    document.documentElement.setAttribute('data-theme', theme)
    var meta = document.querySelector('meta[name="theme-color"]')
    if (meta) meta.setAttribute('content', theme === 'dark' ? '#131720' : '#f6f5f1')
  } catch (e) {}
})()
