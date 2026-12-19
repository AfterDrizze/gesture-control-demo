# -*- coding: utf-8 -*-
"""
算法层独立自测（组员一）—— 不需要摄像头、不需要界面、不需要网络。

运行：python selftest_algo.py
看什么：
  1) 合成手型能否被识别成契约 A 的手势名；
  2) 防误触四道关卡是否生效（稳定帧 / 冷却 / 双手确认 / 无手静默）；
  3) 动作名是否都在契约 B 里。
通过后把输出截图交给组长。
"""
import sys
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
_PROTO = os.path.join(os.path.dirname(os.path.dirname(_HERE)), "prototype", "手势控制无接触演示系统")
for _p in (_HERE, _PROTO):
    if os.path.exists(os.path.join(_p, "gesture_core.py")) and _p not in sys.path:
        sys.path.insert(0, _p)
        break

from interfaces import (classify, classify_v2, make_hand, GestureDecisionEngine,
                        QT_GESTURE_MAP, GESTURE_NAMES, ACTION_NAMES)

PASS, FAIL = "  [OK]  ", "  [!!]  "


def section(title):
    print("\n" + "=" * 64 + "\n" + title + "\n" + "=" * 64)


def check(cond, msg):
    print((PASS if cond else FAIL) + msg)
    return bool(cond)


results = []

# ---- 1. 合成手型 → 识别 ----------------------------------------------------
section("1. 合成手型识别（classify / classify_v2）")
shapes = ["fist", "victory", "open_palm", "thumb_up", "ok",
          "point_left", "point_right", "bend_index", "middle_up"]
for shape in shapes:
    lm = make_hand(shape)
    g1, g2 = classify(lm), classify_v2(lm)
    ok = (g1 in GESTURE_NAMES) and (g2 in GESTURE_NAMES)
    results.append(check(ok, "make_hand(%-12s) -> classify=%-12s classify_v2=%s"
                         % (shape, g1, g2)))

# 无手 / 残缺输入必须静默为 unknown
results.append(check(classify(None) == "unknown", "classify(None) -> unknown"))
results.append(check(classify([(0, 0)] * 5) == "unknown", "残缺关键点(5点) -> unknown"))

# ---- 2. 防误触四道关卡 -----------------------------------------------------
section("2. 防误触四道关卡（GestureDecisionEngine）")

# (a) 无手静默：连续喂 None，不应产生任何动作
eng = GestureDecisionEngine(gesture_map=QT_GESTURE_MAP)
acts = []
for _ in range(10):
    acts += eng.update(None, None)
results.append(check(len(acts) == 0, "无手静默：连续10帧无手，动作数=0"))

# (b) 稳定帧：手势需要连续 STABLE_FRAMES 帧才触发，单帧不触发
eng = GestureDecisionEngine(gesture_map=QT_GESTURE_MAP)
one = eng.update("open_palm", None)          # 基础版映射：open_palm -> rate_100
results.append(check(len(one) == 0, "稳定帧：单帧 open_palm 不触发"))
stable = []
for _ in range(eng.stable_frames + 1):
    stable += eng.update("open_palm", None)
results.append(check(len(stable) > 0, "稳定帧：连续 %d 帧后触发 -> %s"
                     % (eng.stable_frames, stable)))

# (c) 双手确认：选基础版 GESTURE_MAP（翻页需 OK 确认手）
from interfaces import GESTURE_MAP  # noqa: E402
eng = GestureDecisionEngine(gesture_map=GESTURE_MAP)
no_confirm = []
for _ in range(eng.stable_frames + 2):
    no_confirm += eng.update("point_right", None)   # 副手不是 ok
results.append(check("next_page" not in no_confirm,
                     "双手确认：翻页手势但无 OK 确认手 -> 被拦截"))

eng = GestureDecisionEngine(gesture_map=GESTURE_MAP)
with_confirm = []
for _ in range(eng.stable_frames + 2):
    with_confirm += eng.update("point_right", "ok")
results.append(check("next_page" in with_confirm,
                     "双手确认：翻页手势 + OK 确认手 -> 放行 -> %s" % with_confirm))

# (d) 冷却：同一手势触发后 COOLDOWN 秒内不重复（engine 内部按 monotonic 计时，
#     这里用自定义 clock 精确控制时间，验证冷却逻辑）
class Clock:
    def __init__(self):
        self.t = 1000.0
    def __call__(self):
        return self.t
    def advance(self, dt):
        self.t += dt

clk = Clock()
eng = GestureDecisionEngine(gesture_map=GESTURE_MAP, clock=clk, cooldown=0.8,
                            require_confirm=False)
first = []
for _ in range(eng.stable_frames):
    first += eng.update("open_palm", None)
clk.advance(0.1)
again = []
for _ in range(eng.stable_frames):
    again += eng.update("open_palm", None)
results.append(check(len(first) > 0 and len(again) == 0,
                     "冷却：触发后 0.1s 内重复手势不再触发"))

# ---- 3. 契约 B 校验 --------------------------------------------------------
section("3. 输出动作名校验（契约 B）")
bad = [a for a in first + stable + with_confirm if a not in ACTION_NAMES]
results.append(check(len(bad) == 0, "本脚本产生的动作名全部在契约 B 中"))

# ---- 汇总 ------------------------------------------------------------------
section("汇总")
ok_n = sum(results)
print("  通过 %d / %d 项" % (ok_n, len(results)))
if ok_n == len(results):
    print("  算法层自测通过，可把本页截图交组长。")
else:
    print("  存在未通过项：先调参/修逻辑，再交组长。")
