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
