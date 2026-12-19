# -*- coding: utf-8 -*-
"""生成合成演示视频 demo_video.mp4（无需摄像头）。

左侧绘制合成手型骨架，右侧为被控场景，完整走一遍手势脚本：
翻页(含双手确认) → 播放/暂停 → 音量 → 静音 → 计时 → 切场景。
用途：无摄像头环境的现场演示备份 + 录屏作业素材。
运行：py -3.9 make_demo_video.py
"""
import time

import cv2
import numpy as np

from gesture_core import make_hand, classify
from controller import GestureDecisionEngine
from scenes import PresentationScene, MediaScene
from ui import draw_text
from main import draw_hand, pick_hands, GESTURE_CN, ACTION_CN

FPS = 30
W, H, HUD_H = 1280, 720, 150
VW, VH = W // 2, H - HUD_H

# (主手势, 确认手, 持续秒数, 旁白)
SCRIPT = [
    (None, None, 1.0, "无手 => 静默，不产生动作"),
    ("point_right", "ok", 1.2, "右指 + 另一手OK => 下一页"),
    ("point_right", "ok", 1.2, "再次右指 + OK => 下一页"),
    ("point_right", None, 1.0, "只有右指、无确认手 => 被拦截"),
    ("point_left", "ok", 1.2, "左指 + OK => 上一页"),
    ("open_palm", None, 0.8, "张掌 => 播放/暂停"),
    ("victory", None, 1.2, "剪刀手按住 => 音量持续+"),
    ("thumb_up", None, 1.2, "拇指朝上按住 => 音量持续-"),
    ("fist", None, 0.8, "握拳 => 静音切换"),
    ("point_up", None, 0.8, "单指上 => 计时开关"),
    ("open_palm", None, 0.8, "张掌 => 暂停"),
]


def main():
    scenes = {"presentation": PresentationScene(), "media": MediaScene()}
    mode = "presentation"
    engine = GestureDecisionEngine(clock=time.monotonic)
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    out = cv2.VideoWriter("demo_video.mp4", fourcc, FPS, (W, H))
    if not out.isOpened():
        print("无法创建视频文件")
        return 1
    last_action, caption = "-", "合成演示：手势控制无接触演示/媒体控制器"
    total = 0
    for gi, (g, sec, dur, note) in enumerate(SCRIPT):
        if gi == 5:  # 脚本中段切换到媒体场景
            mode = "media"
            caption = "按 2 切换到媒体控制场景"
        n = int(dur * FPS)
        for f in range(n):
            canvas = np.zeros((H, W, 3), np.uint8)
            cam = np.zeros((VH, VW, 3), np.uint8)
            cv2.rectangle(cam, (0, 0), (VW, VH), (40, 40, 40), -1)
            gests = []
            if g:
                lm = make_hand(g, cx=0.5, cy=0.72, scale=0.22)
                draw_hand(cam, lm, VW, VH, (0, 255, 0))
                gests.append(classify(lm))
            if sec:
                lm2 = make_hand(sec, cx=0.82, cy=0.75, scale=0.14)
                draw_hand(cam, lm2, VW, VH, (0, 200, 255))
                gests.append(classify(lm2))
            primary, secondary = pick_hands(gests)
            for a in engine.update(primary, secondary):
                scenes[mode].handle(a)
                last_action = ACTION_CN.get(a, a)
                caption = note
            canvas[HUD_H:, :VW] = cam
            sc = np.zeros((VH, VW, 3), np.uint8)
            scenes[mode].draw(sc, VW, VH)
            canvas[HUD_H:, VW:] = sc
            lines = [
                "模式：%s  主手势：%s  确认手：%s" % (
                    scenes[mode].name, GESTURE_CN.get(primary, "无手"),
                    GESTURE_CN.get(secondary, "无")),
                "最近动作：%s    合成手型演示（无摄像头）" % last_action,
                caption,
            ]
            y = 40
            for ln in lines:
                draw_text(canvas, ln, (20, y), 0.75, (255, 255, 255))
                y += 40
            out.write(canvas)
            total += 1
    out.release()
    print("已生成 demo_video.mp4，共 %d 帧（约 %.1f 秒）" % (total, total / FPS))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
