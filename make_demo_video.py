# -*- coding: utf-8 -*-
"""离线生成 Qt 版合成演示，默认另存为 backend_demo.webm，保留两份原素材。"""
import argparse
from pathlib import Path

import cv2
import numpy as np

from controller import GestureDecisionEngine, QT_GESTURE_MAP
from gesture_core import classify_v2, continuous_direction, make_hand, palm_horizontal
from main import draw_hand
from scenes import SceneController
from ui import draw_text

FPS = 30
W, H = 1280, 720
DEFAULT_OUTPUT = Path(__file__).with_name("backend_demo.webm")

# 每段的合成手型、帧数、说明。短暂握拳和稳定握拳使用同一套防误触参数。
SCRIPT = [
    (None, 45, "无手静默   /   等待手势"),
    ("fist", 6, "短暂握拳   /   尚未稳定"),
    (None, 45, "握拳只有 6 帧，被稳定帧过滤"),
    ("point_right", 42, "食指向右   /   Qt 版不触发翻页"),
    ("point_left", 42, "食指向左   /   Qt 版不触发翻页"),
    ("open_palm", 75, "张掌向右挥   /   下一页"),
    ("ok", 60, "OK   /   打开本地视频并播放"),
    ("fist", 51, "稳定握拳   /   暂停播放"),
    ("victory", 54, "剪刀手   /   开始计时"),
    ("fist", 54, "再次握拳   /   继续播放"),
    ("bend_index", 48, "弯食指   /   0.50 倍速"),
    ("bend_middle", 48, "弯中指   /   0.75 倍速"),
    ("bend_ring", 48, "弯无名指   /   1.25 倍速"),
    ("bend_pinky", 48, "弯小指   /   1.50 倍速"),
    ("open_palm", 48, "静止张掌   /   恢复原速"),
    ("middle_up", 54, "竖中指   /   向上调节音量"),
    ("thumb_up", 45, "竖拇指   /   横向拖动进度由 Qt 处理"),
    ("index_up", 42, "食指向上   /   调高亮度由 Qt 处理"),
    ("index_down", 42, "食指向下   /   调低亮度由 Qt 处理"),
    ("victory", 60, "剪刀手   /   停止计时，保留用时"),
    (None, 45, "演示结束   /   无手时保持当前状态"),
]


def simulate():
    """视频时钟由帧号推进，编码速度不影响冷却时间与计时器。"""
    frame_no = 0

    def clock():
        return frame_no / FPS

    scenes = SceneController(clock)
    engine = GestureDecisionEngine(stable_frames=12, cooldown=2.0, clock=clock,
                                   require_confirm=False, gesture_map=QT_GESTURE_MAP)
    for step, (shape, count, caption) in enumerate(SCRIPT, 1):
        swipe = shape == "open_palm" and scenes.current is scenes.slides
        previous = None
        for i in range(count):
            dx = min(0.4, max(0, i - 14) * 0.012) if swipe else 0
            hand = make_hand(shape, cx=0.35 if swipe else 0.53, cy=0.73,
                             scale=0.38, dx=dx) if shape else None
            gesture = classify_v2(hand)
            actions = engine.update(gesture)
            # QT_GESTURE_MAP 继承的拇指降音量在 Qt 中被忽略，改由拖动进度处理。
            if gesture == "thumb_up":
                actions = [a for a in actions if a != "volume_down"]
            # 仅为离线脚本模拟一次集成层右挥事件，实际翻页判定仍归 qt_app.py。
            if swipe and i == 15 and palm_horizontal(hand, previous) > 0.012:
                actions.append("next_page")
            if gesture == "middle_up" and i >= 12 and i % 6 == 0:
                if continuous_direction(hand, gesture) > 0:
                    actions.append("volume_up")
            for action in actions:
                scenes.handle(action)
            yield frame_no, step, caption, hand, gesture, actions, scenes
            previous = hand
            frame_no += 1


def render(frame_no, step, caption, hand, gesture, actions, scenes):
    canvas = np.full((H, W, 3), (35, 26, 19), np.uint8)
    left = canvas[130:650, 24:624]
    right = canvas[130:650, 640:1256]
    left[:] = (53, 42, 30)
    for x in range(20, 600, 40):
        for y in range(20, 520, 40):
            cv2.circle(left, (x, y), 1, (85, 74, 57), -1)
    if hand:
        draw_hand(left, hand, left.shape[1], left.shape[0], (146, 236, 90))
    scenes.current.draw(right, right.shape[1], right.shape[0])
    state = scenes.snapshot()
    draw_text(canvas, "手势控制   /   离线合成演示", (32, 44), 0.85, (170, 229, 115))
    draw_text(canvas, caption, (32, 103), 1.24)
    draw_text(canvas, "%02d / %02d" % (step, len(SCRIPT)), (1090, 88), 1.05)
    draw_text(canvas, "识别   " + (gesture if hand else "无手"), (32, 694), 0.87)
    draw_text(canvas, "%s    第 %d 页    音量 %d%%    %.2fx" % (
        state["scene"], state["page"], state["volume"], state["rate"]),
        (656, 694), 0.85, (170, 229, 115))
    progress = (frame_no + 1) / sum(item[1] for item in SCRIPT)
    cv2.rectangle(canvas, (0, H - 5), (int(progress * W), H), (170, 229, 115), -1)
    return canvas


def generate(output):
    output = Path(output).resolve()
    for original in ("demo_video.mp4", "demo_video.webm"):
        source = Path(__file__).with_name(original)
        if output == source.resolve() or (output.exists() and source.exists() and output.samefile(source)):
            raise ValueError("禁止覆盖仓库内置演示素材，请使用其他文件名")
    codecs = {".webm": "VP90", ".mp4": "mp4v"}
    if output.suffix.lower() not in codecs:
        raise ValueError("仅支持 .webm 或 .mp4 输出")
    codec = codecs[output.suffix.lower()]
    writer = cv2.VideoWriter(str(output), cv2.VideoWriter_fourcc(*codec), FPS, (W, H))
    if not writer.isOpened():
        raise RuntimeError("无法创建视频，请检查编码器或输出目录")
    total = 0
    try:
        for sample in simulate():
            writer.write(render(*sample))
            total += 1
    finally:
        writer.release()
    print("已生成 %s，共 %d 帧，%.1f 秒" % (output, total, total / FPS))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    generate(parser.parse_args().output)
