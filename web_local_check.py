# -*- coding: utf-8 -*-
"""本地播放链路验证：加载 player.html，注入本地视频与倍速/音量 JS 并读回状态。

运行：py -3.9 web_local_check.py （离屏渲染，不弹窗）
"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS",
                      "--autoplay-policy=no-user-gesture-required")

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWebEngineCore import QWebEngineSettings

import qt_app


def main():
    app = QApplication(sys.argv)
    view = QWebEngineView()
    st = view.settings()
    st.setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)

    class Stub:
        video_path = qt_app.resource_path("demo_video.webm")

    from PySide6.QtWebEngineCore import QWebEngineProfile
    prof = QWebEngineProfile("check", view)
    handler = qt_app.make_scheme()(Stub(), view)
    prof.installUrlSchemeHandler(b"app", handler)
    view.setPage(type(view.page())(prof, view))
    state = {"done": False}

    def finish(msg):
        if state["done"]:
            return
        state["done"] = True
        print("RESULT:", msg)
        app.quit()

    def read_state(_=None):
        view.page().runJavaScript(
            "(function(){var v=document.querySelector('video');"
            "var info={src:(v.src||'').slice(-20),rate:v.playbackRate,"
            "paused:v.paused,t:v.currentTime,err:v.error?v.error.code:0,"
            "msg:v.error?v.error.message:'',dur:v.duration,"
            "canH264:v.canPlayType('video/mp4; codecs=\"avc1.42E01E\"'),"
            "canMp4:v.canPlayType('video/mp4'),"
            "vp8:v.canPlayType('video/webm; codecs=\"vp8\"'),"
            "vp9:v.canPlayType('video/webm; codecs=\"vp9\"'),"
            "theora:v.canPlayType('video/ogg; codecs=\"theora\"'),"
            "rs:v.readyState,ns:v.networkState,muted:v.muted,vol:v.volume,"
            "ap:navigator.userActivation?navigator.userActivation.hasBeenActive:null};"
            "var p=v.play();if(p&&p.catch)p.catch(function(e){info.playErr=String(e);});"
            "return JSON.stringify(info);})()",
            lambda r: after_state(r))

    def state_js():
        return ("(function(){var v=document.querySelector('video');"
                "return JSON.stringify({paused:v.paused,t:v.currentTime,"
                "err:v.error?v.error.code:0,rs:v.readyState});})()")

    results = {}

    def after_state(r):
        results["base"] = r
        QTimer.singleShot(1500, lambda: view.page().runJavaScript(
            state_js(), got_after))

    def got_after(r2):
        results["after"] = r2
        QTimer.singleShot(300, lambda: view.page().runJavaScript(
            qt_app.js_toggle_play(), got_p1))

    def got_p1(p1):
        results["p1"] = p1
        QTimer.singleShot(800, lambda: view.page().runJavaScript(
            state_js(), got_s1))

    def got_s1(s1):
        results["s1"] = s1
        QTimer.singleShot(300, lambda: view.page().runJavaScript(
            qt_app.js_toggle_play(), got_p2))

    def got_p2(p2):
        results["p2"] = p2
        QTimer.singleShot(800, lambda: view.page().runJavaScript(
            state_js(), got_s2))

    def got_s2(s2):
        finish("base=%s after=%s toggle1=%s pausedState=%s toggle2=%s resumeState=%s"
               % (results["base"], results["after"], results["p1"],
                  results["s1"], results["p2"], s2))

    def inject(_=None):
        view.page().runJavaScript(qt_app.js_src("app://local/video.webm"))
        view.page().runJavaScript(qt_app.js_rate(1.5))
        view.page().runJavaScript(qt_app.js_volume(0.8))
        QTimer.singleShot(2500, read_state)

    def on_load(ok):
        if ok:
            QTimer.singleShot(500, inject)
        else:
            finish("load-failed")

    view.loadFinished.connect(on_load)
    view.load(QUrl("app://local/player.html"))
    QTimer.singleShot(30000, lambda: finish("global-timeout"))
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
