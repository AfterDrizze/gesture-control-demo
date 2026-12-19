# -*- coding: utf-8 -*-
"""两个演示场景：PPT 翻页控制器 与 媒体控制器。

场景只负责"被控对象"的状态与绘制，动作由决策引擎下发。
PPT 场景用内置示例幻灯片演示翻页；媒体场景用合成音画演示
播放/暂停/音量/静音，另含演讲计时器。两者都不依赖真实外部软件，
保证任何教室环境都能现场演示。
"""
import math
import time

from ui import draw_text

SLIDES = [
    ("手势控制无接触演示系统", "Python 课程大作业 · 应用型选题", "汇报人：______"),
    ("选题与场景", "场景一：课堂汇报翻页\n场景二：宿舍媒体控制\n无接触、防误触、可演示", ""),
    ("系统架构", "摄像头 → MediaPipe 关键点\n→ 几何手势识别 → 防误触引擎\n→ 场景控制器 → 界面反馈", ""),
    ("手势映射表", "横指+OK：翻页  张掌：播放/暂停\n握拳：静音  剪刀手：音量+\n拇指朝上：音量-  单指上：计时", ""),
    ("误触保护设计", "连续稳定帧过滤抖动\n触发冷却防连发\n翻页需双手确认\n无手静默、未知手势忽略", ""),
    ("测试与分工", "单元测试覆盖识别/防误触/场景\n合成视频回归测试\n分工：识别/控制/界面/测试报告", ""),
    ("现场演示与总结", "难度偏低到中等 · 演示醒目\n可扩展：自定义手势、更多场景\n谢谢！", ""),
]


class PresentationScene:
    name = "演示翻页"

    def __init__(self):
        self.page = 0
        self.flash = 0.0

    def handle(self, action):
        if action == "next_page":
            self.page = min(self.page + 1, len(SLIDES) - 1)
            self.flash = time.monotonic()
        elif action == "prev_page":
            self.page = max(self.page - 1, 0)
            self.flash = time.monotonic()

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
        if time.monotonic() - self.flash < 0.3:
            cv2.rectangle(canvas, (0, 0), (w - 1, h - 1), (0, 180, 255), 6)


class MediaScene:
    name = "媒体控制"

    def __init__(self):
        self.playing = False
        self.volume = 50
        self.muted = False
        self.timer_on = False
        self.timer_start = 0.0
        self.phase = 0.0

    def handle(self, action):
        if action == "play_pause":
            self.playing = not self.playing
        elif action == "mute":
            self.muted = not self.muted
        elif action == "volume_up":
            self.volume = min(100, self.volume + 5)
            self.muted = False
        elif action == "volume_down":
            self.volume = max(0, self.volume - 5)
        elif action == "timer_toggle":
            self.timer_on = not self.timer_on
            if self.timer_on:
                self.timer_start = time.monotonic()

    def elapsed(self):
        return time.monotonic() - self.timer_start if self.timer_on else 0.0

    def draw(self, canvas, w, h):
        import cv2
        cv2.rectangle(canvas, (0, 0), (w, h), (24, 22, 20), -1)
        if self.playing:
            self.phase += 0.08
        # 合成"音乐可视化"：随播放跳动的频谱条
        for i in range(24):
            amp = (math.sin(self.phase + i * 0.55) * 0.5 + 0.5) if self.playing else 0.08
            bh = int(30 + amp * 150)
            x = 40 + i * ((w - 80) // 24)
            cv2.rectangle(canvas, (x, h - 160 - bh), (x + 18, h - 160),
                          (0, int(120 + amp * 135), 200), -1)
        state = "播放中" if self.playing else "已暂停"
        draw_text(canvas, "媒体控制器  " + state, (30, 60), 1.0, (255, 255, 255))
        # 音量条
        cv2.rectangle(canvas, (30, 90), (30 + 300, 116), (70, 70, 70), 2)
        vw = int(300 * (0 if self.muted else self.volume) / 100)
        cv2.rectangle(canvas, (30, 90), (30 + vw, 116), (0, 200, 120), -1)
        label = "已静音" if self.muted else "音量 %d" % self.volume
        draw_text(canvas, label, (350, 112), 0.75, (255, 255, 255))
        if self.timer_on:
            t = self.elapsed()
            draw_text(canvas, "计时 %02d:%02d" % (int(t) // 60, int(t) % 60),
                      (w - 220, 60), 0.9, (0, 220, 255))
