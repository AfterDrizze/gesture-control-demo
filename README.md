# 手势控制无接触演示系统

Python 课程大作业 · 应用型选题。摄像头采集 → MediaPipe 关键点 → 几何手势识别 →
防误触决策 → 场景控制 → 网页风格界面。**本地程序，无需服务器、无需联网**。

展示重点：**防误触保护**（稳定帧 / 冷却 / 双手确认 / 无手静默）+ 真人实测调参。

---

## 一、环境安装（照抄即可，已按本仓库锁定版本）

需要 **Python 3.9 ~ 3.12**（暂不要用 3.13，MediaPipe 0.10.21 兼容性未验证）。

```bash
# 1) 建虚拟环境（强烈建议，避免污染全局）
python -m venv .venv

# 2) 激活
#   Windows PowerShell:  .venv\Scripts\Activate.ps1
#   Windows CMD:         .venv\Scripts\activate.bat
#   macOS / Linux:       source .venv/bin/activate

# 3) 装依赖（关键：mediapipe 锁 0.10.21）
python -m pip install --upgrade pip
pip install -r requirements.txt
```

`requirements.txt` 内容：

```
numpy
opencv-python
mediapipe==0.10.21
pillow
PySide6
```

> **最常见的坑**：`mediapipe` 被装成 1.x，会报 `no attribute 'solutions'`。
> 一旦遇到，`pip install --force-reinstall mediapipe==0.10.21` 即可。
>
> **Windows 摄像头黑屏**：代码已用 DirectShow (`cv2.CAP_DSHOW`) 打开，正常不会黑屏；
> 若仍失败，先跑下面的兜底视频方案。

验证环境装好了：

```bash
python -c "import cv2, mediapipe, numpy, PIL, PySide6; print('环境 OK')"
python -m unittest discover -s tests -v      # 应全部通过（24 项）
```

---

## 二、怎么跑

```bash
python main.py                    # 摄像头实时演示（演示翻页场景）
python main.py --scene media      # 直接进入媒体控制场景
python qt_app.py                  # Qt 交互版（网页播放器，展示用这个）
python qt_app.py --no-web         # 无浏览器环境：合成手型按钮演示控制链路
python make_demo_video.py         # 无摄像头时生成合成演示视频
```

键盘备用操作（摄像头故障时仍可演示）：`1/2` 切场景、`N/P` 翻页、`空格` 播放暂停、
`M` 静音、`+/-` 音量、`T` 计时、`Q` 退出。

播放器编码提示：内置演示视频是 VP9 webm。pip 版 QtWebEngine 不含 H.264 解码器，
自选视频请用 VP8/VP9 编码的 webm（程序会给出提示）。

---

## 三、四人分工（详见 OWNERS.md 与 docs/）

| 角色 | 负责人 | 独占文件 | 自测命令 |
|------|--------|----------|----------|
| 算法 | 组员一 | `gesture_core.py`、`controller.py`、`tests/` | `python selftest_algo.py` |
| 前端 | 组员二 | `webui/`、`player.html`、`webui_contract.js` | `python selftest_frontend.py` |
| 后端 | 组员三 | `scenes.py`、`ui.py`、`make_demo_video.py` | `python selftest_backend.py` |
| 集成 | 组长 | `main.py`、`qt_app.py`、本文档、`baseline/` | 逐类接入后端到端联调 |

**开工前必读**：`CONTRACT.md`（三张接口契约，已冻结）。`QT_GESTURE_MAP` 已定为展示版本，
`index_down` 已补入契约 A。

**三条硬规矩**：接口先行 / 文件隔离 / 自测再交。详见 `docs/` 里的分工指南。

---

## 四、各自独立自测（互不依赖，谁都能先跑）

三人各自跑自己的脚本，**不用等别人**：

```bash
python selftest_algo.py        # 合成手型识别 + 防误触四关卡（当前 18/18 通过）
python selftest_backend.py     # 采集 + 场景状态（接口桩未填时会提示，填完转绿）
python selftest_frontend.py    # 网页注入假数据（无 Qt 时用浏览器控制台）
```

全绿后再集成。算法脚本当前应直接全绿——它是基线，说明原型内核没问题。

---

## 五、基线截图

见 `baseline/README.md`。组长在项目启动当天各截一张 `main.py` 与 `qt_app.py` 的运行图，
存入 `baseline/`，用于区分"原型自带问题"和"后续改出来的问题"。

---

## 六、文档索引

- `CONTRACT.md` — 接口契约（冻结版，全组确认）
- `OWNERS.md` — 文件归属表
- `docs/` — 完整四人分工指南 + 原型技术说明
- `baseline/README.md` — 基线自查清单
