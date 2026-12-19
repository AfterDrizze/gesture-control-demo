# -*- coding: utf-8 -*-
"""主程序：摄像头实时手势控制。

运行：py -3.9 main.py [--camera 0] [--scene presentation|media] [--no-confirm]
左侧为镜像摄像头画面与手部关键点，右侧为被控场景，顶部为状态栏。
键盘备用操作保证摄像头故障时仍可演示（兼容性测试的一部分）。
"""
import argparse
import time

import cv2
import numpy as np

from gesture_core import classify
from controller import GestureDecisionEngine, GESTURE_MAP, CONFIRM_GESTURE
from scenes import PresentationScene, MediaScene
from ui import draw_text

GESTURE_CN = {
    "open_palm": "张掌", "fist": "握拳", "victory": "剪刀手",
    "thumb_up": "拇指朝上", "ok": "OK确认", "point_up": "单指上",
    "point_left": "左指", "point_right": "右指", "unknown": "未识别",
}
ACTION_CN = {
    "next_page": "下一页", "prev_page": "上一页", "play_pause": "播放/暂停",
    "mute": "静音切换", "volume_up": "音量+", "volume_down": "音量-",
    "timer_toggle": "计时开关",
}
CONNECTIONS = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8),
               (5, 9), (9, 10), (10, 11), (11, 12), (9, 13), (13, 14), (14, 15),
               (15, 16), (13, 17), (17, 18), (18, 19), (19, 20), (0, 17)]


def draw_hand(img, lm, w, h, color):
    pts = [(int(x * w), int(y * h)) for x, y in lm]
    for a, b in CONNECTIONS:
        cv2.line(img, pts[a], pts[b], color, 2)
    for p in pts:
        cv2.circle(img, p, 4, color, -1)


def pick_hands(gests):
    """确定主手势手与确认手：OK 手势优先作为确认手。"""
    if not gests:
        return None, None
    if len(gests) == 1:
        return gests[0], None
    if gests[0] == CONFIRM_GESTURE and gests[1] != CONFIRM_GESTURE:
        return gests[1], gests[0]
    if gests[1] == CONFIRM_GESTURE and gests[0] != CONFIRM_GESTURE:
        return gests[0], gests[1]
    return gests[0], gests[1]


def main():
    ap = argparse.ArgumentParser(description="手势控制无接触演示/媒体控制器")
    ap.add_argument("--camera", type=int, default=0, help="摄像头编号")
    ap.add_argument("--scene", choices=["presentation", "media"],
                    default="presentation", help="初始场景")
    ap.add_argument("--no-confirm", action="store_true",
                    help="关闭翻页双手确认（仅调试用）")
    args = ap.parse_args()

    import mediapipe as mp
    hands = mp.solutions.hands.Hands(max_num_hands=2,
                                     min_detection_confidence=0.6,
                                     min_tracking_confidence=0.5)
    cap = cv2.VideoCapture(args.camera, cv2.CAP_DSHOW)
    if not cap.isOpened():
        print("无法打开摄像头。可先运行 make_demo_video.py 生成合成演示视频。")
        return 1

    scenes = {"presentation": PresentationScene(), "media": MediaScene()}
    mode = args.scene
    engine = GestureDecisionEngine(require_confirm=not args.no_confirm)
    last_action = "-"
    W, H, HUD_H = 1280, 720, 150
    vw, vh = W // 2, H - HUD_H
    fps, frames, fps_t = 0.0, 0, time.monotonic()
    keymap = {ord('n'): "next_page", ord('p'): "prev_page", ord(' '): "play_pause",
              ord('m'): "mute", ord('+'): "volume_up", ord('='): "volume_up",
              ord('-'): "volume_down", ord('t'): "timer_toggle"}

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frame = cv2.flip(frame, 1)  # 镜像，符合照镜子直觉
        res = hands.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        lms, gests = [], []
        if res.multi_hand_landmarks:
            for hl in res.multi_hand_landmarks:
                lm = [(p.x, p.y) for p in hl.landmark]
                lms.append(lm)
                gests.append(classify(lm))
        primary, secondary = pick_hands(gests)
        for a in engine.update(primary, secondary):
            scenes[mode].handle(a)
            last_action = ACTION_CN.get(a, a)

        canvas = np.zeros((H, W, 3), np.uint8)
        cam_view = cv2.resize(frame, (vw, vh))
        for lm in lms:
            draw_hand(cam_view, lm, vw, vh, (0, 255, 0))
        canvas[HUD_H:, :vw] = cam_view
        scene_canvas = np.zeros((vh, vw, 3), np.uint8)
        scenes[mode].draw(scene_canvas, vw, vh)
        canvas[HUD_H:, vw:] = scene_canvas

        info = GESTURE_MAP.get(primary)
        if primary in (None, "unknown"):
            protect = "无手静默"
        elif info and info[2] and engine.require_confirm and secondary != CONFIRM_GESTURE:
            protect = "等待确认手：另一只手比OK"
        elif engine._count < engine.stable_frames:
            protect = "稳定中 %d/%d" % (engine._count, engine.stable_frames)
        else:
            protect = "就绪"
        lines = [
            "模式：%s（按1/2切换）  主手势：%s  确认手：%s" % (
                scenes[mode].name, GESTURE_CN.get(primary, "无手"),
                GESTURE_CN.get(secondary, "无")),
            "最近动作：%s    防误触：%s    FPS %.0f" % (last_action, protect, fps),
            "键盘备用：N/P翻页 空格播放 M静音 +/-音量 T计时 Q退出",
        ]
        y = 40
        for ln in lines:
            draw_text(canvas, ln, (20, y), 0.75, (255, 255, 255))
            y += 40
        cv2.imshow("Gesture Controller", canvas)

        frames += 1
        now = time.monotonic()
        if now - fps_t >= 1.0:
            fps = frames / (now - fps_t)
            frames, fps_t = 0, now
        k = cv2.waitKey(1) & 0xFF
        if k in (ord('q'), 27):
            break
        if k == ord('1'):
            mode = "presentation"
        elif k == ord('2'):
            mode = "media"
        elif k in keymap:
            scenes[mode].handle(keymap[k])
            last_action = ACTION_CN[keymap[k]] + "(键盘)"

    cap.release()
    cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
