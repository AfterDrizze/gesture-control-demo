# -*- coding: utf-8 -*-
"""
前端层独立自测（组员二）—— 只验证网页界面，不依赖摄像头、算法、后端。

运行：python selftest_frontend.py
做法：脚本会打开 webui/index.html，并注入一组假 state/hud 数据与播放器控制调用，
      你只需看界面是否正确变化、中文是否正常、按钮是否有响应。
      若 webui/index.html 不存在，脚本会用内置的 demo.html 演示同样的调用。

提示：本脚本依赖 PySide6 的 QtWebEngine（原型的依赖里已包含）。若无 GUI 环境，
      可直接用浏览器打开网页，在控制台手动执行下面"假数据"一段的 JS。
"""
import os
import sys
import json

_HERE = os.path.dirname(os.path.abspath(__file__))

# 假数据：与 CONTRACT.md 契约 C 的结构完全一致
FAKE_STATE = {
    "page": 3, "scene": "演示翻页", "playing": True, "muted": False,
    "volume": 65, "rate": 1.25, "timerRunning": True, "timerSec": 92.0,
}
FAKE_HUD = {
    "primary": "ok", "secondary": "open_palm", "action": "播放/暂停",
    "protect": "就绪", "fps": 29.7,
}
CALLS = [
    "window.gestureUI.setState(%s);" % json.dumps(FAKE_STATE, ensure_ascii=False),
    "window.gestureUI.setHud(%s);" % json.dumps(FAKE_HUD, ensure_ascii=False),
    "window.gestureUI.setVolume(80);",
    "window.gestureUI.setRate(1.5);",
]

# 内置最小演示页：前端还没做网页时，用它验证接口调用方式
DEMO_HTML = """<!doctype html><html lang="zh"><head><meta charset="utf-8">
<title>gestureUI 接口演示</title><style>
body{font-family:system-ui;margin:24px;background:#12151b;color:#eaeef5}
.card{background:#1d2330;padding:16px 20px;border-radius:12px;margin:12px 0}
b{color:#57d6a8} .k{color:#8fa3bf}
</style></head><body>
<h2>gestureUI 接口演示桩</h2>
<div class="card" id="hud">HUD：等待 setHud()</div>
<div class="card" id="state">场景：等待 setState()</div>
<script>
window.gestureUI = {
  setState: function(s){ document.getElementById('state').innerHTML =
    '<b>场景</b> '+s.scene+' · 第 '+s.page+' 页 · 音量 '+s.volume+' · '+s.rate+'x'; },
  setHud: function(h){ document.getElementById('hud').innerHTML =
    '<b>HUD</b> 主手势 '+h.primary+' · 动作 '+h.action+' · 防误触 '+h.protect+' · '+h.fps+'fps'; },
  togglePlay: function(){ console.log('togglePlay'); },
  seek: function(d){ console.log('seek', d); },
  setVolume: function(v){ console.log('setVolume', v); },
  setRate: function(v){ console.log('setRate', v); },
  loadVideo: function(u){ console.log('loadVideo', u); }
};
</script></body></html>"""


def find_page():
    for name in ("webui/index.html", "index.html", "player.html"):
        p = os.path.join(_HERE, name)
        if os.path.exists(p):
            return p
    demo = os.path.join(_HERE, "demo.html")
    if not os.path.exists(demo):
        with open(demo, "w", encoding="utf-8") as f:
            f.write(DEMO_HTML)
    print("  （未找到 webui/index.html，使用内置 demo.html 演示接口调用）")
    return demo


def main():
    print("=" * 64)
    print("前端层自测 · 网页接口 gestureUI")
    print("=" * 64)
    page = find_page()
    print("  打开页面：", page)
    print("\n  将依次注入以下调用（请在界面上核对变化）：")
    for c in CALLS:
        print("   ", c)

    try:
        from PySide6.QtWidgets import QApplication
        from PySide6.QtWebEngineWidgets import QWebEngineView
        from PySide6.QtCore import QUrl, QTimer
    except ImportError:
        print("\n  [提示] 无 PySide6/QtWebEngine，请用浏览器打开上面的页面，")
        print("         在开发者控制台粘贴执行上面 4 行 JS 即可完成自测。")
        return 0

    app = QApplication.instance() or QApplication(sys.argv)
    view = QWebEngineView()
    view.setWindowTitle("前端自测 · gestureUI")
    view.resize(1100, 700)
    view.load(QUrl.fromLocalFile(page))

    def inject():
        js = "\n".join(CALLS)
        view.page().runJavaScript(js)
        print("\n  [OK] 已注入假数据与播放器调用，请查看窗口界面。")

    QTimer.singleShot(900, inject)
    view.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
