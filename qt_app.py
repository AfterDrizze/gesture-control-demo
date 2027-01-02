# -*- coding: utf-8 -*-
"""Qt 集成层：手势控制无接触演示 / 网页呈现版（webui/index.html）。

运行：py -3.9 qt_app.py [--no-web] [--camera 0] [--video 路径]

界面分工：
- 左侧摄像头骨架与亮度明暗：Qt 绘制（CameraLabel），前端不碰；
- 右侧被控场景 + 顶部状态栏 + 底部控制/合成手型按钮：webui/index.html；
- 集成层通过 window.gestureUI（契约 C）注入状态，并通过 QWebChannel
  监听 gestureSynth / gestureUIReady 两个网页事件。

手势控制（展示映射表 QT_GESTURE_MAP + 集成层扩展）：
- OK 手势（稳定 12 帧 + 冷却）=> 打开本地视频并播放；
- 握拳 => 播放 / 暂停切换；
- 剪刀手 => 演讲计时 开始 / 停止；
- 张掌向右挥 => 幻灯片下一页（稳定 12 帧 + 右移阈值 + 2 秒冷却，防误触）；
- 张掌 => 恢复 1.0 倍速；
- 张掌基础上单独弯曲：食指=0.5x  中指=0.75x  无名指=1.25x  小指=1.5x；
- 单竖拇指：水平移动 => 拖动进度条（右快进 / 左快退）；
- 单竖食指 / 食指向下：垂直移动 => 调亮度；
- 单竖中指：垂直移动 => 调音量。

无网络 / 无摄像头时可用 --no-web 或网页底部合成手型按钮演示全部控制链路。
"""
import argparse
import json
import os
import sys
import time

import cv2
import numpy as np
from PySide6.QtCore import Qt, QTimer, QUrl, QPoint, QObject, Slot
from PySide6.QtGui import QImage, QPixmap, QPainter, QColor, QPen, QFont
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QHBoxLayout,
                               QVBoxLayout, QLabel, QPushButton, QSlider,
                               QProgressBar, QStackedWidget, QTextEdit,
                               QFileDialog)

from gesture_core import classify_v2, continuous_direction, make_hand, palm_horizontal
from controller import GestureDecisionEngine, QT_GESTURE_MAP
from scenes import SLIDES
from ui import draw_text
from main import CONNECTIONS

GESTURE_CN_V2 = {
    "ok": "OK", "thumb_up": "竖拇指", "index_up": "竖食指",
    "index_down": "食指朝下", "middle_up": "竖中指", "open_palm": "张掌",
    "fist": "握拳", "victory": "剪刀手", "unknown": "未识别",
    "bend_index": "弯食指0.5x", "bend_middle": "弯中指0.75x",
    "bend_ring": "弯无名指1.25x", "bend_pinky": "弯小指1.5x",
}
RATE_ACTIONS = {"rate_050": 0.5, "rate_075": 0.75, "rate_100": 1.0,
                "rate_125": 1.25, "rate_150": 1.5}
ACTION_CN = {
    "open_local_video": "打开本地视频", "play_pause": "播放/暂停",
    "timer_toggle": "计时启停", "next_page": "下一页", "prev_page": "上一页",
    "rate_050": "0.5x", "rate_075": "0.75x", "rate_100": "1.0x",
    "rate_125": "1.25x", "rate_150": "1.5x",
}

# 网页 -> Python 桥接脚本：等 qrc 里的 qwebchannel.js 就绪后绑定两个事件
BRIDGE_JS = r"""
(function(){
  var tries = 0;
  function bind(){
    if (++tries > 50) return;
    if (!window.QWebChannel || !window.qt || !window.qt.webChannelTransport){
      setTimeout(bind, 40); return;
    }
    new QWebChannel(window.qt.webChannelTransport, function(ch){
      var b = ch.objects.pyBridge;
      if (!b) return;
      window.addEventListener("gestureUIReady", function(){ b.onReady(); });
      window.addEventListener("gestureSynth", function(e){
        if (e && e.detail && e.detail.shape) b.onSynth(String(e.detail.shape));
      });
      b.onReady();
    });
  }
  bind();
})();
"""

# 网页合成按钮已自行更新前端状态，Python 读取一次快照，避免下次 state 注入把网页状态覆盖回去
SNAPSHOT_JS = r"""
(function(){
  function sec(s){var m=/(\d+):(\d+)/.exec(s||'');return m?(+m[1])*60+(+m[2]):0;}
  var g=function(id){var e=document.getElementById(id);return e?e.textContent:'';};
  var p=document.getElementById('pill-timer');
  return JSON.stringify({
    page: parseInt(g('slide-no'),10)||1,
    scene: g('scene-name')||'演示翻页',
    playing: g('st-playing')==='是',
    muted: g('st-muted')==='是',
    volume: parseInt(g('st-volume'),10)||0,
    rate: parseFloat(g('st-rate'))||1.0,
    timerRunning: !!p && p.className.indexOf('on')>=0,
    timerSec: sec(g('st-timer'))
  });
})()
"""


def resource_path(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def make_scheme():
    """自定义 app:// scheme：网页与视频都以流方式提供，避免 file:// 安全拦截。"""
    from PySide6.QtWebEngineCore import (QWebEngineUrlScheme,
                                         QWebEngineUrlSchemeHandler)
    from PySide6.QtCore import QBuffer, QByteArray

    class Handler(QWebEngineUrlSchemeHandler):
        def __init__(self, win, parent):
            super().__init__(parent)
            self.win = win

        def requestStarted(self, job):
            name = job.requestUrl().fileName()
            if name == "index.html":
                with open(resource_path(os.path.join("webui", "index.html")), "rb") as f:
                    data = f.read()
                mime = b"text/html"
            elif name == "player.html":
                with open(resource_path("player.html"), "rb") as f:
                    data = f.read()
                mime = b"text/html"
            elif name in ("video.mp4", "video.webm"):
                try:
                    with open(self.win.video_path, "rb") as f:
                        data = f.read()
                except OSError:
                    job.fail(QWebEngineUrlSchemeHandler.ErrorFailed)
                    return
                mime = b"video/webm" if name.endswith("webm") else b"video/mp4"
            else:
                job.fail(QWebEngineUrlSchemeHandler.ErrorFailed)
                return
            buf = QBuffer(job)
            buf.setData(QByteArray(data))
            buf.open(QBuffer.ReadOnly)
            job.reply(mime, buf)

    scheme = QWebEngineUrlScheme(b"app")
    scheme.setSyntax(QWebEngineUrlScheme.Syntax.HostAndPort)
    scheme.setDefaultPort(0)
    scheme.setFlags(QWebEngineUrlScheme.Flags(0x1 | 0x4))  # Secure|LocalAccessAllowed
    QWebEngineUrlScheme.registerScheme(scheme)
    return Handler


def js_call(method, *args):
    """按契约 C 调用 window.gestureUI 的方法。"""
    parts = ",".join(json.dumps(a, ensure_ascii=False) for a in args)
    return ("if(window.gestureUI&&typeof window.gestureUI.%s==='function')"
            "{window.gestureUI.%s(%s);}" % (method, method, parts))


class WebBridge(QObject):
    """网页回调入口：只接收合成手型点击与就绪通知，不直接改网页 DOM。"""

    def __init__(self, win):
        super().__init__(win)
        self.win = win

    @Slot(str)
    def onSynth(self, shape):
        self.win.inject_synth(shape, from_web=True)

    @Slot()
    def onReady(self):
        self.win.on_web_ready()


class CameraLabel(QLabel):
    """摄像头视图：镜像视频 + 21 关键点骨架 + 手势标签 + 掌心光标 + 亮度明暗。"""

    def __init__(self):
        super().__init__()
        self.setMinimumSize(360, 270)
        self.setStyleSheet("background:#202020;")
        self._pixmap = None
        self._lm = None
        self._gesture = "无手"
        self._cursor = None
        self._brightness = 80

    def set_frame(self, bgr, lm, gesture, cursor):
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb.shape
        self._pixmap = QPixmap.fromImage(
            QImage(rgb.data, w, h, ch * w, QImage.Format_RGB888).copy())
        self._lm, self._gesture, self._cursor = lm, gesture, cursor
        self.update()

    def paintEvent(self, ev):
        p = QPainter(self)
        if self._pixmap:
            scaled = self._pixmap.scaled(self.size(), Qt.KeepAspectRatio,
                                       Qt.SmoothTransformation)
            x = (self.width() - scaled.width()) // 2
            y = (self.height() - scaled.height()) // 2
            p.drawPixmap(x, y, scaled)
            if self._lm:
                pts = [QPoint(x + int(px * scaled.width()),
                              y + int(py * scaled.height())) for px, py in self._lm]
                p.setPen(QPen(QColor(0, 255, 0), 2))
                for a, b in CONNECTIONS:
                    p.drawLine(pts[a], pts[b])
                for pt in pts:
                    p.drawEllipse(pt, 3, 3)
            if self._cursor:
                cx, cy = self._cursor
                p.setPen(QPen(QColor(0, 220, 255), 3))
                p.drawEllipse(QPoint(x + int(cx * scaled.width()),
                                     y + int(cy * scaled.height())), 14, 14)
            p.setPen(QColor(255, 255, 255))
            p.setFont(QFont("Microsoft YaHei", 12))
            p.drawText(12, 26, "手势：" + self._gesture)
        alpha = int((100 - self._brightness) * 2.0)
        if alpha > 0:
            p.fillRect(self.rect(), QColor(0, 0, 0, min(200, alpha)))
        p.end()


class MainWindow(QMainWindow):
    def __init__(self, camera_id, use_web, video_path=None):
        super().__init__()
        self.setWindowTitle("手势控制无接触演示系统 · 网页呈现版")
        self.setMinimumSize(920, 600)
        self.engine = GestureDecisionEngine(stable_frames=12, cooldown=2.0,
                                            require_confirm=False,
                                            gesture_map=QT_GESTURE_MAP)
        self.brightness = 80
        self.volume = 65
        self.rate = 1.0
        self.smooth = {}
        self._synth = None
        self._synth_until = 0.0
        self._synth_lm = None
        self._synth_via_web = False
        self._web_demo_until = 0.0
        self._web = None
        self._bridge = None
        self._player_ready = False
        self._last_js = 0.0
        self._last_push = 0.0
        self._frame_ts = time.monotonic()
        self._fps = 0.0
        self._playing = False
        self._media_scene = False
        self._last_action = "—"
        self._protect = "稳定帧 0/12 · 冷却 2s"
        self.video_path = video_path or resource_path("demo_video.webm")
        self.timer_on = False
        self.timer_start = 0.0
        self.timer_accum = 0.0
        self.page = 0
        self._swipe_last = -1e9
        self._prev_lm = None

        central = QWidget()
        root = QHBoxLayout(central)
        left = QVBoxLayout()
        self.cam = CameraLabel()
        left.addWidget(self.cam, 1)
        self.status = QLabel("状态：等待手势")
        self.status.setFont(QFont("Microsoft YaHei", 11))
        left.addWidget(self.status)
        self.timer_label = QLabel("计时 00:00（剪刀手启停）")
        self.timer_label.setFont(QFont("Microsoft YaHei", 11))
        left.addWidget(self.timer_label)
        bar = QHBoxLayout()
        bar.addWidget(QLabel("亮度"))
        self.bright_bar = QProgressBar()
        self.bright_bar.setRange(20, 100)
        self.bright_bar.setValue(self.brightness)
        bar.addWidget(self.bright_bar)
        self.bright_label = QLabel(str(self.brightness))
        bar.addWidget(self.bright_label)
        bar.addWidget(QLabel("音量"))
        self.vol_slider = QSlider(Qt.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(self.volume)
        self.vol_slider.valueChanged.connect(self.on_vol_slider)
        bar.addWidget(self.vol_slider)
        self.rate_label = QLabel("倍速 1.00x")
        bar.addWidget(self.rate_label)
        left.addLayout(bar)
        root.addLayout(left, 1)

        right = QVBoxLayout()
        self.stack = QStackedWidget()
        # 以下两个页面仅作 --no-web / WebEngine 不可用时的降级，正常启动显示 webui
        self.placeholder = QTextEdit()
        self.placeholder.setReadOnly(True)
        self.placeholder.setHtml(
            "<h2>网页界面不可用</h2><p>请检查是否安装 PySide6-WebEngine，"
            "或直接打开 webui/index.html 预览。</p>")
        self.stack.addWidget(self.placeholder)
        self.slide_page = QWidget()
        sl = QVBoxLayout(self.slide_page)
        self.slide_title = QLabel()
        self.slide_title.setFont(QFont("Microsoft YaHei", 22, QFont.Bold))
        self.slide_body = QLabel()
        self.slide_body.setFont(QFont("Microsoft YaHei", 14))
        self.slide_body.setWordWrap(True)
        self.slide_foot = QLabel()
        self.slide_foot.setFont(QFont("Microsoft YaHei", 11))
        self.slide_idx = QLabel()
        sl.addWidget(self.slide_title)
        sl.addWidget(self.slide_body, 1)
        sl.addWidget(self.slide_foot)
        sl.addWidget(self.slide_idx)
        self.stack.addWidget(self.slide_page)
        self.update_slide()
        if use_web:
            try:
                from PySide6.QtWebEngineWidgets import QWebEngineView
                from PySide6.QtWebEngineCore import (QWebEngineProfile,
                                                     QWebEngineSettings)
                prof = QWebEngineProfile("gesture-local", self)
                self._handler = make_scheme()(self, self)
                prof.installUrlSchemeHandler(b"app", self._handler)
                self._web = QWebEngineView()
                self._web.setPage(type(self._web.page())(prof, self._web))
                st = self._web.settings()
                st.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True)
                st.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True)
                st.setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)
                self.stack.addWidget(self._web)
                self.stack.setCurrentWidget(self._web)
                self._install_web_channel()
            except Exception as e:  # WebEngine 缺失时退化为提示页
                self._web = None
                self.placeholder.append("<p>WebEngine 不可用：%s</p>" % e)
        right.addWidget(self.stack, 1)

        # 只保留网页没有的「选择本地视频」；播放器按钮与合成手型按钮均在网页内
        btns = QHBoxLayout()
        b_pick = QPushButton("选择本地视频")
        b_pick.clicked.connect(self.pick_video)
        btns.addWidget(b_pick)
        btns.addStretch(1)
        right.addLayout(btns)
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(90)
        right.addWidget(self.log)
        root.addLayout(right, 1)
        self.setCentralWidget(central)

        self.cap = cv2.VideoCapture(camera_id, cv2.CAP_DSHOW)
        self.hands = None
        if self.cap.isOpened():
            import mediapipe as mp
            self.hands = mp.solutions.hands.Hands(
                max_num_hands=1, min_detection_confidence=0.6,
                min_tracking_confidence=0.5)
        else:
            self.log_line("摄像头不可用，可用网页底部合成手型按钮演示")
        if self._web:
            self._web.loadFinished.connect(self.on_load_finished)
            self._web.load(QUrl("app://local/index.html"))
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(33)

    def _install_web_channel(self):
        try:
            from PySide6.QtWebChannel import QWebChannel
            from PySide6.QtWebEngineCore import QWebEngineScript
            channel = QWebChannel(self)
            self._bridge = WebBridge(self)
            channel.registerObject("pyBridge", self._bridge)
            self._web.page().setWebChannel(channel)
            script = QWebEngineScript()
            script.setSourceUrl(QUrl("qrc:/qtwebchannel/qwebchannel.js"))
            script.setInjectionPoint(QWebEngineScript.DocumentCreation)
            script.setWorldId(QWebEngineScript.MainWorld)
            self._web.page().scripts().insert(script)
        except Exception as e:
            self._bridge = None
            self.log_line("WebChannel 不可用，网页合成按钮仅前端演示：" + str(e))

    def log_line(self, text):
        self.log.append(time.strftime("%H:%M:%S ") + text)

    def inject_synth(self, shape, from_web=False):
        self._synth = shape
        self._synth_lm = None
        self._synth_until = time.monotonic() + 1.5
        self._synth_via_web = bool(from_web)
        if from_web:
            # 网页按钮已由前端执行动作，Python 只画摄像头骨架并同步镜像状态
            self._web_demo_until = self._synth_until
            self.sync_from_web()

    def sync_from_web(self):
        if not (self._web and self._player_ready):
            return

        def _apply(r):
            try:
                s = json.loads(r) if isinstance(r, str) else r
            except (ValueError, TypeError):
                return
            self.page = max(0, int(s.get("page", 1)) - 1)
            self._media_scene = "媒体" in str(s.get("scene", ""))
            self._playing = bool(s.get("playing", False))
            self.volume = int(s.get("volume", self.volume))
            self.rate = float(s.get("rate", self.rate))
            self.timer_on = bool(s.get("timerRunning", False))
            self.timer_accum = float(s.get("timerSec", 0.0))
            if self.timer_on:
                self.timer_start = time.monotonic()
            self.vol_slider.blockSignals(True)
            self.vol_slider.setValue(self.volume)
            self.vol_slider.blockSignals(False)
            self.bright_bar.setValue(self.brightness)
            self.bright_label.setText(str(self.brightness))
            self.rate_label.setText("倍速 %.2fx" % self.rate)

        self._web.page().runJavaScript(SNAPSHOT_JS, _apply)

    def on_web_ready(self):
        self._player_ready = True
        self.stack.setCurrentWidget(self._web)
        self.push_state()
        self.push_hud()
        # setState 只刷新显示，这里把音量与倍速真正同步到 <video> 元素
        self._web.page().runJavaScript(js_call("setVolume", self.volume))
        self._web.page().runJavaScript(js_call("setRate", self.rate))

    def push_state(self):
        """按契约 C 注入 8 字段状态。"""
        if not (self._web and self._player_ready):
            return
        title = SLIDES[self.page][0] if self.page < len(SLIDES) else "演示翻页"
        state = {
            "page": self.page + 1,
            "scene": "媒体控制" if self._media_scene else str(title),
            "playing": self._playing,
            "muted": False,
            "volume": int(self.volume),
            "rate": float(self.rate),
            "timerRunning": self.timer_on,
            "timerSec": self.timer_accum + (
                time.monotonic() - self.timer_start if self.timer_on else 0.0),
        }
        self._web.page().runJavaScript(js_call("setState", state))

    def push_hud(self, gesture="unknown"):
        """按契约 C 注入 5 字段状态栏。"""
        if not (self._web and self._player_ready):
            return
        hud = {
            "primary": gesture if gesture in GESTURE_CN_V2 else "unknown",
            "secondary": "unknown",
            "action": self._last_action,
            "protect": self._protect,
            "fps": round(self._fps, 1),
        }
        self._web.page().runJavaScript(js_call("setHud", hud))

    def on_vol_slider(self, v):
        self.volume = v
        self.push_volume()

    def push_volume(self):
        if self._web and self._player_ready:
            self._web.page().runJavaScript(js_call("setVolume", self.volume))

    def set_rate(self, r):
        self.rate = r
        self.rate_label.setText("倍速 %.2fx" % r)
        if self._web and self._player_ready:
            self._web.page().runJavaScript(js_call("setRate", r))
        self._last_action = "倍速 %.2fx" % r
        self.log_line("倍速 => %.2fx" % r)

    def pick_video(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择本地视频", "", "视频文件 (*.mp4 *.avi *.mkv *.mov *.webm)")
        if path:
            self.video_path = path
            self.log_line("已选择视频：" + os.path.basename(path))
            if self._player_ready:
                self.open_local_video()

    def open_local_video(self):
        if not self._web:
            self.log_line("无内嵌浏览器（--no-web），跳过播放")
            return
        self.stack.setCurrentWidget(self._web)
        if not os.path.exists(self.video_path):
            self.log_line("视频文件不存在：" + self.video_path)
            return
        ext = os.path.splitext(self.video_path)[1].lower()
        name = "video.webm" if ext == ".webm" else "video.mp4"
        self._media_scene = True
        self._playing = True
        self._last_action = ACTION_CN["open_local_video"]
        self._web.page().runJavaScript(js_call("loadVideo", "app://local/" + name))
        if ext not in (".webm",):
            self.log_line("提示：内嵌浏览器支持 VP8/VP9(webm)；H.264 mp4 需系统版 Qt 支持")
        self.log_line("OK 手势 => 播放本地视频 " + os.path.basename(self.video_path))

    def toggle_play(self):
        if not (self._web and self._player_ready):
            self.log_line("播放器未就绪，握拳暂停无效")
            return

        def on_result(r):
            if r == "paused":
                self._playing = False
                self.status.setText("握拳 => 已暂停")
                self.log_line("握拳 => 暂停")
            elif r == "playing":
                self._playing = True
                self.status.setText("握拳 => 继续播放")
                self.log_line("握拳 => 继续播放")
            else:
                self.log_line("握拳 => 尚未加载视频，先做 OK 播放")
            self._last_action = ACTION_CN["play_pause"]
            self.push_state()

        self._web.page().runJavaScript(
            "window.gestureUI&&window.gestureUI.togglePlay()", on_result)

    def flip_page(self, delta):
        self.page = max(0, min(len(SLIDES) - 1, self.page + delta))
        self._media_scene = False
        self.update_slide()
        if self._web and self._player_ready:
            self.stack.setCurrentWidget(self._web)
            self.push_state()
        else:
            self.stack.setCurrentWidget(self.slide_page)
        self.status.setText("翻页 => 第 %d / %d 页" % (self.page + 1, len(SLIDES)))
        self.log_line("翻页 => %d / %d" % (self.page + 1, len(SLIDES)))

    def update_slide(self):
        title, body, foot = SLIDES[self.page]
        self.slide_title.setText(title)
        self.slide_body.setText(body)
        self.slide_foot.setText(foot)
        self.slide_idx.setText("第 %d / %d 页 · 张掌向右挥 = 下一页"
                               % (self.page + 1, len(SLIDES)))

    def toggle_timer(self):
        now = time.monotonic()
        if self.timer_on:
            self.timer_accum += now - self.timer_start
            self.timer_on = False
            self.log_line("计时停止，累计 %s" % self.fmt_timer(self.timer_accum))
            self.status.setText("剪刀手 => 计时停止")
        else:
            self.timer_on = True
            self.timer_start = now
            self.log_line("计时开始")
            self.status.setText("剪刀手 => 计时开始")
        self._last_action = ACTION_CN["timer_toggle"]
        self.refresh_timer_label()

    def fmt_timer(self, t):
        return "%02d:%02d" % (int(t) // 60, int(t) % 60)

    def refresh_timer_label(self):
        t = self.timer_accum + (time.monotonic() - self.timer_start
                                if self.timer_on else 0.0)
        self.timer_label.setText("计时 %s%s" % (
            self.fmt_timer(t), "（计时中）" if self.timer_on else "（已停止）"))

    def on_load_finished(self, ok):
        if ok and self._web and self._web.url().fileName() == "index.html":
            self._player_ready = True
            self.stack.setCurrentWidget(self._web)
            if self._bridge is not None:
                self._web.page().runJavaScript(BRIDGE_JS)
            self.on_web_ready()

    def tick(self):
        now0 = time.monotonic()
        dt_real = now0 - self._frame_ts
        self._frame_ts = now0
        if dt_real > 0:
            self._fps = 0.8 * self._fps + 0.2 * min(60.0, 1.0 / dt_real)

        # 网页合成按钮：前端已执行动作，Python 仅在左侧画合成手骨架，避免重复触发
        if self._synth_via_web and now0 < self._synth_until:
            lm = make_hand(self._synth, cx=0.5, cy=0.65, scale=0.22)
            frame = np.zeros((480, 640, 3), np.uint8)
            frame[:] = (40, 40, 40)
            draw_text(frame, "合成手型演示（网页按钮）", (20, 40), 0.8, (255, 255, 255))
            self.cam._brightness = self.brightness
            self.cam.set_frame(frame, lm,
                               GESTURE_CN_V2.get(self._synth, self._synth), lm[9])
            return
        if self._synth_via_web and now0 >= self._web_demo_until:
            self._synth_via_web = False

        lm, gesture = None, "unknown"
        if (self._synth or self._synth_lm) and now0 < self._synth_until:
            lm = self._synth_lm if self._synth_lm is not None else make_hand(
                self._synth, cx=0.5, cy=0.65, scale=0.22)
            gesture = classify_v2(lm)
            frame = np.zeros((480, 640, 3), np.uint8)
            frame[:] = (40, 40, 40)
            draw_text(frame, "合成手型演示", (20, 40), 0.8, (255, 255, 255))
        elif self.cap.isOpened() and self.hands:
            ok, frame = self.cap.read()
            if not ok:
                return
            frame = cv2.flip(frame, 1)
            res = self.hands.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            if res.multi_hand_landmarks:
                lm = [(p.x, p.y) for p in res.multi_hand_landmarks[0].landmark]
                gesture = classify_v2(lm)
        else:
            return

        actions = self.engine.update(gesture if gesture != "unknown" else None)
        # 张掌向右挥 => 下一页：稳定帧之后掌心仍持续右移才触发，2s 冷却防连发（答辩亮点，勿删）
        if (gesture == "open_palm" and self.engine._count >= 12
                and palm_horizontal(lm, self._prev_lm) > 0.012
                and now0 - self._swipe_last > 2.0):
            self._swipe_last = now0
            actions.append("next_page")
        self._prev_lm = lm
        for a in actions:
            self._last_action = ACTION_CN.get(a, a)
            if a == "open_local_video":
                self.open_local_video()
            elif a == "play_pause":
                self.toggle_play()
            elif a == "timer_toggle":
                self.toggle_timer()
            elif a == "next_page":
                self.flip_page(1)
            elif a == "prev_page":
                self.flip_page(-1)
            elif a in RATE_ACTIONS:
                self.set_rate(RATE_ACTIONS[a])
        self.refresh_timer_label()

        # 连续方向控制（集成层扩展，契约 B 不变）
        d = continuous_direction(lm, gesture)
        self.smooth[gesture] = 0.6 * self.smooth.get(gesture, 0.0) + 0.4 * d
        v = self.smooth[gesture]
        now = time.monotonic()
        dt = 1 / 30.0
        if gesture == "thumb_up" and abs(v) > 0.05:
            if now - self._last_js > 0.25 and self._web and self._player_ready:
                self._web.page().runJavaScript(js_call("seek", v * 12.0))
                self._last_js = now
            self.status.setText("拇指拖动进度条：%s" % ("快进" if v > 0 else "快退"))
        elif gesture in ("index_up", "index_down") and abs(v) > 0.05:
            self.brightness = int(max(20, min(100, self.brightness + v * 60 * dt)))
            self.bright_bar.setValue(self.brightness)
            self.bright_label.setText(str(self.brightness))
            self.status.setText("食指调亮度：%d" % self.brightness)
        elif gesture == "middle_up" and abs(v) > 0.05:
            self.volume = int(max(0, min(100, self.volume + v * 60 * dt)))
            self.vol_slider.blockSignals(True)
            self.vol_slider.setValue(self.volume)
            self.vol_slider.blockSignals(False)
            if now - self._last_js > 0.25:
                self.push_volume()
                self._last_js = now
            self.status.setText("中指调音量：%d" % self.volume)
        else:
            self.status.setText("手势：%s（OK=播放 握拳=暂停 剪刀手=计时 "
                                "张掌右挥=翻页 张掌/弯指=倍速）"
                                % GESTURE_CN_V2.get(gesture, gesture))

        self._protect = "稳定帧 %d/%d · 冷却 2s" % (
            min(self.engine._count, self.engine.stable_frames), self.engine.stable_frames)
        cursor = lm[9] if lm else None
        self.cam._brightness = self.brightness
        self.cam.set_frame(frame, lm, GESTURE_CN_V2.get(gesture, gesture), cursor)
        if now - self._last_push >= 0.15:
            self.push_state()
            self.push_hud(gesture)
            self._last_push = now


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--camera", type=int, default=0)
    ap.add_argument("--no-web", action="store_true")
    ap.add_argument("--video", default=None, help="默认播放的本地视频路径")
    ap.add_argument("--smoke", action="store_true",
                    help="自检模式：8秒后截图 exe_smoke.png 并退出")
    args = ap.parse_args()
    os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS",
                          "--autoplay-policy=no-user-gesture-required")
    app = QApplication(sys.argv)
    from PySide6.QtGui import QFontDatabase
    for fp in ("C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simhei.ttf"):
        if os.path.exists(fp):
            ids = QFontDatabase.addApplicationFont(fp)
            if ids >= 0:
                fams = QFontDatabase.applicationFontFamilies(ids)
                if fams:
                    app.setFont(QFont(fams[0], 10))
                    break
    win = MainWindow(args.camera, not args.no_web, args.video)
    win.showMaximized()
    if args.smoke:
        if win._web:
            win._web.load(QUrl("about:blank"))  # 验证 WebEngine 进程可启动

        def _smoke_end():
            win.grab().save("exe_smoke.png")
            app.quit()

        QTimer.singleShot(8000, _smoke_end)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
