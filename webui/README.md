# webui/ —— 前端（组员二）独占目录

这里放"网页风格界面"的全部文件。组长已建好目录，你在这里新建：

```
webui/
├── index.html      # 主页面（必须，Qt 内嵌浏览器加载这个）
├── style.css       # 样式（可选，也可内联）
└── app.js          # 交互逻辑（可选）
```

## 你要做的

1. 把 `webui_contract.js` 里的 `window.gestureUI` 对象搬进页面脚本，
   保留全部方法名与参数签名，只改每个方法内部"怎么更新 DOM/播放器"。
2. 页面一屏布局：顶部状态栏（主手势 / 确认手 / 最近动作 / 防误触 / FPS）、
   右侧被控场景（幻灯片区 + 媒体播放器区）、底部按钮与"合成手型"演示按钮。
3. 本地加载、不依赖网络、中文显示正常。
4. 左侧摄像头骨架由 Qt 画，不归你；你只管右侧场景 + 顶栏。

## 自测

```bash
python selftest_frontend.py
```

脚本会打开 `webui/index.html` 并注入一组假 state/hud 数据。你只需看界面是否正确变化。
无 PySide6 时，它会提示用浏览器打开页面，在控制台执行那 4 行 JS。

## 接口结构（别改字段）

- `setState(state)`：`{page, scene, playing, muted, volume, rate, timerRunning, timerSec}`
- `setHud(hud)`：`{primary, secondary, action, protect, fps}`
- 播放器控制：`togglePlay()` / `seek(delta)` / `setVolume(value)` / `setRate(value)` / `loadVideo(url)`

完整契约见根目录 `CONTRACT.md`。

## 实现状态（组员二）

- `index.html`：白底简洁风格，自包含 HTML/CSS/JS，不请求网络或外部 css/js；已实现 `window.gestureUI` 全部 7 个方法，并在加载完成后派发 `gestureUIReady` 事件。
- `player.html`：与 `index.html` 保持同步，保留 `<video id="v">`，兼容 `qt_app.py` 的 `js_src/js_volume/js_rate/js_toggle_play/js_seek` 注入和 `web_local_check.py`。
- 接口约定：页面只负责显示与播放器 DOM 控制，不提供 Python 侧 `render()`；数据由组长在集成层通过 `page().runJavaScript(...)` 调用 `setState` / `setHud` 注入。
- 网页按钮点击时会派发 `gestureSynth` 自定义事件（`detail.shape` 为契约 A 手势名），供集成层按需监听；亮度上/下作用于左侧摄像头视图，网页只显示 HUD 提示。

## 自测结果

```bash
py -3.12 selftest_frontend.py     # 打开页面注入假 state/hud，人工核对布局与按钮
py -3.12 web_local_check.py       # 本地 VP9 webm 播放、暂停、倍速、音量链路
```

已验证（Python 3.12 / PySide6 6.12.1）：
- 假数据注入后 DOM 正确：`page=3`、`primary=OK (ok)`、`protect=就绪`、`fps=29.7`、`volume=80`、`rate=1.50x`、`timer=01:32 计时中`；
- `web_local_check.py` 通过：demo_video.webm 11.2s、`readyState=4`、1.5x 倍速推进正常、音量 0.8 生效、两次播放/暂停切换正常。

## 播放器启动异常与降级方案

- 异常：无显示/受限环境下 QtWebEngine 报 `Failed to create GLES3 context` / `ContextResult::kFatalFailure`，页面 `load-failed`；同时本机 pip 版 QtWebEngine `canPlayType('video/mp4; codecs="avc1.42E01E"')` 为空（不支持 H.264），VP8/VP9 为 `probably`。
- 复现条件与处理：无头/沙箱环境设置 `QTWEBENGINE_DISABLE_SANDBOX=1` 并附 `--no-sandbox --disable-gpu` 后恢复正常；桌面平台一般不需要。
- 降级方案：内置演示视频使用 VP9 `demo_video.webm`；视频资源与页面经 `app://` scheme 提供以绕开 `file://` 安全拦截；无浏览器环境可用 `python qt_app.py --no-web` 或合成手型按钮演示控制链路。
