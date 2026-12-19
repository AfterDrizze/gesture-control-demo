# -*- coding: utf-8 -*-
"""Qt 冒烟测试：离屏渲染启动主窗口，注入合成手型验证控制链路，截图退出。"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

import qt_app


def main():
    app = QApplication(sys.argv)
    win = qt_app.MainWindow(0, use_web=False)
    win.show()
    shots = []

    def step1():
        win.inject_synth("middle_up")

    def step2():
        win.inject_synth("index_up")

    def step3():
        win.inject_synth("thumb_up")

    def shot():
        os.makedirs("../_frames", exist_ok=True)
        win.grab().save("../_frames/qt_ui.png")
        shots.append("saved")
        print("brightness=", win.brightness, "volume=", win.volume)
        app.quit()

    QTimer.singleShot(500, step1)
    QTimer.singleShot(2200, step2)
    QTimer.singleShot(3900, step3)
    QTimer.singleShot(5600, shot)
    QTimer.singleShot(9000, app.quit)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
