# -*- coding: utf-8 -*-
"""单元测试：识别 / 防误触 / 场景，全部离线可跑，无需摄像头。

运行：py -3.9 -m unittest discover -s tests -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gesture_core import classify, make_hand
from controller import GestureDecisionEngine
from scenes import PresentationScene, MediaScene, SLIDES

SHAPES = ["open_palm", "fist", "victory", "thumb_up", "ok",
          "point_up", "point_left", "point_right"]


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class TestGestureCore(unittest.TestCase):
    def test_all_shapes(self):
        for s in SHAPES:
            self.assertEqual(classify(make_hand(s)), s, "手势 %s 识别错误" % s)

    def test_mirrored_hand(self):
        # 方向手势以屏幕坐标为准，镜像后左右互换；其余手势应保持不变
        swap = {"point_left": "point_right", "point_right": "point_left"}
        for s in SHAPES:
            self.assertEqual(classify(make_hand(s, mirror=True)), swap.get(s, s),
                             "镜像手势 %s 识别错误" % s)

    def test_scale_robust(self):
        for s in SHAPES:
            self.assertEqual(classify(make_hand(s, scale=0.35)), s)

    def test_invalid_input(self):
        self.assertEqual(classify(None), "unknown")
        self.assertEqual(classify([(0, 0)] * 5), "unknown")


class TestEngine(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.eng = GestureDecisionEngine(clock=self.clock)

    def feed(self, g, n, sec=None):
        out = []
        for _ in range(n):
            out += self.eng.update(g, sec)
            self.clock.t += 1 / 30
        return out

    def test_stable_frames(self):
        self.assertEqual(self.feed("open_palm", 5), [])
        self.assertEqual(self.feed("open_palm", 1), ["play_pause"])

    def test_no_hand_silent(self):
        self.assertEqual(self.feed(None, 30), [])
        self.assertEqual(self.feed("unknown", 30), [])

    def test_cooldown(self):
        self.feed("open_palm", 6)
        self.feed(None, 5)
        self.assertEqual(self.feed("open_palm", 6), [])  # 冷却期内
        self.clock.t += 1.0
        self.feed(None, 5)
        self.assertEqual(self.feed("open_palm", 6), ["play_pause"])

    def test_confirm_required(self):
        self.assertEqual(self.feed("point_right", 20), [])  # 无确认手
        self.assertEqual(self.feed("point_right", 6, "ok"), ["next_page"])

    def test_confirm_disabled(self):
        eng = GestureDecisionEngine(clock=self.clock, require_confirm=False)
        out = []
        for _ in range(6):
            out += eng.update("point_right", None)
        self.assertEqual(out, ["next_page"])

    def test_continuous_repeat(self):
        out = self.feed("victory", 6)
        self.assertEqual(out, ["volume_up"])
        self.clock.t += 0.4
        self.assertEqual(self.feed("victory", 1), ["volume_up"])

    def test_jitter_filtered(self):
        # 抖动序列：目标手势从未连续稳定 => 不触发
        for _ in range(10):
            self.eng.update("open_palm")
            self.eng.update("fist")
        self.assertEqual(self.eng._fired_for_current, False)


class TestScenes(unittest.TestCase):
    def test_page_bounds(self):
        s = PresentationScene()
        for _ in range(20):
            s.handle("next_page")
        self.assertEqual(s.page, len(SLIDES) - 1)
        for _ in range(30):
            s.handle("prev_page")
        self.assertEqual(s.page, 0)

    def test_volume_bounds_and_mute(self):
        m = MediaScene()
        for _ in range(30):
            m.handle("volume_up")
        self.assertEqual(m.volume, 100)
        m.handle("mute")
        self.assertTrue(m.muted)
        m.handle("volume_up")
        self.assertFalse(m.muted)  # 调音量自动解除静音
        for _ in range(40):
            m.handle("volume_down")
        self.assertEqual(m.volume, 0)

    def test_play_pause_and_timer(self):
        m = MediaScene()
        m.handle("play_pause")
        self.assertTrue(m.playing)
        m.handle("play_pause")
        self.assertFalse(m.playing)
        m.handle("timer_toggle")
        self.assertTrue(m.timer_on)


if __name__ == "__main__":
    unittest.main()
