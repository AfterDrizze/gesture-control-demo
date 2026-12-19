# -*- coding: utf-8 -*-
"""防误触决策引擎：把逐帧手势流转成"动作事件"。

设计要点（对应选题表"需避免只做简单手势映射，可设计场景和误触保护"）：
1. 稳定帧：手势需连续出现 STABLE_FRAMES 帧才生效，过滤瞬时抖动；
2. 冷却期：同一手势触发后 COOLDOWN 秒内不再重复触发；
3. 双手确认：翻页等高风险动作需另一只手同时比"OK"才放行；
4. 持续触发：音量类手势按住期间按固定间隔重复触发，松开即停；
5. 无手即静默：画面中无手时不产生任何动作。
引擎与界面、摄像头完全解耦，可用合成手势序列做单元测试。
"""
import time

STABLE_FRAMES = 6          # 连续稳定帧数（约 0.2s @30fps）
COOLDOWN = 0.8             # 同手势触发冷却（秒）
REPEAT_INTERVAL = 0.35     # 持续手势重复间隔（秒）
CONFIRM_GESTURE = "ok"     # 另一只手的确认手势

# 手势 -> (动作名, 是否持续触发, 是否需要双手确认)
GESTURE_MAP = {
    "point_right": ("next_page", False, True),
    "point_left": ("prev_page", False, True),
    "open_palm": ("play_pause", False, False),
    "fist": ("mute", False, False),
    "victory": ("volume_up", True, False),
    "thumb_up": ("volume_down", True, False),
    "point_up": ("timer_toggle", False, False),
}


# Qt 交互版映射：OK=播放本地视频；握拳=播放/暂停；剪刀手=计时开关；
# 张掌=恢复1.0倍速、张掌向右挥=下一页（界面层按掌心移动判定）；单独弯一指=四档倍速
QT_GESTURE_MAP = dict(GESTURE_MAP)
QT_GESTURE_MAP.pop("point_right", None)
QT_GESTURE_MAP.pop("point_left", None)
QT_GESTURE_MAP.update({
    "ok": ("open_local_video", False, False),
    "fist": ("play_pause", False, False),
    "victory": ("timer_toggle", False, False),
    "open_palm": ("rate_100", False, False),
    "bend_index": ("rate_050", False, False),
    "bend_middle": ("rate_075", False, False),
    "bend_ring": ("rate_125", False, False),
    "bend_pinky": ("rate_150", False, False),
})


class GestureDecisionEngine:
    def __init__(self, stable_frames=STABLE_FRAMES, cooldown=COOLDOWN,
                 repeat_interval=REPEAT_INTERVAL, require_confirm=True,
                 clock=time.monotonic, gesture_map=None):
        self.stable_frames = stable_frames
        self.cooldown = cooldown
        self.repeat_interval = repeat_interval
        self.require_confirm = require_confirm
        self.clock = clock
        self.gesture_map = gesture_map if gesture_map is not None else GESTURE_MAP
        self._current = None
        self._count = 0
        self._last_fire = {}     # gesture -> 上次触发时间
        self._last_repeat = {}   # gesture -> 上次重复时间
        self._fired_for_current = False

    def reset(self):
        self._current = None
        self._count = 0
        self._fired_for_current = False

    def update(self, primary, secondary=None):
        """输入主手势与另一只手手势，返回本帧产生的动作列表（可能为空）。"""
        now = self.clock()
        actions = []
        if primary is None or primary == "unknown":
            self.reset()
            return actions

        if primary != self._current:
            self._current = primary
            self._count = 1
            self._fired_for_current = False
        else:
            self._count += 1

        if self._count < self.stable_frames:
            return actions

        info = self.gesture_map.get(primary)
        if info is None:
            return actions
        action, continuous, need_confirm = info

        if need_confirm and self.require_confirm:
            if secondary != CONFIRM_GESTURE:
                return actions  # 缺少确认手 => 拦截，防误触

        if continuous:
            last = self._last_repeat.get(primary, -1e9)
            if now - last >= self.repeat_interval:
                self._last_repeat[primary] = now
                self._last_fire[primary] = now
                actions.append(action)
        else:
            if self._fired_for_current:
                return actions
            last = self._last_fire.get(primary, -1e9)
            if now - last < self.cooldown:
                return actions
            self._last_fire[primary] = now
            self._fired_for_current = True
            actions.append(action)
        return actions
