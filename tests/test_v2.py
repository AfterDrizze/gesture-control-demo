# -*- coding: utf-8 -*-
"""v2 交互手势单元测试：单中指/食指上下/拇指方向/连续方向向量。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gesture_core import classify_v2, continuous_direction, make_hand


class TestV2(unittest.TestCase):
    def test_shapes(self):
        for s in ("ok", "thumb_up", "index_up", "index_down", "middle_up",
                  "open_palm", "fist", "victory"):
            self.assertEqual(classify_v2(make_hand(s)), s, "v2 手势 %s" % s)

    def test_thumb_horizontal(self):
        lm = make_hand("thumb_up")
        self.assertEqual(classify_v2(lm), "thumb_up")
        # 拇指尖右偏 => 正方向（快进）
        tip = lm[4]
        lm[4] = (tip[0] + 0.25, tip[1])
        self.assertGreater(continuous_direction(lm, "thumb_up"), 0)
        lm[4] = (tip[0] - 0.5, tip[1])
        self.assertLess(continuous_direction(lm, "thumb_up"), 0)

    def test_index_vertical(self):
        lm = make_hand("index_up")
        self.assertGreater(continuous_direction(lm, "index_up"), 0)
        lm = make_hand("index_down")
        self.assertLess(continuous_direction(lm, "index_down"), 0)

    def test_middle_vertical(self):
        lm = make_hand("middle_up")
        self.assertGreater(continuous_direction(lm, "middle_up"), 0)

    def test_deadzone(self):
        lm = make_hand("thumb_up")
        lm[4] = (lm[1][0], lm[4][1])  # 水平分量为0 => 死区
        self.assertEqual(continuous_direction(lm, "thumb_up"), 0.0)


if __name__ == "__main__":
    unittest.main()
