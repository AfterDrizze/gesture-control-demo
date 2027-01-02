# -*- coding: utf-8 -*-
"""两个演示场景：PPT 翻页控制器 与 媒体控制器。

场景只负责"被控对象"的状态与绘制，动作由决策引擎下发。
PPT 场景用内置示例幻灯片演示翻页；媒体场景用合成音画演示
播放/暂停/音量/静音，另含演讲计时器。两者都不依赖真实外部软件，
保证任何教室环境都能现场演示。
"""
import atexit
import math
import sys
import time

import cv2

from ui import draw_text

SLIDES = [
    ("手势控制无接触演示系统", "Python 课程大作业 · 应用型选题", "手势识别与场景控制"),
    ("选题与场景", "场景一：课堂汇报翻页\n场景二：宿舍媒体控制\n无接触、防误触、可演示", ""),
    ("系统架构", "摄像头 → MediaPipe 关键点\n→ 几何手势识别 → 防误触引擎\n→ 场景控制器 → 界面反馈", ""),
    ("手势映射表", "张掌右挥：翻页（防误触确认）\nOK：打开本地视频  握拳：播放/暂停\n剪刀手：计时开关  张掌：1.0倍速\n弯食指/中指/无名指/小指：0.5/0.75/1.25/1.5倍速", ""),
    ("误触保护设计", "连续稳定帧过滤抖动\n触发冷却防连发\n右挥翻页需稳定12帧+2秒冷却\n无手静默、未知手势忽略", ""),
    ("测试与分工", "单元测试覆盖识别/防误触/场景\n合成视频回归测试\n分工：识别/控制/界面/测试报告", ""),
    ("现场演示与总结", "难度偏低到中等 · 演示醒目\n可扩展：自定义手势、更多场景\n谢谢！", ""),
]


class LandmarkReader:
    """按需开启一个视频源。无手时保留采集器，设备出错时延迟重连。"""

    def __init__(self, source=0):
        self.source = source
        self.cap = None
        self.hands = None
        self.error = None
        self.retry_at = 0.0

    def close(self):
        if self.cap is not None:
            self.cap.release()
            self.cap = None
        if self.hands is not None:
            self.hands.close()
            self.hands = None

    def _fail(self, reason):
        self.close()
        self.error = reason
        self.retry_at = time.monotonic() + 1.0

    def detect(self, frame):
        """处理一帧 BGR 图像，可供已持有摄像头的 Qt 主循环复用。"""
        if self.hands is None:
            import mediapipe as mp
            self.hands = mp.solutions.hands.Hands(
                max_num_hands=1, min_detection_confidence=0.6,
                min_tracking_confidence=0.5)
        rgb = cv2.cvtColor(cv2.flip(frame, 1), cv2.COLOR_BGR2RGB)
        result = self.hands.process(rgb)
        if not result.multi_hand_landmarks:
            return None
        points = [(p.x, p.y) for p in result.multi_hand_landmarks[0].landmark]
        if len(points) != 21 or not all(math.isfinite(x) and math.isfinite(y)
                                        for x, y in points):
            return None
        return points

    def read(self):
        if time.monotonic() < self.retry_at:
            return None
        try:
            if self.cap is None:
                windows_camera = sys.platform == "win32" and isinstance(self.source, int)
                api = cv2.CAP_DSHOW if windows_camera else cv2.CAP_ANY
                self.cap = cv2.VideoCapture(self.source, api)
            if not self.cap.isOpened():
                self._fail("无法打开视频源")
                return None
            ok, frame = self.cap.read()
            if not ok or frame is None or not frame.size:
                self._fail("读取视频帧失败")
                return None
            self.error = None
            return self.detect(frame)
        except (cv2.error, OSError, RuntimeError, ValueError) as exc:
            self._fail(str(exc))
            return None


class PresentationScene:
    name = "演示翻页"

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.page = 0
        self.flash = -1.0

    def handle(self, action):
        if action == "next_page":
            self.page = min(self.page + 1, len(SLIDES) - 1)
            self.flash = self.clock()
        elif action == "prev_page":
            self.page = max(self.page - 1, 0)
            self.flash = self.clock()

    def draw(self, canvas, w, h):
        import cv2
        title, body, foot = SLIDES[self.page]
        cv2.rectangle(canvas, (0, 0), (w, h), (250, 247, 240), -1)
        cv2.rectangle(canvas, (0, 0), (w, 90), (180, 90, 40), -1)
        draw_text(canvas, "GESTURE DECK", (20, 60), 1.1, (255, 255, 255))
        draw_text(canvas, "%d / %d" % (self.page + 1, len(SLIDES)),
                  (w - 110, 60), 0.9, (255, 255, 255))
        draw_text(canvas, title, (40, 170), 1.0, (30, 30, 30))
        y = 250
        for line in body.split("\n"):
            draw_text(canvas, line, (50, y), 0.75, (70, 70, 70))
            y += 48
        draw_text(canvas, foot, (40, h - 30), 0.6, (140, 140, 140))
        if self.clock() - self.flash < 0.3:
            cv2.rectangle(canvas, (0, 0), (w - 1, h - 1), (0, 180, 255), 6)


class MediaScene:
    name = "媒体控制"
    RATES = {"rate_050": 0.5, "rate_075": 0.75, "rate_100": 1.0,
             "rate_125": 1.25, "rate_150": 1.5}

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.rate = 1.0
        self.playing = False
        self.volume = 50
        self.muted = False
        self.timer_on = False
        self.timer_start = 0.0
        self.timer_total = 0.0
        self.phase = 0.0

    def handle(self, action):
        if action == "open_local_video":
            self.playing = True
        elif action in self.RATES:
            self.rate = self.RATES[action]
        elif action == "play_pause":
            self.playing = not self.playing
        elif action == "mute":
            self.muted = not self.muted
        elif action == "volume_up":
            self.volume = min(100, self.volume + 5)
            self.muted = False
        elif action == "volume_down":
            self.volume = max(0, self.volume - 5)
            self.muted = False
        elif action == "timer_toggle":
            if self.timer_on:
                self.timer_total = self.elapsed()
            else:
                self.timer_start = self.clock()
            self.timer_on = not self.timer_on

    def elapsed(self):
        return self.timer_total + (self.clock() - self.timer_start if self.timer_on else 0.0)

    def draw(self, canvas, w, h):
        import cv2
        cv2.rectangle(canvas, (0, 0), (w, h), (24, 22, 20), -1)
        if self.playing:
            self.phase += 0.08 * self.rate
        # 合成"音乐可视化"：随播放跳动的频谱条
        for i in range(24):
            amp = (math.sin(self.phase + i * 0.55) * 0.5 + 0.5) if self.playing else 0.08
            bh = int(30 + amp * 150)
            x = 40 + i * ((w - 80) // 24)
            cv2.rectangle(canvas, (x, h - 70 - bh), (x + 18, h - 70),
                          (0, int(120 + amp * 135), 200), -1)
        state = "播放中" if self.playing else "已暂停"
        draw_text(canvas, "媒体控制器  " + state, (30, 60), 1.0, (255, 255, 255))
        # 音量条
        cv2.rectangle(canvas, (30, 90), (30 + 300, 116), (70, 70, 70), 2)
        vw = int(300 * (0 if self.muted else self.volume) / 100)
        cv2.rectangle(canvas, (30, 90), (30 + vw, 116), (0, 200, 120), -1)
        label = "已静音" if self.muted else "音量 %d" % self.volume
        draw_text(canvas, label, (350, 112), 0.75, (255, 255, 255))
        draw_text(canvas, "倍速 %.2fx" % self.rate, (30, 194), 0.95, (0, 220, 255))
        t = int(self.elapsed())
        draw_text(canvas, "%s %02d:%02d" % ("计时中" if self.timer_on else "已停", t // 60, t % 60),
                  (w - 220, 60), 0.9, (0, 220, 255))


class SceneController:
    """翻页与媒体状态各自保留。演讲计时可在任意场景启停。"""

    def __init__(self, clock=time.monotonic):
        self.slides = PresentationScene(clock)
        self.media = MediaScene(clock)
        self.current = self.slides

    def handle(self, action):
        if action in ("next_page", "prev_page"):
            self.current = self.slides
            self.slides.handle(action)
        else:
            self.media.handle(action)
            # 右挥翻页前张掌也会产生 rate_100，不应导致画面跳到播放器。
            if action in ("open_local_video", "play_pause"):
                self.current = self.media

    def snapshot(self):
        m = self.media
        return dict(page=self.slides.page + 1, scene=self.current.name,
                    playing=m.playing, muted=m.muted, volume=m.volume, rate=m.rate,
                    timerRunning=m.timer_on, timerSec=m.elapsed())


camera = LandmarkReader()
atexit.register(camera.close)
backend = SceneController()
