# -*- coding: utf-8 -*-
"""开发期校验：Windows 是否能正确解析 res/app.ico，以及 exe / 安装包内嵌图标是否为新图标。"""
import ctypes
from ctypes import c_void_p, c_int, c_long, c_ulong, c_ushort, byref, windll
import os
import sys

from PIL import Image

user32 = windll.user32
gdi32 = windll.gdi32
shell32 = windll.shell32

LR_LOADFROMFILE = 0x0010
IMAGE_ICON = 1


class ICONINFO(ctypes.Structure):
    _fields_ = [("fIcon", c_int), ("xHotspot", c_long), ("yHotspot", c_long),
                ("hbmMask", c_void_p), ("hbmColor", c_void_p)]


class BITMAP(ctypes.Structure):
    _fields_ = [("bmType", c_long), ("bmWidth", c_long), ("bmHeight", c_long),
                ("bmWidthBytes", c_long), ("bmPlanes", c_ushort), ("bmBitsPixel", c_ushort),
                ("bmBits", c_void_p)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", c_ulong), ("biWidth", c_long), ("biHeight", c_long),
                ("biPlanes", c_ushort), ("biBitCount", c_ushort), ("biCompression", c_ulong),
                ("biSizeImage", c_ulong), ("biXPelsPerMeter", c_long),
                ("biYPelsPerMeter", c_long), ("biClrUsed", c_ulong), ("biClrImportant", c_ulong)]


def hicon_to_image(hicon):
    info = ICONINFO()
    if not user32.GetIconInfo(hicon, byref(info)):
        raise OSError("GetIconInfo failed")
    bm = BITMAP()
    gdi32.GetObjectW(c_void_p(info.hbmColor), ctypes.sizeof(BITMAP), byref(bm))
    w, h = bm.bmWidth, bm.bmHeight
    bi = BITMAPINFOHEADER()
    bi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bi.biWidth, bi.biHeight = w, -h
    bi.biPlanes, bi.biBitCount, bi.biCompression = 1, 32, 0
    buf = ctypes.create_string_buffer(w * h * 4)
    hdc = gdi32.CreateCompatibleDC(0)
    hb = c_void_p(info.hbmColor)
    gdi32.SelectObject(hdc, hb)
    gdi32.GetDIBits(hdc, hb, 0, h, buf, byref(bi), 0)
    gdi32.DeleteDC(hdc)
    gdi32.DeleteObject(c_void_p(info.hbmMask))
    gdi32.DeleteObject(c_void_p(info.hbmColor))
    im = Image.frombuffer("RGBA", (w, h), buf.raw, "raw", "BGRA", 0, 1).copy()
    return im


def load_ico(path, size):
    h = user32.LoadImageW(None, path, IMAGE_ICON, size, size, LR_LOADFROMFILE)
    if not h:
        raise OSError("LoadImage failed: %d" % ctypes.get_last_error())
    im = hicon_to_image(h)
    user32.DestroyIcon(h)
    return im


def load_exe_icon(path, index=0):
    large = c_void_p()
    small = c_void_p()
    n = shell32.ExtractIconExW(path, index, byref(large), byref(small), 1)
    if n <= 0 or not large.value:
        raise OSError("ExtractIconEx failed")
    im = hicon_to_image(large.value)
    user32.DestroyIcon(large.value)
    if small.value:
        user32.DestroyIcon(small.value)
    return im


def main():
    out = os.path.dirname(os.path.abspath(__file__))
    ico = os.path.join(out, "app.ico")
    for s in (16, 24, 32, 48, 64, 128, 256):
        im = load_ico(ico, s)
        print("ico", s, "->", im.size)
        im.save(os.path.join(out, "_chk_ico_%d.png" % s))
    dist = os.path.join(os.path.dirname(out), "dist")
    for name in ("LoopCut.exe", "LoopCut_Setup_v1.3.1.exe"):
        p = os.path.join(dist, name)
        im = load_exe_icon(p)
        print(name, "->", im.size)
        im.save(os.path.join(out, "_chk_%s.png" % name.replace(".exe", "")))


if __name__ == "__main__":
    main()
