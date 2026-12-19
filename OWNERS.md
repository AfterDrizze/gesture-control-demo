# 文件归属表（四人零重叠）

> 重要：Python 文件的 `import` 都是同级平铺的，**不要移动根目录的 .py 文件到子文件夹**，否则会全部报错。
> 分类靠这张表 + Git 目录的 CODEOWNERS，不靠物理挪动。每人只改自己名下的文件。

| 角色 | 负责人 | 独占文件（只能你改） |
|------|--------|---------------------|
| 算法 | 组员一 | `gesture_core.py`、`controller.py`、`tests/`、`selftest_algo.py` |
| 前端 | 组员二 | `webui/`（整个目录）、`player.html`、`webui_contract.js`、`selftest_frontend.py` |
| 后端 | 组员三 | `scenes.py`、`ui.py`、`make_demo_video.py`、`interfaces.py` 里的 `read_landmarks`/`apply_action`、`selftest_backend.py` |
| 集成 | 组长 | `main.py`、`qt_app.py`、`requirements.txt`、`README.md`、`CONTRACT.md`、`OWNERS.md`、`baseline/`、`docs/`、报告 |

## 共用/只读文件（谁都不许私自改）

- `CONTRACT.md`：契约冻结版，改接口只能由组长统一发布新版。
- `requirements.txt`：依赖锁定，要加依赖先跟组长说。
- `demo_video.mp4` / `demo_video.webm`：兜底演示素材，只读。

## 易踩坑边界（写死）

- `qt_app.py` **整体归组长**：界面代码进 `webui/`，这里只剩集成逻辑。前端不要碰。
- `interfaces.py` 里：算法组的实现是 `from gesture_core/controller import`（只读可用），后端只填 `read_landmarks` / `apply_action` 两个函数，各改各的段落。
- 翻页逻辑：Qt 版映射表里**没有** `point_right/left`，翻页在 `qt_app.py` 第 461–466 行由"张掌右挥"单独判定，归组长维护。
- 左侧摄像头骨架绘制保持 Qt 原样；右侧场景 + 顶栏改成网页（前端做）。
