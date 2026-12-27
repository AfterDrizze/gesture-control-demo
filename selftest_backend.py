# -*- coding: utf-8 -*-
"""后端自测。默认做离线测试并尝试采集 60 帧，绝不保存摄像头画面。

python selftest_backend.py --offline
python selftest_backend.py --frames 150
python selftest_backend.py --offline --video backend_demo.webm
"""
import argparse
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import cv2
import numpy as np

import scenes
from interfaces import ACTION_NAMES, apply_action, read_landmarks


class StateTests(unittest.TestCase):
    def setUp(self):
        self.now = 0.0
        replacement = patch.object(scenes, "backend", scenes.SceneController(lambda: self.now))
        replacement.start()
        self.addCleanup(replacement.stop)

    def test_contract(self):
        fields = dict(page=int, scene=str, playing=bool, muted=bool, volume=int,
                      rate=float, timerRunning=bool, timerSec=float)
        self.assertEqual(len(ACTION_NAMES), 13)
        for action in ACTION_NAMES:
            with self.subTest(action=action):
                state = apply_action(action)
                self.assertEqual({k: type(v) for k, v in state.items()}, fields)

    def test_page_and_bounds(self):
        self.assertEqual(apply_action("prev_page")["page"], 1)
        first = apply_action("next_page")
        self.assertEqual(first["page"], 2)
        self.assertEqual(apply_action("prev_page")["page"], first["page"] - 1)
        for _ in range(len(scenes.SLIDES) + 2):
            state = apply_action("next_page")
        self.assertEqual(state["page"], len(scenes.SLIDES))

    def test_video_and_switch(self):
        state = apply_action("open_local_video")
        self.assertEqual(state["scene"], "媒体控制")
        self.assertTrue(state["playing"])
        self.assertFalse(apply_action("play_pause")["playing"])
        self.assertTrue(apply_action("play_pause")["playing"])
        apply_action("rate_125")
        slide = apply_action("next_page")
        self.assertEqual(slide["scene"], "演示翻页")
        self.assertEqual(slide["rate"], 1.25)
        self.assertEqual(apply_action("rate_100")["scene"], "演示翻页")
        self.assertEqual(apply_action("timer_toggle")["scene"], "演示翻页")

    def test_volume_and_mute(self):
        self.assertTrue(apply_action("mute")["muted"])
        self.assertFalse(apply_action("mute")["muted"])
        for action, value, limit in [("volume_up", 55, 100), ("volume_down", 95, 0)]:
            apply_action("mute")
            state = apply_action(action)
            self.assertEqual(state["volume"], value)
            self.assertFalse(state["muted"])
            for _ in range(25):
                state = apply_action(action)
            self.assertEqual(state["volume"], limit)

    def test_rates(self):
        for suffix, rate in [("050", 0.5), ("075", 0.75), ("125", 1.25),
                             ("150", 1.5), ("100", 1.0)]:
            self.assertEqual(apply_action("rate_" + suffix)["rate"], rate)

    def test_timer_accumulates_only_running_time(self):
        self.assertTrue(apply_action("timer_toggle")["timerRunning"])
        self.now = 2.5
        self.assertEqual(apply_action("mute")["timerSec"], 2.5)
        self.assertFalse(apply_action("timer_toggle")["timerRunning"])
        self.now = 100.0
        self.assertEqual(apply_action("timer_toggle")["timerSec"], 2.5)
        self.now += 1.25
        self.assertEqual(apply_action("timer_toggle")["timerSec"], 3.75)

    def test_invalid_action_and_snapshot_isolation(self):
        state = apply_action("next_page")
        snapshot = dict(state)
        state["page"] = 999
        for invalid in ("", "rate_999", None, 42):
            self.assertEqual(apply_action(invalid), snapshot)


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.camera = scenes.LandmarkReader()
        camera = patch.object(scenes, "camera", self.camera)
        camera.start()
        self.addCleanup(camera.stop)
        self.addCleanup(self.camera.close)

    @patch("cv2.VideoCapture")
    def test_open_failure_and_backoff(self, factory):
        factory.return_value.isOpened.return_value = False
        with patch("scenes.time.monotonic", return_value=1):
            self.assertIsNone(read_landmarks())
            self.assertIsNone(read_landmarks())
        self.assertTrue(self.camera.error)
        factory.return_value.release.assert_called_once()
        factory.assert_called_once_with(0, cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY)

    @patch("cv2.VideoCapture")
    def test_read_failure_and_reconnect(self, factory):
        cap = factory.return_value
        cap.read.return_value = (False, None)
        with patch("scenes.time.monotonic", return_value=0):
            self.assertIsNone(read_landmarks())
        cap.release.assert_called_once()
        cap.read.return_value = (True, np.zeros((2, 2, 3), np.uint8))
        with patch("scenes.time.monotonic", return_value=2), patch.object(
                self.camera, "detect", return_value=None):
            self.assertIsNone(read_landmarks())
        self.assertIsNone(self.camera.error)
        self.assertEqual(factory.call_count, 2)

    @patch("cv2.VideoCapture")
    def test_mirror_rgb_points_reuse_and_release(self, factory):
        frame = np.array([[[1, 2, 3], [4, 5, 6]]], dtype=np.uint8)
        factory.return_value.read.return_value = (True, frame)
        hands = self.camera.hands = Mock()
        points = [SimpleNamespace(x=i / 20, y=0.5) for i in range(21)]
        hands.process.return_value.multi_hand_landmarks = [SimpleNamespace(landmark=points)]
        self.assertEqual(read_landmarks(), [(i / 20, 0.5) for i in range(21)])
        np.testing.assert_array_equal(hands.process.call_args.args[0], [[[6, 5, 4], [3, 2, 1]]])
        points.pop()
        self.assertIsNone(read_landmarks())
        points.append(SimpleNamespace(x=float("nan"), y=0.3))
        self.assertIsNone(read_landmarks())
        hands.process.return_value.multi_hand_landmarks = None
        self.assertIsNone(read_landmarks())
        self.assertIsNone(self.camera.error)
        factory.assert_called_once()
        self.camera.close()
        self.camera.close()
        hands.close.assert_called_once()
        factory.return_value.release.assert_called_once()

    def test_mediapipe_on_blank_frame(self):
        frame = np.zeros((240, 320, 3), np.uint8)
        self.assertIsNone(self.camera.detect(frame))
        detector = self.camera.hands
        self.assertIsNone(self.camera.detect(frame))
        self.assertIs(self.camera.hands, detector)

    def test_video_source_without_camera(self):
        # 验证实际的 OpenCV 解码 → MediaPipe → 无手静默和文件结束释放。
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / "blank.avi")
            writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"MJPG"), 10, (320, 240))
            try:
                self.assertTrue(writer.isOpened())
                for _ in range(3):
                    writer.write(np.zeros((240, 320, 3), np.uint8))
            finally:
                writer.release()
            self.camera.source = path
            try:
                for _ in range(3):
                    self.assertIsNone(read_landmarks())
                    self.assertIsNone(self.camera.error)
                self.assertIsNone(read_landmarks())
                self.assertIsNotNone(self.camera.error)
                self.assertIsNone(self.camera.cap)
                self.assertIsNone(self.camera.hands)
            finally:
                self.camera.close()


class DemoTests(unittest.TestCase):
    def test_qt_demo_sequence(self):
        from make_demo_video import simulate
        from interfaces import GESTURE_NAMES
        seen, actions = set(), []
        for _, _, _, _, gesture, events, controller in simulate():
            seen.add(gesture)
            actions.extend(events)
        # point_up 是基础版名称；同一姿势在 Qt 版中识别为 index_up。
        self.assertEqual(seen, set(GESTURE_NAMES) - {"point_up"})
        self.assertEqual(actions[:3], ["rate_100", "next_page", "open_local_video"])
        self.assertEqual(actions.count("next_page"), 1)
        self.assertEqual(actions.count("play_pause"), 2)
        self.assertEqual(actions.count("timer_toggle"), 2)
        self.assertEqual([a for a in actions if a.startswith("rate_")],
                         ["rate_100", "rate_050", "rate_075", "rate_125", "rate_150", "rate_100"])
        state = controller.snapshot()
        self.assertGreater(state["volume"], 50)
        self.assertTrue(state["playing"])
        self.assertFalse(state["timerRunning"])
        self.assertAlmostEqual(state["timerSec"], 17.7)

    def test_original_assets_protected(self):
        from make_demo_video import generate
        with patch("cv2.VideoWriter") as writer:
            for filename in ("demo_video.mp4", "demo_video.webm"):
                with self.assertRaises(ValueError):
                    generate(Path(__file__).with_name(filename))
        writer.assert_not_called()


def probe_camera(frames):
    """设备不可用时明确跳过，不把无手或合成数据记为真人检测成功。"""
    detected = 0
    try:
        for i in range(frames):
            points = read_landmarks()
            if scenes.camera.error:
                if not i and scenes.camera.error == "无法打开视频源":
                    print("[跳过] 摄像头无法打开，未做真人采集。")
                    return True
                print("[失败] 第 %d 帧采集异常：%s" % (i + 1, scenes.camera.error))
                return False
            if points is not None:
                if len(points) != 21 or not np.isfinite(points).all():
                    return False
                detected += 1
        print("摄像头读取 %d 帧，检测到完整 21 点 %d 帧，检出比例 %.1f%%" %
              (frames, detected, 100 * detected / frames))
        if not detected:
            print("[跳过] 未检测到手，无法验证真人关键点。")
        return True
    finally:
        scenes.camera.close()


def check_video(path):
    from make_demo_video import FPS, W, H, SCRIPT
    cap = cv2.VideoCapture(path)
    count = 0
    try:
        if not cap.isOpened() or abs(cap.get(cv2.CAP_PROP_FPS) - FPS) > 0.1:
            print("[失败] 视频无法打开或帧率错误")
            return False
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if frame.shape[:2] != (H, W):
                print("[失败] 视频分辨率错误")
                return False
            count += 1
    finally:
        cap.release()
    expected = sum(item[1] for item in SCRIPT)
    print("演示视频解码 %d / %d 帧，%d × %d，%d FPS" % (count, expected, W, H, FPS))
    return count == expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="不打开真实摄像头")
    parser.add_argument("--frames", type=int, default=60, help="真实摄像头采集帧数")
    parser.add_argument("--video", help="附加检查本组新生成的演示视频")
    args = parser.parse_args()
    if args.frames < 1:
        parser.error("--frames 必须为正数")
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    ok = unittest.TextTestRunner(verbosity=2, stream=sys.stdout).run(suite).wasSuccessful()
    if not args.offline:
        ok = probe_camera(args.frames) and ok
    if args.video:
        ok = check_video(args.video) and ok
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
