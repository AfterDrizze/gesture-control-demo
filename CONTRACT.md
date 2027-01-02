# 接口契约（冻结版）· 全组开工前确认

> 本文件由组长起草。**开工前三人逐条回复"确认"**，确认后谁都不许私自改。
> 确需改动：只能由组长提议 → 全组同步 → 组长统一改本文件并发布新版 → 各人再跟进。
> 四类只认这里的字符串表和函数签名，**不读别人的文件、不依赖别人的内部变量**。

---

## 前置决定（第 0 步 · 已于 2026-12-19 定稿）

1. **展示映射表：选定 `QT_GESTURE_MAP`（Qt 交互版）**。
   - 理由：倍速/计时/播放器控制更丰富，与网页界面配套。`GESTURE_MAP`（基础版）留作备份，不参与本次集成。
   - **翻页的特殊性（务必看清）**：Qt 版映射表里没有 `point_right/left`，翻页由 `qt_app.py`（`tick()` 内「张掌向右挥」段）用"张掌右挥 + 稳定 12 帧 + 2 秒冷却"单独判定为 `next_page`。这段逻辑在集成层，**由组长保留**——别以为翻页手势丢了。
2. **`index_down`（单食指向下）已补进契约 A**，原型 `classify_v2()` 会输出它，现纳入正式契约（本身不直接映射动作，用于方向拖动控制）。
3. **认领独占文件**：见 `README.md` 的归属表，一人一类，文件不重叠。
4. **集成现状（2027-01-02 更新）**：PR #1（后端）、PR #2（前端）已合并至 `main`；界面入口确定为 `webui/index.html`。本次仅在下方增补「契约 D」，契约 A / B / C 的字符串表与函数签名**冻结不变**。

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

> **说明**：`read_landmarks()` 和 `apply_action(action)` 在原型里原本不存在（采集内联在 `main.py` 主循环、场景用的是 `scene.handle()`），已由组员三按 `interfaces.py` 的签名在 `scenes.py` 中实现并随 PR #1 合入 `main`。算法两个函数原型已有（`gesture_core.py` / `controller.py`），算法组负责调参与补测，不必重写。

### 网页侧（`window.gestureUI`，由前端在 `webui/` 里实现）

| 方法 | 输入 | 作用 |
|------|------|------|
| `setState(state)` | `{page, scene, playing, muted, volume, rate, timerRunning, timerSec}` | 更新被控场景显示 |
| `setHud(hud)` | `{primary, secondary, action, protect, fps}` | 更新顶部状态栏 |
| `togglePlay()` / `seek(delta)` / `setVolume(value)` / `setRate(value)` / `loadVideo(url)` | 见签名 | 播放器控制 |

> 前端**不**提供 Python 侧的 `render()`。数据注入由组长在集成层用 `page().runJavaScript(...)` 调用上面的 JS 方法完成，这条线归组长。样例桩见 `webui_contract.js`。

---

## 契约 D：集成层补充（组长维护 · 2027-01-02 增补）

> 本段只约定 `qt_app.py` 与网页之间的接线方式，**不修改契约 A / B / C 的字符串表与函数签名**，各组员代码无需改动。

1. **呈现入口**：`qt_app.py` 通过 `app://local/index.html` 加载 `webui/index.html`；`app://` 资源由 `QWebEngineUrlSchemeHandler` 提供（`index.html` 与 `video.mp4` / `video.webm`）。`player.html` 保留作兼容备份，不作为主界面。
2. **Python → 网页**：`qt_app.py` 按契约 C 注入 8 字段 `setState(state)` 与 5 字段 `setHud(hud)`；收到网页 `gestureUIReady` 事件时注入首帧状态。播放器控制统一走 `togglePlay` / `seek` / `setVolume` / `setRate` / `loadVideo`。
3. **网页 → Python**：网页合成手型按钮点击时派发 `gestureSynth` 事件（`detail.shape` 为契约 A 的手势名）。`qt_app.py` 通过 `QWebChannel` 暴露 `pyBridge.onSynth(shape)` 监听，并调用 `inject_synth(shape, from_web=True)`：该按钮动作已由前端完成，Python 只绘制左侧摄像头合成骨架并同步状态镜像，**不重复执行同一动作**，避免双击式误触发。
4. **连续方向控制（集成层扩展，契约 B 不变）**：食指上下 = 亮度、拇指左右 = 快进/快退、中指上下 = 音量、张掌右挥 = 下一页（稳定 12 帧 + 右移阈值 + 2 秒冷却）。由 `qt_app.py` 的 `tick()` 直接调用 `window.gestureUI` 与 Qt 控件实现，**不新增动作名**。
5. **窗口自适应**：`showMaximized()` + `setMinimumSize(920, 600)`，摄像头区最小 `360×270`，不再写死 `1360×800`。

---

## 归属边界（易踩坑，写死）

- `qt_app.py`：**整体归组长**。界面代码都进了 `webui/`，这里只剩集成逻辑。
- 左侧摄像头骨架绘制：保持 Qt 原样，前端不碰。
- 右侧被控场景 + 顶部状态栏 + 底部控制与合成手型按钮：由 `webui/index.html` 提供。
- Qt 侧只保留网页没有的「选择本地视频」按钮，其余重复按钮已撤。
- 算法层、后端层：**照旧**，网页化不影响它们。

---

## 契约确认签字

- [x] 组员一（算法）：已确认契约 A / B / C 的 Python 部分
- [x] 组员二（前端）：已确认 `window.gestureUI` 全部方法（PR #2 已合入 main）
- [x] 组员三（后端）：已确认 `read_landmarks()` / `apply_action()`（PR #1 已合入 main）
- [x] 组长：展示版本已选定并填入契约 B（`QT_GESTURE_MAP`），`index_down` 已补入契约 A（2026-12-19）；网页呈现与集成层补充契约 D 已完成（2027-01-02）
