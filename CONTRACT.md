# 接口契约（冻结版）· 全组开工前确认

> 本文件由组长起草。**开工前三人逐条回复"确认"**，确认后谁都不许私自改。
> 确需改动：只能由组长提议 → 全组同步 → 组长统一改本文件并发布新版 → 各人再跟进。
> 四类只认这里的字符串表和函数签名，**不读别人的文件、不依赖别人的内部变量**。

---

## 前置决定（第 0 步 · 已于 2026-12-19 定稿）

1. **展示映射表：选定 `QT_GESTURE_MAP`（Qt 交互版）**。
   - 理由：倍速/计时/播放器控制更丰富，与网页界面配套。`GESTURE_MAP`（基础版）留作备份，不参与本次集成。
   - **翻页的特殊性（务必看清）**：Qt 版映射表里没有 `point_right/left`，翻页由 `qt_app.py`（第 461–466 行）用"张掌右挥 + 稳定 12 帧 + 2 秒冷却"单独判定为 `next_page`。这段逻辑在集成层，**由组长保留**——别以为翻页手势丢了。
2. **`index_down`（单食指向下）已补进契约 A**，原型 `classify_v2()` 会输出它，现纳入正式契约（本身不直接映射动作，用于方向拖动控制）。
3. **认领独占文件**：见 `README.md` 的归属表，一人一类，文件不重叠。

---

## 契约 A：手势名（识别 → 决策，算法内部）

识别函数只输出下表中的固定字符串之一，其余一律 `unknown`。

| 手势名 | 含义 | 手势名 | 含义 |
|--------|------|--------|------|
| `ok` | OK 手势 | `open_palm` | 张开手掌 |
| `fist` | 握拳 | `victory` | 剪刀手 |
| `thumb_up` | 拇指朝上 | `point_right` | 食指指向右 |
| `point_left` | 食指指向左 | `point_up` | 食指指向上 |
| `bend_index` | 张掌弯食指 | `bend_middle` | 张掌弯中指 |
| `bend_ring` | 张掌弯无名指 | `bend_pinky` | 张掌弯小指 |
| `index_up` | 单食指向上 | `index_down` | 单食指向下 |
| `middle_up` | 单中指向上 | `unknown` | 无手或无法识别 |

> 说明：`index_down` 已于 2026-12-19 补入本契约（原型 `classify_v2()` 会输出它），用于方向拖动控制，本身不直接映射动作名。

---

## 契约 B：动作名（决策 → 后端/前端）

决策函数只输出下表中的固定字符串之一（可为空列表表示本帧无动作）。

| 动作名 | 含义 | 动作名 | 含义 |
|--------|------|--------|------|
| `next_page` | 下一页 | `prev_page` | 上一页 |
| `play_pause` | 播放/暂停切换 | `open_local_video` | 打开本地视频 |
| `volume_up` | 音量增大 | `volume_down` | 音量减小 |
| `mute` | 静音切换 | `timer_toggle` | 计时开始/停止 |
| `rate_100` | 恢复 1.0 倍速 | `rate_050` | 0.5 倍速 |
| `rate_075` | 0.75 倍速 | `rate_125` | 1.25 倍速 |
| `rate_150` | 1.5 倍速 | — | — |

**本组选定展示版本：`QT_GESTURE_MAP`（Qt 交互版，已于 2026-12-19 定稿）**

---

## 契约 C：四类之间的函数签名

### Python 侧

| 函数 | 提供者 | 输入 | 输出 |
|------|--------|------|------|
| `read_landmarks()` | 后端 | 无 | 21 个归一化关键点 `[(x,y), ...]`；无手返回 `None` |
| `classify(lm)` / `classify_v2(lm)` | 算法 | 21 点关键点 | 契约 A 的手势名字符串 |
| `GestureDecisionEngine.update(primary, secondary)` | 算法 | 主手势名、副（确认）手势名 | 契约 B 的动作名**列表**（可为空） |
| `apply_action(action)` | 后端 | 契约 B 的一个动作名 | 更新后的场景状态 dict |

> **重要**：`read_landmarks()` 和 `apply_action(action)` 在原型里**原本不存在**——采集内联在 `main.py` 主循环、场景用的是 `scene.handle()`。这两个是本轮要**新建**的统一入口，签名见 `interfaces.py` 的接口桩。算法两个函数原型已有（`gesture_core.py` / `controller.py`），算法组负责调参与补测，不必重写。

### 网页侧（`window.gestureUI`，由前端在 `webui/` 里实现）

| 方法 | 输入 | 作用 |
|------|------|------|
| `setState(state)` | `{page, scene, playing, muted, volume, rate, timerRunning, timerSec}` | 更新被控场景显示 |
| `setHud(hud)` | `{primary, secondary, action, protect, fps}` | 更新顶部状态栏 |
| `togglePlay()` / `seek(delta)` / `setVolume(value)` / `setRate(value)` / `loadVideo(url)` | 见签名 | 播放器控制 |

> 前端**不**提供 Python 侧的 `render()`。数据注入由组长在集成层用 `page().runJavaScript(...)` 调用上面的 JS 方法完成，这条线归组长。样例桩见 `webui_contract.js`。

---

## 归属边界（易踩坑，写死）

- `qt_app.py`：**整体归组长**。界面代码都进了 `webui/`，这里只剩集成逻辑。
- 左侧摄像头骨架绘制：保持 Qt 原样，前端不碰。
- 右侧被控场景 + 顶部状态栏：改成网页，由前端做。
- 算法层、后端层：**照旧**，网页化不影响它们。

---

## 契约确认签字

- [ ] 组员一（算法）：已确认契约 A / B / C 的 Python 部分
- [ ] 组员二（前端）：已确认 `window.gestureUI` 全部方法
- [ ] 组员三（后端）：已确认 `read_landmarks()` / `apply_action()`
- [x] 组长：展示版本已选定并填入契约 B（`QT_GESTURE_MAP`），`index_down` 已补入契约 A（2026-12-19）
