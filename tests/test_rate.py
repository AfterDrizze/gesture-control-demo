# -*- coding: utf-8 -*-
"""倍速手势单元测试：四档弯指分类 + Qt 映射引擎触发。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gesture_core import classify_v2, make_hand, palm_horizontal
from controller import GestureDecisionEngine, QT_GESTURE_MAP


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class TestRateGestures(unittest.TestCase):
    def test_bend_shapes(self):
        for s in ("bend_index", "bend_middle", "bend_ring", "bend_pinky"):
            self.assertEqual(classify_v2(make_hand(s)), s, "弯指手势 %s" % s)
        self.assertEqual(classify_v2(make_hand("open_palm")), "open_palm")

    def test_engine_rate_actions(self):
        clock = FakeClock()
        eng = GestureDecisionEngine(stable_frames=6, cooldown=0.8,
                                    require_confirm=False, clock=clock,
                                    gesture_map=QT_GESTURE_MAP)
        expect = {"bend_index": "rate_050", "bend_middle": "rate_075",
                  "bend_ring": "rate_125", "bend_pinky": "rate_150",
                  "open_palm": "rate_100", "ok": "open_local_video"}
        for g, act in expect.items():
            out = []
            for _ in range(6):
                out += eng.update(g)
                clock.t += 1 / 30
            self.assertEqual(out, [act], "手势 %s 应触发 %s" % (g, act))
            clock.t += 1.0  # 越过冷却

    def test_fist_play_pause(self):
        clock = FakeClock()
        eng = GestureDecisionEngine(stable_frames=6, cooldown=0.8,
                                    require_confirm=False, clock=clock,
                                    gesture_map=QT_GESTURE_MAP)
        self.assertEqual(classify_v2(make_hand("fist")), "fist")
        out = []
        for _ in range(6):
            out += eng.update("fist")
            clock.t += 1 / 30
        self.assertEqual(out, ["play_pause"])
        for _ in range(6):  # 握拳不放：冷却+单次触发不连发
            out += eng.update("fist")
            clock.t += 1 / 30
        self.assertEqual(out, ["play_pause"])
        for _ in range(6):  # 松手再做拳：第二次切换
            eng.update(None)
        clock.t += 1.0  # 松手间隔越过冷却
        for _ in range(6):
            out += eng.update("fist")
            clock.t += 1 / 30
        self.assertEqual(out, ["play_pause", "play_pause"])

    def test_victory_timer_toggle(self):
        clock = FakeClock()
        eng = GestureDecisionEngine(stable_frames=6, cooldown=0.8,
                                    require_confirm=True, clock=clock,
                                    gesture_map=QT_GESTURE_MAP)
        self.assertEqual(classify_v2(make_hand("victory")), "victory")
        out = []
        for _ in range(6):
            out += eng.update("victory")
            clock.t += 1 / 30
        self.assertEqual(out, ["timer_toggle"])

    def test_palm_swipe_direction(self):
        base = make_hand("open_palm")
        self.assertEqual(palm_horizontal(base, base), 0.0)  # 静止不触发
        right = make_hand("open_palm", dx=0.02)
        left = make_hand("open_palm", dx=-0.02)
        self.assertGreater(palm_horizontal(right, base), 0.01)  # 右挥 => 正方向
        self.assertLess(palm_horizontal(left, base), -0.01)
        self.assertEqual(palm_horizontal(make_hand("open_palm", dx=0.0005), base), 0.0)  # 死区
        self.assertEqual(palm_horizontal(base, None), 0.0)  # 无上一帧不触发


if __name__ == "__main__":
    unittest.main()
