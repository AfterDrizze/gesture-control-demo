# -*- coding: utf-8 -*-
"""界面文字渲染：优先用系统中文字体（PIL），无字体时退化为 ASCII。"""
import cv2
import numpy as np

_FONT_CACHE = {}
_FONT_PATHS = (
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/simhei.ttf",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "/System/Library/Fonts/PingFang.ttc",
)


def _font(size):
    if size not in _FONT_CACHE:
        f = None
        try:
            from PIL import ImageFont
            for p in _FONT_PATHS:
                try:
                    f = ImageFont.truetype(p, size)
                    break
                except OSError:
                    continue
        except ImportError:
            pass
        _FONT_CACHE[size] = f
    return _FONT_CACHE[size]


def draw_text(img, text, org, scale=0.8, color=(255, 255, 255), thickness=2):
    """在 BGR 图上绘制文字，org 为基线近似位置，支持中文与多行。"""
    size = max(12, int(scale * 26))
    font = _font(size)
    if font is None:
        y = org[1]
        for line in str(text).split("\n"):
            cv2.putText(img, line.encode("ascii", "replace").decode(),
                        (org[0], y), cv2.FONT_HERSHEY_SIMPLEX, scale, color, thickness)
            y += int(size * 1.4)
        return
    from PIL import Image, ImageDraw
    pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    d = ImageDraw.Draw(pil)
    y = org[1] - size
    for line in str(text).split("\n"):
        d.text((org[0], y), line, font=font, fill=(color[2], color[1], color[0]))
        y += int(size * 1.35)
    img[:] = cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)
