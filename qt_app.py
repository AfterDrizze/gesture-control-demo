# -*- coding: utf-8 -*-
"""Qt 交互版：手势控制无接触演示 / 媒体控制器（大作业增强版）。

运行：py -3.9 qt_app.py [--no-web] [--camera 0] [--video 路径]

交互设计：
- 摄像头画面实时跟随：镜像视频 + 21 关键点骨架 + 手势标签 + 掌心光标；
- OK 手势（稳定 12 帧 + 冷却）=> 内嵌播放器打开本地视频并播放
  （默认内置演示视频，可用"选择本地视频"按钮或 --video 指定）；
- 握拳 => 播放 / 暂停切换；
- 剪刀手 => 演讲计时 开始 / 停止；
- 张掌向右挥 => 幻灯片下一页（掌心右移触发，稳定帧+冷却防误触）；
- 伸直手掌（五指全伸）=> 恢复 1.0 倍速；
- 张掌基础上单独弯曲：食指=0.5x  中指=0.75x  无名指=1.25x  小指=1.5x；
- 单竖拇指：水平移动 => 拖动进度条（右快进 / 左快退）；
- 单竖食指：垂直移动 => 调亮度（上调亮 / 下调暗）；
- 单竖中指：垂直移动 => 调音量（上调大 / 下调小）。

无网络 / 无摄像头时可用 --no-web 与合成手型按钮演示全部控制链路。
"""
import argparse
import os
import sys
import time

import cv2
import numpy as np
from PySide6.QtCore import Qt, QTimer, QUrl, QPoint
from PySide6.QtGui import QImage, QPixmap, QPainter, QColor, QPen, QFont
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QHBoxLayout,
                               QVBoxLayout, QLabel, QPushButton, QSlider,
                               QProgressBar, QStackedWidget, QTextEdit,
                               QFileDialog, QGridLayout)

from gesture_core import classify_v2, continuous_direction, make_hand, palm_horizontal
from controller import GestureDecisionEngine, QT_GESTURE_MAP
from scenes import SLIDES
from ui import draw_text
from main import draw_hand

GESTURE_CN_V2 = {
    "ok": "OK", "thumb_up": "竖拇指", "index_up": "竖食指",
    "index_down": "食指朝下", "middle_up": "竖中指", "open_palm": "张掌",
    "fist": "握拳", "victory": "剪刀手", "unknown": "未识别",
    "bend_index": "弯食指0.5x", "bend_middle": "弯中指0.75x",
    "bend_ring": "弯无名指1.25x", "bend_pinky": "弯小指1.5x",
}
RATE_ACTIONS = {"rate_050": 0.5, "rate_075": 0.75, "rate_100": 1.0,
                "rate_125": 1.25, "rate_150": 1.5}


def resource_path(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def make_scheme():
    """自定义 app:// scheme：播放页与视频都以流方式提供，避免 file:// 安全拦截。"""
    from PySide6.QtWebEngineCore import (QWebEngineUrlScheme,
                                         QWebEngineUrlSchemeHandler)
    from PySide6.QtCore import QBuffer, QByteArray

    class Handler(QWebEngineUrlSchemeHandler):
        def __init__(self, win, parent):
            super().__init__(parent)
            self.win = win

        def requestStarted(self, job):
            name = job.requestUrl().fileName()
            if name == "player.html":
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


def js_seek(delta):
    return ("(function(){var v=document.querySelector('video');"
            "if(v){v.currentTime=Math.max(0,Math.min(v.duration||1e9,"
            "v.currentTime+(%f)));return v.currentTime;}return -1;})();" % delta)


def js_volume(val):
    return ("(function(){var v=document.querySelector('video');"
            "if(v){v.volume=%f;v.muted=false;return v.volume;}return -1;})();"
            % max(0.0, min(1.0, val)))


def js_rate(val):
    return ("(function(){var v=document.querySelector('video');"
            "if(v){v.playbackRate=%f;return v.playbackRate;}return -1;})();" % val)


def js_toggle_play():
    return ("(function(){var v=document.querySelector('video');"
            "if(!v||!v.src)return 'novideo';"
            "if(v.paused){v.play();return 'playing';}"
            "v.pause();return 'paused';})();")


def js_src(url):
    return ("(function(){var v=document.querySelector('video');"
            "if(v){v.src=%r;v.load();v.play();"
            "v.addEventListener('loadeddata',function(){v.play();});"
            "return 1;}return 0;})();" % url)


class CameraLabel(QLabel):
    """摄像头视图：视频 + 骨架 + 掌心光标 + 手势标签 + 亮度明暗。"""

    def __init__(self):
        super().__init__()
        self.setMinimumSize(560, 420)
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
                from main import CONNECTIONS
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
        self.setWindowTitle("手势控制无接触演示系统 · Qt 交互版")
        self.resize(1360, 800)
        self.engine = GestureDecisionEngine(stable_frames=12, cooldown=2.0,
                                            require_confirm=False,
                                            gesture_map=QT_GESTURE_MAP)
        self.brightness = 80
        self.volume = 60
        self.rate = 1.0
        self.smooth = {}
        self._synth = None
        self._synth_until = 0.0
        self._synth_lm = None
        self._web = None
        self._player_ready = False
        self._last_js = 0.0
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
        self.rate_label = QLabel("倍速 1.0x")
        bar.addWidget(self.rate_label)
        left.addLayout(bar)
        root.addLayout(left, 1)

        right = QVBoxLayout()
        self.stack = QStackedWidget()
        self.placeholder = QTextEdit()
        self.placeholder.setReadOnly(True)
        self.placeholder.setHtml(
            "<h2>本地视频播放器</h2><p>做 <b>OK 手势</b>（或点下方按钮）："
            "播放本地视频（默认内置演示视频，可自选文件）。</p>"
            "<p>握拳 = 播放 / 暂停切换。</p>"
            "<p>张掌 = 1.0x；单独弯食指/中指/无名指/小指 = "
            "0.5x / 0.75x / 1.25x / 1.5x。</p>"
            "<p>单竖拇指左右 = 快进/快退；单竖食指上下 = 亮度；"
            "单竖中指上下 = 音量。</p>"
            "<p>剪刀手 = 计时开始/停止；张掌向右挥 = 幻灯片下一页。</p>")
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
            except Exception as e:  # WebEngine 缺失时退化为提示页
                self.placeholder.append("<p>WebEngine 不可用：%s</p>" % e)
        right.addWidget(self.stack, 1)
        btns = QHBoxLayout()
        b_open = QPushButton("OK：播放本地视频")
        b_open.clicked.connect(self.open_local_video)
        btns.addWidget(b_open)
        b_pick = QPushButton("选择本地视频")
        b_pick.clicked.connect(self.pick_video)
        btns.addWidget(b_pick)
        b_next = QPushButton("下一页")
        b_next.clicked.connect(lambda: self.flip_page(1))
        btns.addWidget(b_next)
        b_timer = QPushButton("计时启停")
        b_timer.clicked.connect(self.toggle_timer)
        btns.addWidget(b_timer)
        for name, shape in (("拇指", "thumb_up"), ("食指", "index_up"),
                            ("中指", "middle_up"), ("张掌", "open_palm"),
                            ("弯食指", "bend_index"), ("弯中指", "bend_middle"),
                            ("弯无名指", "bend_ring"), ("弯小指", "bend_pinky"),
                            ("OK", "ok"), ("握拳", "fist"),
                            ("剪刀手", "victory")):
            b = QPushButton("合成:" + name)
            b.clicked.connect(lambda _=False, s=shape: self.inject_synth(s))
            btns.addWidget(b)
        right.addLayout(btns)
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(110)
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
            self.log_line("摄像头不可用，可用合成手型按钮演示")
        if self._web:
            self._web.loadFinished.connect(self.on_load_finished)
            self._web.load(QUrl("app://local/player.html"))
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(33)

    def log_line(self, text):
        self.log.append(time.strftime("%H:%M:%S ") + text)

    def inject_synth(self, shape):
        self._synth = shape
        self._synth_lm = None
        self._synth_until = time.monotonic() + 1.5

    def on_vol_slider(self, v):
        self.volume = v
        self.push_volume()

    def push_volume(self):
        if self._web and self._player_ready:
            self._web.page().runJavaScript(js_volume(self.volume / 100.0))

    def set_rate(self, r):
        self.rate = r
        self.rate_label.setText("倍速 %.2fx" % r)
        if self._web and self._player_ready:
            self._web.page().runJavaScript(js_rate(r))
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
        self._web.page().runJavaScript(js_src("app://local/" + name))
        if ext not in (".webm",):
            self.log_line("提示：内嵌浏览器支持 VP8/VP9(webm)；H.264 mp4 需系统版 Qt 支持")
        self.log_line("OK 手势 => 播放本地视频 " + os.path.basename(self.video_path))

    def toggle_play(self):
        if not self._web or not self._player_ready:
            self.log_line("播放器未就绪，握拳暂停无效")
            return

        def on_result(r):
            if r == "paused":
                self.status.setText("握拳 => 已暂停")
                self.log_line("握拳 => 暂停")
            elif r == "playing":
                self.status.setText("握拳 => 继续播放")
                self.log_line("握拳 => 继续播放")
            else:
                self.log_line("握拳 => 尚未加载视频，先做 OK 播放")

        self._web.page().runJavaScript(js_toggle_play(), on_result)

    def flip_page(self, delta):
        self.page = max(0, min(len(SLIDES) - 1, self.page + delta))
        self.update_slide()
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
        self.refresh_timer_label()

    def fmt_timer(self, t):
        return "%02d:%02d" % (int(t) // 60, int(t) % 60)

    def refresh_timer_label(self):
        t = self.timer_accum + (time.monotonic() - self.timer_start
                                if self.timer_on else 0.0)
        self.timer_label.setText("计时 %s%s" % (
            self.fmt_timer(t), "（计时中）" if self.timer_on else "（已停止）"))

    def on_load_finished(self, ok):
        if ok and self._web and self._web.url().fileName() == "player.html":
            self._player_ready = True
            self.push_volume()
            self._web.page().runJavaScript(js_rate(self.rate))

    def tick(self):
        lm, gesture = None, "unknown"
        if (self._synth or self._synth_lm) and time.monotonic() < self._synth_until:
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
        # 张掌向右挥 => 下一页：稳定帧之后掌心仍持续右移才触发，2s 冷却防连发
        if (gesture == "open_palm" and self.engine._count >= 12
                and palm_horizontal(lm, self._prev_lm) > 0.012
                and time.monotonic() - self._swipe_last > 2.0):
            self._swipe_last = time.monotonic()
            actions.append("next_page")
        self._prev_lm = lm
        for a in actions:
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

        # 连续控制：方向向量平滑后按速率积分
        d = continuous_direction(lm, gesture)
        self.smooth[gesture] = 0.6 * self.smooth.get(gesture, 0.0) + 0.4 * d
        v = self.smooth[gesture]
        now = time.monotonic()
        dt = 1 / 30.0
        if gesture == "thumb_up" and abs(v) > 0.05:
            if now - self._last_js > 0.25 and self._web and self._player_ready:
                self._web.page().runJavaScript(js_seek(v * 12.0))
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

        cursor = lm[9] if lm else None
        self.cam._brightness = self.brightness
        self.cam.set_frame(frame, lm, GESTURE_CN_V2.get(gesture, gesture), cursor)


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
    win.show()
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
