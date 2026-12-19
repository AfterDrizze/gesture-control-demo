# -*- coding: utf-8 -*-
"""手势识别核心模块：纯几何计算，不依赖摄像头与第三方库，便于单元测试。

输入为 MediaPipe Hands 的 21 个关键点（归一化坐标，y 轴向下），
输出为手势类别字符串。识别规则全部基于指尖-关节距离与角度，
阈值集中在本文件顶部，方便答辩时讲解与调参。
"""
import math

WRIST = 0
THUMB_TIP, THUMB_IP = 4, 3
INDEX_TIP, INDEX_PIP, INDEX_MCP = 8, 6, 5
MIDDLE_TIP, MIDDLE_PIP, MIDDLE_MCP = 12, 10, 9
RING_TIP, RING_PIP = 16, 14
PINKY_TIP, PINKY_PIP, PINKY_MCP = 20, 18, 17

# 伸直判定：指尖到腕距离 > 近端关节到腕距离 * 该系数
EXTEND_RATIO = 1.12
# 捏合判定：拇指尖-食指尖距离 < 手掌尺寸 * 该系数
PINCH_RATIO = 0.28
# OK 手势判定：其余三指至少两指伸直，且捏合成立
OK_MIN_EXTENDED = 2


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def palm_size(lm):
    """手掌参考尺寸：腕到中指根的距离，用于尺度归一化。"""
    return max(dist(lm[WRIST], lm[MIDDLE_MCP]), 1e-6)


def finger_extended(lm, tip, pip):
    """指尖比近端关节离腕更远 => 视为伸直（对旋转有一定鲁棒性）。"""
    return dist(lm[tip], lm[WRIST]) > dist(lm[pip], lm[WRIST]) * EXTEND_RATIO


def thumb_extended(lm):
    """拇指用指尖-小指根距离与指间关节对比，避免握拳误判。"""
    return dist(lm[THUMB_TIP], lm[PINKY_MCP]) > dist(lm[THUMB_IP], lm[PINKY_MCP]) * 1.05


def classify(lm):
    """返回手势类别：open_palm/fist/point_up/victory/thumb_up/ok/point_left/point_right/unknown"""
    if lm is None or len(lm) < 21:
        return "unknown"
    idx = finger_extended(lm, INDEX_TIP, INDEX_PIP)
    mid = finger_extended(lm, MIDDLE_TIP, MIDDLE_PIP)
    ring = finger_extended(lm, RING_TIP, RING_PIP)
    pinky = finger_extended(lm, PINKY_TIP, PINKY_PIP)
    th = thumb_extended(lm)
    n_ext = sum([idx, mid, ring, pinky])

    # 捏合类：OK 手势（拇食捏合 + 其余三指伸开）
    pinch = dist(lm[THUMB_TIP], lm[INDEX_TIP]) < palm_size(lm) * PINCH_RATIO
    if pinch and sum([mid, ring, pinky]) >= OK_MIN_EXTENDED:
        return "ok"

    if n_ext == 4 and th:
        return "open_palm"
    if n_ext == 0:
        if th and lm[THUMB_TIP][1] < lm[WRIST][1] - 0.05 * palm_size(lm):
            return "thumb_up"
        return "fist"
    if idx and mid and not ring and not pinky:
        return "victory"
    if idx and not mid and not ring and not pinky:
        # 单食指水平指向 => 翻页方向手势
        dx = lm[INDEX_TIP][0] - lm[INDEX_MCP][0]
        dy = lm[INDEX_TIP][1] - lm[INDEX_MCP][1]
        if abs(dx) > 1.5 * abs(dy):
            return "point_right" if dx > 0 else "point_left"
        if dy < 0:
            return "point_up"
        return "unknown"
    return "unknown"


def hand_center(lm):
    return lm[WRIST]


def _base_flags(lm):
    idx = finger_extended(lm, INDEX_TIP, INDEX_PIP)
    mid = finger_extended(lm, MIDDLE_TIP, MIDDLE_PIP)
    ring = finger_extended(lm, RING_TIP, RING_PIP)
    pinky = finger_extended(lm, PINKY_TIP, PINKY_PIP)
    th = thumb_extended(lm)
    pinch = dist(lm[THUMB_TIP], lm[INDEX_TIP]) < palm_size(lm) * PINCH_RATIO
    return idx, mid, ring, pinky, th, pinch


def classify_v2(lm):
    """Qt 交互版分类：新增单中指、单食指向下；拇指只认朝上（左右由连续方向给出）。"""
    if lm is None or len(lm) < 21:
        return "unknown"
    idx, mid, ring, pinky, th, pinch = _base_flags(lm)
    n_ext = sum([idx, mid, ring, pinky])
    if pinch and sum([mid, ring, pinky]) >= OK_MIN_EXTENDED:
        return "ok"
    if n_ext == 4 and th:
        return "open_palm"
    if n_ext == 3 and th:
        # 张掌基础上单独弯一根手指 => 倍速档位
        if not idx:
            return "bend_index"
        if not mid:
            return "bend_middle"
        if not ring:
            return "bend_ring"
        if not pinky:
            return "bend_pinky"
    # 单食指：用手链 MCP→PIP→指尖 的垂直方向判上下（朝下时指尖距腕近，不能用伸直判据）
    if not mid and not ring and not pinky:
        dx = lm[INDEX_TIP][0] - lm[INDEX_MCP][0]
        dy = lm[INDEX_TIP][1] - lm[INDEX_MCP][1]
        if abs(dx) > 1.5 * abs(dy):
            return "point_right" if dx > 0 else "point_left"
        v1 = lm[INDEX_PIP][1] - lm[INDEX_MCP][1]
        v2 = lm[INDEX_TIP][1] - lm[INDEX_PIP][1]
        if v1 < -0.05 * palm_size(lm) and v2 < 0:
            return "index_up"
        if v1 > 0.05 * palm_size(lm) and v2 > 0:
            return "index_down"
    if n_ext == 0:
        if th and lm[THUMB_TIP][1] < lm[WRIST][1] - 0.05 * palm_size(lm):
            return "thumb_up"
        return "fist"
    if n_ext == 1:
        if mid:
            return "middle_up"
    if idx and mid and not ring and not pinky:
        return "victory"
    return "unknown"


def continuous_direction(lm, shape):
    """连续方向向量（镜像屏幕坐标，x 右为正、y 上为正），带死区。

    thumb_up 取拇指 MCP→指尖 的水平分量；index/middle 取 PIP→指尖 的垂直分量。
    """
    if lm is None or len(lm) < 21:
        return 0.0
    s = palm_size(lm)
    if shape == "thumb_up":
        dx = (lm[THUMB_TIP][0] - lm[1][0]) / s
        return dx if abs(dx) > 0.15 else 0.0
    if shape in ("index_up", "index_down", "middle_up"):
        tip, pip = (INDEX_TIP, INDEX_PIP) if shape != "middle_up" else (MIDDLE_TIP, MIDDLE_PIP)
        dy = (lm[pip][1] - lm[tip][1]) / s
        return dy if abs(dy) > 0.15 else 0.0
    return 0.0


def palm_horizontal(lm, prev_lm, deadzone=0.012):
    """掌心（中指根）相邻帧水平位移，按手掌尺寸归一化；右为正，死区内为0。
    静止手（含手型自身不对称）不触发，只有整手右挥才产生正方向。"""
    if not lm or not prev_lm or len(lm) != 21 or len(prev_lm) != 21:
        return 0.0
    palm = palm_size(lm)
    if palm < 1e-6:
        return 0.0
    dx = (lm[9][0] - prev_lm[9][0]) / palm
    return dx if abs(dx) >= deadzone else 0.0


def make_hand(shape="open_palm", cx=0.5, cy=0.6, scale=0.2, mirror=False, dx=0.0):
    """合成 21 点手型，用于无摄像头单元测试与合成视频演示。

    shape 取值同 classify 输出；mirror=True 生成镜像手（模拟另一只手）。
    坐标为归一化浮点，y 向下。每根手指按 MCP→PIP→DIP→TIP 链条显式赋值。
    """
    s = scale
    lm = [(0.0, 0.0)] * 21
    lm[WRIST] = (cx, cy)

    def chain(ids, pts):
        for i, p in zip(ids, pts):
            lm[i] = p

    def finger(mcp_x, ext=True, spread=0.0):
        mx = cx + mcp_x * s
        if ext:
            return [(mx, cy - 0.55 * s), (mx + spread * 0.3 * s, cy - 0.9 * s),
                    (mx + spread * 0.6 * s, cy - 1.1 * s), (mx + spread * s, cy - 1.3 * s)]
        return [(mx, cy - 0.55 * s), (mx, cy - 0.72 * s),
                (mx, cy - 0.6 * s), (mx, cy - 0.48 * s)]

    # 默认全伸开
    chain((1, 2, 3, 4), [(cx - 0.35 * s, cy - 0.15 * s), (cx - 0.55 * s, cy - 0.3 * s),
                         (cx - 0.7 * s, cy - 0.42 * s), (cx - 0.85 * s, cy - 0.55 * s)])
    chain((5, 6, 7, 8), finger(-0.3, True, -0.1))
    chain((9, 10, 11, 12), finger(-0.05, True, 0.0))
    chain((13, 14, 15, 16), finger(0.2, True, 0.1))
    chain((17, 18, 19, 20), finger(0.45, True, 0.2))
    folded_thumb = [(cx - 0.3 * s, cy - 0.15 * s), (cx - 0.2 * s, cy - 0.25 * s),
                    (cx - 0.1 * s, cy - 0.3 * s), (cx - 0.05 * s, cy - 0.35 * s)]

    if shape == "fist":
        for ids, mx in (((5, 6, 7, 8), -0.3), ((9, 10, 11, 12), -0.05),
                        ((13, 14, 15, 16), 0.2), ((17, 18, 19, 20), 0.45)):
            chain(ids, finger(mx, False))
        chain((1, 2, 3, 4), folded_thumb)
    elif shape == "victory":
        chain((13, 14, 15, 16), finger(0.2, False))
        chain((17, 18, 19, 20), finger(0.45, False))
        chain((1, 2, 3, 4), folded_thumb)
        chain((5, 6, 7, 8), finger(-0.35, True, -0.35))
        chain((9, 10, 11, 12), finger(0.05, True, 0.15))
    elif shape in ("point_up", "index_up"):
        for ids, mx in (((9, 10, 11, 12), -0.05), ((13, 14, 15, 16), 0.2),
                        ((17, 18, 19, 20), 0.45)):
            chain(ids, finger(mx, False))
        chain((1, 2, 3, 4), folded_thumb)
    elif shape == "thumb_up":
        for ids, mx in (((5, 6, 7, 8), -0.3), ((9, 10, 11, 12), -0.05),
                        ((13, 14, 15, 16), 0.2), ((17, 18, 19, 20), 0.45)):
            chain(ids, finger(mx, False))
        chain((1, 2, 3, 4), [(cx - 0.3 * s, cy - 0.2 * s), (cx - 0.32 * s, cy - 0.5 * s),
                             (cx - 0.32 * s, cy - 0.75 * s), (cx - 0.3 * s, cy - 1.0 * s)])
    elif shape == "ok":
        chain((1, 2, 3, 4), [(cx - 0.35 * s, cy - 0.2 * s), (cx - 0.4 * s, cy - 0.45 * s),
                             (cx - 0.35 * s, cy - 0.7 * s), (cx - 0.28 * s, cy - 0.88 * s)])
        chain((5, 6, 7, 8), [(cx - 0.3 * s, cy - 0.55 * s), (cx - 0.4 * s, cy - 0.75 * s),
                             (cx - 0.35 * s, cy - 0.85 * s), (cx - 0.26 * s, cy - 0.9 * s)])
    elif shape in ("point_left", "point_right"):
        for ids, mx in (((9, 10, 11, 12), -0.05), ((13, 14, 15, 16), 0.2),
                        ((17, 18, 19, 20), 0.45)):
            chain(ids, finger(mx, False))
        chain((1, 2, 3, 4), folded_thumb)
        sign = 1 if shape == "point_right" else -1
        chain((5, 6, 7, 8), [(cx, cy - 0.5 * s), (cx + sign * 0.4 * s, cy - 0.52 * s),
                             (cx + sign * 0.7 * s, cy - 0.54 * s), (cx + sign * 1.0 * s, cy - 0.55 * s)])
    elif shape in ("bend_index", "bend_middle", "bend_ring", "bend_pinky"):
        ids, mx = {"bend_index": ((5, 6, 7, 8), -0.3),
                   "bend_middle": ((9, 10, 11, 12), -0.05),
                   "bend_ring": ((13, 14, 15, 16), 0.2),
                   "bend_pinky": ((17, 18, 19, 20), 0.45)}[shape]
        chain(ids, finger(mx, False))
    elif shape == "middle_up":
        for ids, mx in (((5, 6, 7, 8), -0.3), ((13, 14, 15, 16), 0.2),
                        ((17, 18, 19, 20), 0.45)):
            chain(ids, finger(mx, False))
        chain((1, 2, 3, 4), folded_thumb)
    elif shape == "index_down":
        for ids, mx in (((9, 10, 11, 12), -0.05), ((13, 14, 15, 16), 0.2),
                        ((17, 18, 19, 20), 0.45)):
            chain(ids, finger(mx, False))
        chain((1, 2, 3, 4), folded_thumb)
        chain((5, 6, 7, 8), [(cx - 0.3 * s, cy - 0.55 * s), (cx - 0.3 * s, cy - 0.3 * s),
                             (cx - 0.3 * s, cy - 0.1 * s), (cx - 0.3 * s, cy + 0.1 * s)])
    if mirror:
        lm = [(2 * cx - x, y) for (x, y) in lm]
    if dx:
        lm = [(x + dx, y) for (x, y) in lm]
    return lm
