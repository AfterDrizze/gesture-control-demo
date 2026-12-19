# -*- coding: utf-8 -*-
"""
接口桩（契约 C 的可执行版本）—— 组长搭好，组员对着填。

用法：
  1. 每个函数上方写清"输入 / 输出 / 谁实现 / 怎么自测"。
  2. 标着 【已有】的函数原型里已实现，负责人只需理解与维护，不要重写。
  3. 标着 【待实现】的函数目前抛 NotImplementedError，负责人填完即可。
  4. 谁都只改自己负责的函数，不要改别人的文件。

这是全组唯一的口径。函数签名以本文件为准，原型里的同名函数若不一致，由负责人改到一致。
"""
import sys
import os

# 让本文件既能在 starter-kit 目录、也能在拷入原型项目根后 import 到原型模块
_HERE = os.path.dirname(os.path.abspath(__file__))
_PROTO = os.path.join(os.path.dirname(os.path.dirname(_HERE)), "prototype", "手势控制无接触演示系统")
for _p in (_HERE, _PROTO):
    if os.path.exists(os.path.join(_p, "gesture_core.py")) and _p not in sys.path:
        sys.path.insert(0, _p)
        break

# 契约 A / B 的字符串表（唯一标准，禁止各自硬编码别的手势名/动作名）
GESTURE_NAMES = [
    "ok", "open_palm", "fist", "victory", "thumb_up", "point_right",
    "point_left", "point_up", "bend_index", "bend_middle", "bend_ring",
    "bend_pinky", "index_up", "index_down", "middle_up", "unknown",
]
ACTION_NAMES = [
    "next_page", "prev_page", "play_pause", "open_local_video",
    "volume_up", "volume_down", "mute", "timer_toggle",
    "rate_100", "rate_050", "rate_075", "rate_125", "rate_150",
]

# 网页注入用的状态结构（组长组装，传给 window.gestureUI.setState）
# {"page": int, "scene": str, "playing": bool, "muted": bool,
#  "volume": int, "rate": float, "timerRunning": bool, "timerSec": float}
# 网页注入用的 HUD 结构（组长组装，传给 window.gestureUI.setHud）
# {"primary": str, "secondary": str, "action": str, "protect": str, "fps": float}


# ---------------------------------------------------------------------------
# 【后端 · 待实现】采集入口
# 输入：无（用 cv2.VideoCapture(camera, cv2.CAP_DSHOW) 打开摄像头）
# 输出：21 个归一化关键点 [(x, y), ...]；无手或摄像头失败返回 None
# 提示：真实逻辑可参考原型 main.py 第 64~95 行（hands.process + [(p.x, p.y) ...]）
#       把那段从主循环里抽出来放进这个函数，主循环改成调用它。
# 自测：python selftest_backend.py
# ---------------------------------------------------------------------------
def read_landmarks():
    raise NotImplementedError("后端（组员三）请实现 read_landmarks()")


# ---------------------------------------------------------------------------
# 【后端 · 待实现】场景执行入口
# 输入：契约 B 的一个动作名字符串（ACTION_NAMES 之一）
# 输出：更新后的场景状态 dict（至少含 page/playing/muted/volume/rate/timerRunning）
# 提示：真实逻辑可参考原型 scenes.py 的 PresentationScene.handle / MediaScene.handle。
#       本函数统一收口两个场景，供主循环与网页状态注入共用。
# 自测：python selftest_backend.py
# ---------------------------------------------------------------------------
def apply_action(action):
    raise NotImplementedError("后端（组员三）请实现 apply_action(action)")


# ---------------------------------------------------------------------------
# 【算法 · 已有】识别：原型 gesture_core.py 已实现，负责人维护 + 调参 + 补测
# 输入 lm：21 个归一化关键点；输出：契约 A 的手势名字符串
# classify     = 基础版（配合 GESTURE_MAP）
# classify_v2  = Qt 交互版（配合 QT_GESTURE_MAP，网页展示建议用这个）
# make_hand(shape, ...) 合成手型，供无摄像头自测
# 自测：python selftest_algo.py
# ---------------------------------------------------------------------------
from gesture_core import classify, classify_v2, make_hand  # noqa: E402


# ---------------------------------------------------------------------------
# 【算法 · 已有】决策：原型 controller.py 的 GestureDecisionEngine 已实现
# 输入：主手势名 primary、副（确认）手势名 secondary
# 输出：本帧动作名列表（契约 B，可为空）
# 内含稳定帧 / 冷却 / 双手确认 / 无手静默四道防误触关卡，参数集中在文件顶部。
# 自测：python selftest_algo.py
# ---------------------------------------------------------------------------
from controller import GestureDecisionEngine, GESTURE_MAP, QT_GESTURE_MAP  # noqa: E402
