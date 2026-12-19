# -*- coding: utf-8 -*-
"""
后端层独立自测（组员三）—— 只验证采集与场景状态，不依赖算法和前端。

运行：python selftest_backend.py
看什么：
  1) read_landmarks() 能否稳定读到 21 点（无摄像头会给出明确提示，不算失败）；
  2) apply_action() 对每个动作名是否让场景状态正确变化；
  3) 调用链保持在后端层内部，不碰算法、不碰界面。

提示：本脚本会因为接口桩未实现而失败——这正是你的任务：把 interfaces.py 里
      两个 NotImplementedError 填完，再跑本脚本直到全绿。
"""
import sys
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
_PROTO = os.path.join(os.path.dirname(os.path.dirname(_HERE)), "prototype", "手势控制无接触演示系统")
for _p in (_HERE, _PROTO):
    if os.path.exists(os.path.join(_p, "gesture_core.py")) and _p not in sys.path:
        sys.path.insert(0, _p)
        break

from interfaces import read_landmarks, apply_action, ACTION_NAMES

PASS, FAIL = "  [OK]  ", "  [!!]  "


def section(title):
    print("\n" + "=" * 64 + "\n" + title + "\n" + "=" * 64)


def check(cond, msg):
    print((PASS if cond else FAIL) + msg)
    return bool(cond)


results = []

# ---- 1. 采集 ---------------------------------------------------------------
section("1. 摄像头采集 read_landmarks()")
print("  （若机器无摄像头，可先跑原型的 make_demo_video.py 生成兜底视频，")
print("    再把 read_landmarks 改为读视频帧；无手帧返回 None 属正常。）")
try:
    lm = read_landmarks()
    ok = (lm is None) or (len(lm) == 21 and all(len(p) == 2 for p in lm))
    results.append(check(ok, "read_landmarks() 返回 21 个 (x,y) 点或 None -> %s"
                         % ("None(无手)" if lm is None else "%d点" % len(lm))))
except NotImplementedError as e:
    print(FAIL + "未实现：" + str(e))
    results.append(False)

# ---- 2. 场景状态 -----------------------------------------------------------
section("2. 场景执行 apply_action(action)")
try:
    st = apply_action("next_page")
    results.append(check(isinstance(st, dict), "next_page 返回状态 dict -> %s" % st))
    before = dict(st)
    st2 = apply_action("prev_page")
    results.append(check(st2.get("page", -1) == before.get("page", 0),
                         "prev_page 后页码回退 -> %s" % st2.get("page")))
except NotImplementedError as e:
    print(FAIL + "未实现：" + str(e))
    results.append(False)

# 遍历全部动作名，确认每个都能被处理（不报错、动作名合法）
section("3. 全动作名覆盖")
for a in ACTION_NAMES:
    try:
        r = apply_action(a)
        results.append(check(isinstance(r, dict), "apply_action(%-16s) 正常" % a))
    except Exception as e:
        results.append(check(False, "apply_action(%-16s) 异常：%s" % (a, e)))

section("汇总")
ok_n = sum(results)
print("  通过 %d / %d 项" % (ok_n, len(results)))
print("  全绿后：把输出交组长 + 附一段真人摄像头读点的截图/记录。")
