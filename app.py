# -*- coding: utf-8 -*-
"""循环裁切器 LoopCut — 图形界面入口 v1.3.0

v1.1.0：批量处理整合进 ① 源文件区，单曲与批量共用同一界面、同一套参数。
v1.2.0：③ 操作区改为窗口底部固定条，主按钮明确命名为「开始处理」。
v1.2.1：左栏 / 队列 / 结果区三处滚动条改为按需显示，内容完整时自动隐藏。
v1.3.0：整体界面重做 —— 无边框窗口（自绘标题栏、拖动、八向缩放、最大化/最小化）
        ＋ 赛博音乐视觉（暗色底、霓虹描边、频谱动画、能量曲线霓虹化、HUD 指标条）。
        业务逻辑、参数含义、滚动条按需显示机制全部保持不变。
"""
from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, ttk

import engine
import batch

APP_NAME = "循环裁切器 LoopCut"
VERSION = engine.VERSION
AUTHOR = "JaziWu"

# ---------------------------------------------------------------- 赛博配色
BG = "#07080E"        # 窗口底
PANEL = "#0D1018"     # 卡片底
PANEL2 = "#131825"    # 输入控件底
LINE = "#1E2536"      # 常规分隔线
LINE2 = "#2C3650"     # 控件描边
BORDER = "#2A3350"    # 窗口外描边
CYAN = "#25E8FF"
CYAN_D = "#0E4C5A"
MAGENTA = "#FF2D95"
MAGENTA_D = "#4A1034"
VIOLET = "#8A5CFF"
LIME = "#3DF5A7"
AMBER = "#FFB224"
RED = "#FF4A5E"
TEXT = "#E9EEF8"
MUTED = "#808BA8"
DIM = "#4A5470"

DISPLAY = "Bahnschrift"
MONO = "Consolas"
CJK = "Microsoft YaHei UI"

# ---------------------------------------------------------------- 小工具
_FONT_CACHE = {}

HELP_TEXT = """使用步骤
1. 在 ① 源文件区添加音频：点「添加文件…」可多选，点「添加文件夹…」自动识别
   里面全部 mp3 / wav / flac / ogg / m4a；也可以把路径粘进输入框按回车。
2. 队列 1 首 = 单曲模式，多首 = 批量模式。两种模式共用 ② 里的同一套参数。
3. 点右侧顶部的 ③「分析预览」（手动点击，只分析、不写文件），结论会显示在
   ④ 指标概览、⑤ 能量曲线、⑥ 分析结果里。
4. 确认无误后进入最后一步 ⑦：点窗口底部醒目的「开始处理」（主按钮）即可导出。
   批量时逐首处理、可随时取消，结束生成《LoopCut_批量报告_时间.md》。
   ⑦ 操作条固定在窗口底部，是最后一步，不属于左侧内容流；左栏可上下滚动。窗口缩放、内容变多或屏幕较矮时，
   「开始处理」都不会被挤出屏幕。

窗口操作（无边框）
· 按住顶部标题栏任意位置拖动窗口（Logo、名称、频谱、空白处都可以；
  「使用说明 / 关于」和右上角三个按钮是按钮，不触发拖动）。
· 双击标题栏切换最大化 / 还原；最大化状态下拖动标题栏会自动还原并跟随鼠标。
· 鼠标移到窗口四条边或四个角即可拖拽缩放；右上角三个按钮为最小化 / 最大化 / 关闭。

① 输入队列
· 添加一律追加；用「移除选中」「清空」管理队列，勾选「包含子文件夹」控制扫描范围。
· 添加文件夹时若输出目录为空，会自动填为该文件夹下的 LoopCut输出。
· 批量结束后，点队列里任意一首，右侧 ⑥ 会切到该首的完整分析，⑤ 显示该首能量曲线，④ 刷新该首指标。
· 批量时若勾选了 mp3 试听版且数量较多，会先询问一次（每首调 ffmpeg 会明显变慢）。

参数说明
· 目标时长：默认 60 秒。60 秒 = BPM 拍 = BPM/4 小节，所以只有整数 BPM 才落在拍线上，
  4 的倍数（120 / 128 / 100 / 140 …）才能回到小节强拍。
· BPM 校正：默认开启。自动把非整数 BPM 用 OLA 变速不变调拉到最近的 4 的倍数，
  拉伸通常不到 2%；偏离超过 6% 时不做校正，避免音质损伤。目标 BPM 留空即自动。
· 循环方式：预卷式（推荐）把「开头之前的源曲片段」补到末尾，让循环点两侧本来就是
  相邻样本，波形最干净；普通 crossfade 是首尾互叠，兼容性更好但可能有轻微回声感。
· 预卷长度：默认 0.5 秒，可调 0.25—2.0 秒。
· 输出目录：单曲与批量共用。留空则每首输出到各自源文件所在目录。

适用性判定
✅ 可直接用 / ⚠️ 可用但需人工处理 N 项 / ❌ 不建议直接用。
判定为 ❌ 时文件仍会导出，但不要直接交付 —— 建议在生成端把 BPM 锁成 4 的倍数并写
steady tempo, consistent energy throughout, no long breakdown, no fade-out 后重新生成。
汇总报告末尾专列「需人工处理的项」，按那份清单过一遍即可。

注意
· 工具只做后期处理，音轨权属由生成端决定；请保留提示词、seed、订阅凭证与平台条款截图。
· 本程序完全离线运行，不上传任何文件。
"""

ABOUT_TEXT = """循环裁切器 LoopCut — 图形界面入口 v1.3.7

v1.1.0：批量处理整合进 ① 源文件区，单曲与批量共用同一界面、同一套参数。
v1.2.0：③ 操作区改为窗口底部固定条，主按钮明确命名为「开始处理」。
v1.2.1：左栏 / 队列 / 结果区三处滚动条改为按需显示，内容完整时自动隐藏。
v1.3.0：整体界面重做 —— 无边框窗口（自绘标题栏、拖动、八向缩放、最大化/最小化）
        ＋ 赛博音乐视觉（暗色底、霓虹描边、频谱动画、能量曲线霓虹化、HUD 指标条）。
        业务逻辑、参数含义、滚动条按需显示机制全部保持不变。
v1.3.1：应用图标重做 —— 暗色赛博霓虹（青色循环环 + 洋红/紫频谱条），
        16/24/32/48/64/128/256 全尺寸独立绘制，安装包、桌面快捷方式、
        任务栏与窗口图标统一。
v1.3.2：修复无边框窗口标题栏无法拖拽；最大化状态下拖动标题栏自动还原并跟随鼠标。
v1.3.3：修复「添加文件夹…」按钮被挤窄、进度条右侧与下侧描边被裁切。
v1.3.4：步骤编号重排 —— 指标概览编为 ③，「操作 / 开始处理」改为最后一步 ⑥。
v1.3.5：按实际操作顺序重排为 7 步 —— ①源文件 ②参数 ③分析预览（手动点击）
        ④指标概览 ⑤能量曲线 ⑥分析结果 ⑦开始处理（手动点击）。
        「分析预览」从底部操作条移到右栏顶部独立条，底部条只留最后一步。
v1.3.6：④ 指标概览标题行补齐 14px 左内边距，序号徽章与 ③⑤⑥⑦ 对齐。
v1.3.7：④ 指标概览补上与其他步骤一致的面板外框（描边 + 霓虹角标 + 分隔线）。
"""


def _icon_path():
    """定位 res/app.ico：源码运行用项目目录，打包后用 PyInstaller 解包目录。"""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    for cand in (os.path.join(base, "res", "app.ico"),
                 os.path.join(os.path.dirname(sys.executable), "app.ico")):
        if os.path.isfile(cand):
            return cand
    return ""


def _set_icon(win):
    """给窗口设置任务栏 / 标题栏图标（Windows Tk 需用 .ico 文件，iconphoto 无效）。"""
    path = _icon_path()
    if not path:
        return
    try:
        win.iconbitmap(path)
    except Exception:
        pass


def _measure(font, text):
    f = _FONT_CACHE.get(font)
    if f is None:
        f = _FONT_CACHE[font] = tkfont.Font(font=font)
    return f.measure(text)


def _has_cjk(text):
    return any("\u2e80" <= ch <= "\u9fff" or "\uff00" <= ch <= "\uffef" for ch in text)


def _chamfer(x, y, w, h, c):
    """切角矩形（赛博风按钮/卡片轮廓）。"""
    return [(x + c, y), (x + w - c, y), (x + w, y + c), (x + w, y + h - c),
            (x + w - c, y + h), (x + c, y + h), (x, y + h - c), (x, y + c)]


class NeonButton(tk.Canvas):
    """自绘切角霓虹按钮，兼容 ttk.Button 的 configure(text=/state=/command=)。"""

    def __init__(self, master, text="", command=None, kind="ghost",
                 width=120, height=34, bg=PANEL, font=None, state="normal"):
        super().__init__(master, width=width, height=height, bg=bg,
                         highlightthickness=0, bd=0, cursor="hand2")
        self._text = text
        self._command = command
        self._kind = kind
        self._state = state
        self._hover = False
        self._down = False
        self._font = font or ((CJK, 10, "bold") if _has_cjk(text) else (DISPLAY, 10, "bold"))
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False, True))
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<ButtonRelease-1>", self._release)
        self._draw()

    # -- 兼容 ttk 接口
    def configure(self, cnf=None, **kw):
        if isinstance(cnf, dict):
            kw.update(cnf)
            cnf = None
        redraw = False
        for k in ("text", "state", "command"):
            if k in kw:
                setattr(self, "_" + k, kw.pop(k))
                redraw = True
        if kw or isinstance(cnf, str):
            super().configure(cnf, **kw) if isinstance(cnf, str) else super().configure(**kw)
        if redraw:
            self._draw()
        return None

    config = configure

    def cget(self, key):
        if key in ("text", "state", "command"):
            return getattr(self, "_" + key)
        return super().cget(key)

    # -- 交互
    def _set_hover(self, v, leave=False):
        self._hover = v
        if leave:
            self._down = False
        self._draw()

    def _press(self, _e):
        if self._state != "disabled":
            self._down = True
            self._draw()

    def _release(self, _e):
        was = self._down
        self._down = False
        self._draw()
        if was and self._state != "disabled" and self._command:
            self._command()

    def _draw(self):
        self.delete("all")
        w = int(self["width"])
        h = int(self["height"])
        kind = self._kind
        dis = self._state == "disabled"
        if dis:
            fill, outline, fg, glow = PANEL, LINE, DIM, None
        elif kind == "primary":
            fill = "#7DF4FF" if self._hover else CYAN
            outline, fg = "#D8FCFF" if self._hover else CYAN, "#04141A"
            glow = CYAN_D if not self._hover else "#125E6E"
        elif kind == "danger":
            fill = "#3A1018" if self._hover else PANEL2
            outline, fg = RED, (RED if self._hover else "#C7485A")
            glow = "#2A0C14"
        else:  # ghost
            fill = "#162033" if self._hover else PANEL2
            outline = CYAN if self._hover else LINE2
            fg = CYAN if self._hover else TEXT
            glow = "#0C2A33" if self._hover else None
        pts = _chamfer(1, 1, w - 2, h - 2, 8)
        if glow and not dis:
            self.create_polygon(pts, fill=glow, outline=glow, width=3)
        self.create_polygon(pts, fill=fill, outline=outline, width=1)
        if kind == "primary" and not dis:
            # 斜向高光条
            self.create_line(10, h - 6, w - 12, h - 6, fill="#B6FAFF", width=1)
        self.create_text(w / 2, h / 2, text=self._text, fill=fg, font=self._font)


class WinButton(tk.Canvas):
    """标题栏窗口按钮：最小化 / 最大化 / 关闭。"""

    def __init__(self, master, kind, command, bg=PANEL, size=40):
        super().__init__(master, width=size, height=34, bg=bg,
                         highlightthickness=0, bd=0, cursor="hand2")
        self._kind = kind
        self._command = command
        self._hover = False
        self._size = size
        self.bind("<Enter>", lambda e: self._hov(True))
        self.bind("<Leave>", lambda e: self._hov(False))
        self.bind("<ButtonRelease-1>", lambda e: self._command())
        self._draw()

    def _hov(self, v):
        self._hover = v
        self._draw()

    def _draw(self):
        self.delete("all")
        w = self._size
        cx, cy = w / 2, 17
        if self._hover:
            fill = "#C2243C" if self._kind == "close" else "#1B2334"
            self.create_rectangle(0, 0, w, 34, fill=fill, outline="")
        col = "#FFFFFF" if self._hover else MUTED
        if self._kind == "min":
            self.create_line(cx - 6, cy + 5, cx + 6, cy + 5, fill=col, width=2)
        elif self._kind == "max":
            self.create_rectangle(cx - 6, cy - 6, cx + 6, cy + 6, outline=col, width=2)
        else:
            self.create_line(cx - 6, cy - 6, cx + 6, cy + 6, fill=col, width=2)
            self.create_line(cx - 6, cy + 6, cx + 6, cy - 6, fill=col, width=2)


class NeonProgress(tk.Canvas):
    """霓虹进度条，兼容 ttk.Progressbar 的 pbar["value"] = x 写法。"""

    def __init__(self, master, width=280, height=10, bg=PANEL):
        super().__init__(master, width=width, height=height, bg=bg,
                         highlightthickness=0, bd=0)
        self._value = 0.0
        self._phase = 0
        self._draw()

    def __setitem__(self, key, val):
        if key == "value":
            self._value = max(0.0, min(100.0, float(val)))
            self._draw()

    def __getitem__(self, key):
        if key == "value":
            return self._value
        raise KeyError(key)

    def tick(self):
        self._phase = (self._phase + 1) % 24
        self._draw()

    def _draw(self):
        self.delete("all")
        # 描边必须画在 Canvas 像素范围内：用 w-1 / h-1，否则右、下两条边会被裁掉
        w = int(self.cget("width")) - 1
        h = int(self.cget("height")) - 1
        self.create_polygon(_chamfer(0, 0, w, h, 3), fill="#0A0D15", outline=LINE2, width=1)
        fw = int((w - 2) * self._value / 100.0)
        if fw > 4:
            self.create_polygon(_chamfer(1, 1, fw, h - 2, 2), fill=CYAN, outline="")
            # 流动高光
            x = 1 + (self._phase / 24.0) * max(1, fw - 26)
            self.create_rectangle(x, 2, min(x + 26, fw), h - 2, fill="#B8FBFF", outline="")
            self.create_line(1, h - 1, fw, h - 1, fill=MAGENTA, width=1)


class NeonScrollbar(tk.Canvas):
    """自绘细滚动条：只在需要时由外部 pack/place 出来。"""

    def __init__(self, master, command=None, width=10, bg=PANEL):
        super().__init__(master, width=width, bg=bg, highlightthickness=0, bd=0)
        self._cmd = command
        self._first = 0.0
        self._last = 1.0
        self._drag = None
        self._hover = False
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._motion)
        self.bind("<ButtonRelease-1>", lambda e: setattr(self, "_drag", None))
        self._draw()

    def _set_hover(self, v):
        self._hover = v
        self._draw()

    def set(self, first, last):
        self._first, self._last = float(first), float(last)
        self._draw()

    def get(self):
        return self._first, self._last

    def yview(self, *args):
        if self._cmd:
            return self._cmd(*args)

    def _thumb(self):
        h = max(int(self["height"]), 1)
        a, b = self._first, self._last
        span = max(0.08, b - a)
        top = a * h
        size = span * h
        if top + size > h:
            top = h - size
        return top, top + size

    def _press(self, e):
        top, bot = self._thumb()
        if top <= e.y <= bot:
            self._drag = (e.y - top, bot - top)
        else:
            self._drag = (e.y, bot - top)
            self._move(e.y)

    def _motion(self, e):
        if self._drag:
            self._move(e.y)

    def _move(self, y):
        h = max(int(self["height"]), 1)
        top = max(0.0, min(h - self._drag[1], y - self._drag[0]))
        self.yview_moveto(top / h)

    def yview_moveto(self, frac):
        self.yview("moveto", max(0.0, min(1.0, frac)))

    def _draw(self):
        self.delete("all")
        w = int(self["width"])
        h = int(self["height"])
        if h < 4:
            return
        self.create_rectangle(w // 2 - 1, 0, w // 2 + 1, h, fill="#151A27", outline="")
        top, bot = self._thumb()
        if bot - top < 8:
            bot = top + 8
        col = CYAN if self._hover else "#3A4666"
        self.create_polygon(_chamfer(w // 2 - 3, top + 1, 6, max(6, bot - top - 2), 2),
                            fill=col, outline="")


class NeonCheck(tk.Canvas):
    """自绘勾选框。"""

    def __init__(self, master, text, variable, command=None, bg=PANEL, font=None):
        self._font = font or (CJK, 10)
        self._text = text
        self._var = variable
        self._command = command
        w = 26 + _measure(self._font, text) + 4
        super().__init__(master, width=w, height=24, bg=bg,
                         highlightthickness=0, bd=0, cursor="hand2")
        self.bind("<ButtonRelease-1>", self._toggle)
        self._draw()

    def _toggle(self, _e):
        self._var.set(not bool(self._var.get()))
        self._draw()
        if self._command:
            self._command()

    def _draw(self):
        self.delete("all")
        on = bool(self._var.get())
        x, y, s = 3, 5, 14
        self.create_polygon(_chamfer(x, y, s, s, 3),
                            fill=CYAN if on else PANEL2,
                            outline=CYAN if on else LINE2, width=1)
        if on:
            self.create_line(x + 3, y + 7, x + 6, y + 10, fill="#04141A", width=2)
            self.create_line(x + 6, y + 10, x + 11, y + 4, fill="#04141A", width=2)
        self.create_text(x + s + 9, 12, text=self._text, anchor="w",
                         fill=TEXT if on else MUTED, font=self._font)


class NeonRadio(tk.Canvas):
    """自绘单选（菱形指示器）。"""

    def __init__(self, master, text, variable, value, command=None, bg=PANEL, font=None):
        self._font = font or (CJK, 10)
        self._text = text
        self._var = variable
        self._value = value
        self._command = command
        w = 26 + _measure(self._font, text) + 4
        super().__init__(master, width=w, height=24, bg=bg,
                         highlightthickness=0, bd=0, cursor="hand2")
        self.bind("<ButtonRelease-1>", self._pick)
        self._draw()

    def _pick(self, _e):
        self._var.set(self._value)
        for w in self.master.winfo_children():
            if isinstance(w, NeonRadio):
                w._draw()
        if self._command:
            self._command()

    def _draw(self):
        self.delete("all")
        on = self._var.get() == self._value
        cx, cy, r = 10, 12, 7
        self.create_polygon([(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)],
                            fill=PANEL2, outline=CYAN if on else LINE2, width=1)
        if on:
            self.create_polygon([(cx, cy - 3), (cx + 3, cy), (cx, cy + 3), (cx - 3, cy)],
                                fill=CYAN, outline="")
        self.create_text(cx + r + 8, 12, text=self._text, anchor="w",
                         fill=TEXT if on else MUTED, font=self._font)


def make_card(parent, index, title, hint=""):
    """赛博卡片：切角描边 + 霓虹角标 + 序号徽章。"""
    outer = tk.Frame(parent, bg=PANEL, highlightbackground=LINE, highlightthickness=1)
    head = tk.Frame(outer, bg=PANEL)
    head.pack(fill="x", padx=14, pady=(11, 0))
    chip = tk.Canvas(head, width=26, height=20, bg=PANEL, highlightthickness=0, bd=0)
    chip.pack(side="left", padx=(0, 8))
    chip.create_polygon(_chamfer(1, 1, 24, 18, 4), fill=PANEL2, outline=CYAN, width=1)
    chip.create_text(13, 10, text=str(index), fill=CYAN, font=(DISPLAY, 10, "bold"))
    tk.Label(head, text=title, bg=PANEL, fg=TEXT,
             font=(CJK, 11, "bold"), anchor="w").pack(side="left")
    if hint:
        tk.Label(head, text=hint, bg=PANEL, fg=DIM,
                 font=(CJK, 9), anchor="w").pack(side="left", padx=(10, 0))
    tk.Frame(outer, bg=LINE, height=1).pack(fill="x", padx=14, pady=(9, 0))
    # 左上霓虹短横 + 右上切角标记
    tk.Frame(outer, bg=CYAN, height=2, width=46).place(x=0, y=0)
    tk.Frame(outer, bg=MAGENTA, height=2, width=18).place(relx=1.0, x=-18, y=0)
    inner = tk.Frame(outer, bg=PANEL)
    inner.pack(fill="both", expand=True, padx=14, pady=(9, 10))
    return outer, inner


def make_entry(master, var, width=None, mono=False, show=None):
    kw = {}
    if width:
        kw["width"] = width
    e = tk.Entry(master, textvariable=var, font=(MONO, 10) if mono else (CJK, 10),
                 bg=PANEL2, fg=TEXT, insertbackground=CYAN, relief="flat",
                 highlightthickness=1, highlightbackground=LINE2, highlightcolor=CYAN,
                 disabledbackground=PANEL2, disabledforeground=DIM, **kw)
    if show:
        e.configure(show=show)
    return e


def make_spin(master, var, lo, hi, inc=1, width=7):
    return tk.Spinbox(master, from_=lo, to=hi, increment=inc, textvariable=var, width=width,
                      font=(MONO, 10), bg=PANEL2, fg=TEXT, insertbackground=CYAN,
                      buttonbackground="#1A2133", buttonuprelief="flat", buttondownrelief="flat",
                      relief="flat", highlightthickness=1, highlightbackground=LINE2,
                      highlightcolor=CYAN, disabledbackground=PANEL2, wrap=False)


def _work_area():
    """主屏工作区（去掉任务栏）。"""
    try:
        import ctypes
        from ctypes import byref, c_long, windll

        class R(ctypes.Structure):
            _fields_ = [("l", c_long), ("t", c_long), ("r", c_long), ("b", c_long)]

        rc = R()
        windll.user32.SystemParametersInfoW(0x0030, 0, byref(rc), 0)
        return rc.l, rc.t, rc.r - rc.l, rc.b - rc.t
    except Exception:
        return 0, 0, 1920, 1040


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("%s  v%s" % (APP_NAME, VERSION))
        self.overrideredirect(True)          # 无边框
        _set_icon(self)
        self.geometry("1080x880")
        self.minsize(940, 640)
        self.configure(bg=BORDER)
        self.q = queue.Queue()
        self.busy = False
        self.cancel_evt = threading.Event()
        self.last_result = None
        self.items = []            # [(iid, abspath)]，队列顺序
        self.iid_path = {}         # iid -> abspath
        self.path_iid = {}         # abspath -> iid
        self.results = {}          # abspath -> (Result|None, error|None)
        self.results_list = []     # 本次批量按序结果
        self.batch_summary = ""
        self.source_folder = ""
        self.curve_hint = "添加音频并分析后，这里显示能量曲线"
        self._sync_pending = False
        self._sb_shown = {"left": False, "tree": False, "text": False}
        self._max = False
        self._restore = None
        self._drag = None
        self._drag_origin = None
        self._drag_from_max = False
        self._resize = None
        self._anim_phase = 0
        self._anim_on = True
        self._style()
        self._ui()
        self._after_map()
        self._center()
        self.bind("<Configure>", lambda e: self._schedule_sync())
        self.after(80, self._poll)
        self.after(60, self._animate)
        self.after_idle(self._sync_scrollbars)

    # ------------------------------------------------------------ 无边框窗口
    def _hwnd(self):
        try:
            return int(self.wm_frame(), 16)
        except Exception:
            return self.winfo_id()

    def _after_map(self):
        """让无边框窗口保留任务栏按钮、Win11 圆角与深色描边。"""
        try:
            from ctypes import byref, c_int, windll
            h = self._hwnd()
            GWL_EXSTYLE = -20
            WS_EX_APPWINDOW = 0x00040000
            WS_EX_TOOLWINDOW = 0x00000080
            ex = windll.user32.GetWindowLongW(h, GWL_EXSTYLE)
            ex = (ex | WS_EX_APPWINDOW) & ~WS_EX_TOOLWINDOW
            windll.user32.SetWindowLongW(h, GWL_EXSTYLE, ex)
            try:
                windll.dwmapi.DwmSetWindowAttribute(h, 33, byref(c_int(2)), 4)   # 圆角
            except Exception:
                pass
            try:
                windll.dwmapi.DwmSetWindowAttribute(h, 34, byref(c_int(0x0050332A)), 4)  # 描边色
            except Exception:
                pass
        except Exception:
            pass

    def _center(self):
        try:
            _x, _y, sw, sh = _work_area()
            w, h = 1080, min(880, sh - 40)
            self.geometry("%dx%d+%d+%d" % (w, h, _x + (sw - w) // 2, _y + max(0, (sh - h) // 2)))
        except Exception:
            pass

    def _tb_press(self, e):
        self._drag_origin = (e.x_root, e.y_root)
        self._drag_from_max = self._max
        if self._max:
            # 最大化时先不还原，等真正拖动超过阈值再还原，避免误触
            self._drag = None
            return
        self._drag = (e.x_root - self.winfo_rootx(), e.y_root - self.winfo_rooty())

    def _tb_move(self, e):
        if self._max:
            if not self._drag_from_max or not self._drag_origin:
                return
            ox, oy = self._drag_origin
            if abs(e.x_root - ox) + abs(e.y_root - oy) < 8:
                return
            # 原生行为：最大化状态下拖动标题栏 -> 还原并让窗口跟随鼠标
            self._drag_from_max = False
            self._toggle_max()
            self.update_idletasks()
            w = self.winfo_width()
            self.geometry("+%d+%d" % (e.x_root - w // 2, max(0, e.y_root - 24)))
            self.update_idletasks()
            self._drag = (e.x_root - self.winfo_rootx(), e.y_root - self.winfo_rooty())
            return
        if not self._drag:
            return
        self.geometry("+%d+%d" % (e.x_root - self._drag[0], e.y_root - self._drag[1]))

    def _tb_release(self, _e):
        self._drag = None
        self._drag_from_max = False
        self._drag_origin = None

    def _bind_drag(self, w, skip=()):
        """给标题栏控件（含子控件）绑定拖拽 / 双击最大化。

        skip 里的子树不绑：窗口按钮和「使用说明 / 关于」必须保留自己的点击事件。
        """
        if w in skip:
            return
        w.bind("<ButtonPress-1>", self._tb_press)
        w.bind("<B1-Motion>", self._tb_move)
        w.bind("<ButtonRelease-1>", self._tb_release)
        w.bind("<Double-Button-1>", lambda e: self._toggle_max())
        for c in w.winfo_children():
            self._bind_drag(c, skip)

    def _toggle_max(self):
        if not self._max:
            self._restore = self.geometry()
            x, y, w, h = _work_area()
            self.geometry("%dx%d+%d+%d" % (w, h, x, y))
            self._max = True
        else:
            if self._restore:
                self.geometry(self._restore)
            self._max = False
        self._show_grips(not self._max)

    def _minimize(self):
        try:
            from ctypes import windll
            windll.user32.ShowWindow(self._hwnd(), 6)   # SW_MINIMIZE
        except Exception:
            try:
                self.iconify()
            except Exception:
                pass

    def _close(self):
        if self.busy:
            if not messagebox.askyesno(APP_NAME, "正在处理中，确定要退出吗？"):
                return
        self._anim_on = False
        self.destroy()

    def _rs_press(self, e, d):
        if self._max:
            return
        self._resize = (d, e.x_root, e.y_root, self.winfo_rootx(), self.winfo_rooty(),
                        self.winfo_width(), self.winfo_height())

    def _rs_move(self, e):
        if not self._resize:
            return
        d, sx, sy, x0, y0, w0, h0 = self._resize
        dx, dy = e.x_root - sx, e.y_root - sy
        x, y, w, h = x0, y0, w0, h0
        if "e" in d:
            w = w0 + dx
        if "s" in d:
            h = h0 + dy
        if "w" in d:
            w = w0 - dx
            x = x0 + dx
        if "n" in d:
            h = h0 - dy
            y = y0 + dy
        mw, mh = self.minsize()
        if w < mw:
            if "w" in d:
                x = x0 + (w0 - mw)
            w = mw
        if h < mh:
            if "n" in d:
                y = y0 + (h0 - mh)
            h = mh
        self.geometry("%dx%d+%d+%d" % (w, h, x, y))

    def _rs_release(self, _e):
        self._resize = None

    def _show_grips(self, show):
        for g in getattr(self, "_grips", []):
            if show:
                g.place(**g._place_kw)
            else:
                g.place_forget()

    def _build_grips(self):
        G, C = 5, 9
        specs = [
            ("n", dict(relx=0, rely=0, relwidth=1, height=G, anchor="nw"), "size_ns"),
            ("s", dict(relx=0, rely=1, relwidth=1, height=G, anchor="sw"), "size_ns"),
            ("w", dict(relx=0, rely=0, relheight=1, width=G, anchor="nw"), "size_we"),
            ("e", dict(relx=1, rely=0, relheight=1, width=G, anchor="ne"), "size_we"),
            ("nw", dict(relx=0, rely=0, width=C, height=C, anchor="nw"), "size_nw_se"),
            ("ne", dict(relx=1, rely=0, width=C, height=C, anchor="ne"), "size_ne_sw"),
            ("sw", dict(relx=0, rely=1, width=C, height=C, anchor="sw"), "size_ne_sw"),
            ("se", dict(relx=1, rely=1, width=C, height=C, anchor="se"), "size_nw_se"),
        ]
        self._grips = []
        for d, kw, cur in specs:
            g = tk.Frame(self, bg=BORDER, cursor=cur)
            g._place_kw = kw
            g.bind("<ButtonPress-1>", lambda e, _d=d: self._rs_press(e, _d))
            g.bind("<B1-Motion>", self._rs_move)
            g.bind("<ButtonRelease-1>", self._rs_release)
            g.place(**kw)
            self._grips.append(g)
        for g in self._grips:
            g.lift()

    # ------------------------------------------------------------ 样式
    def _style(self):
        s = ttk.Style(self)
        try:
            s.theme_use("clam")
        except tk.TclError:
            pass
        s.configure("TFrame", background=BG)
        s.configure("Treeview", font=(CJK, 9), rowheight=22, background=PANEL2,
                    fieldbackground=PANEL2, foreground=TEXT, borderwidth=1, relief="flat",
                    bordercolor=LINE2, lightcolor=PANEL2, darkcolor=PANEL2)
        s.configure("Treeview.Heading", font=(CJK, 9, "bold"), background=PANEL,
                    foreground=MUTED, relief="flat", borderwidth=0)
        s.map("Treeview", background=[("selected", "#123244")],
              foreground=[("selected", CYAN)])
        s.map("Treeview.Heading", background=[("active", "#161C2B")])

    # ------------------------------------------------------------ 界面
    def _ui(self):
        shell = tk.Frame(self, bg=BG)
        shell.pack(fill="both", expand=True, padx=1, pady=1)
        self._shell = shell

        # ---- 标题栏
        tb = tk.Frame(shell, bg=PANEL, height=48)
        tb.pack(side="top", fill="x")
        tb.pack_propagate(False)
        logo = tk.Canvas(tb, width=34, height=34, bg=PANEL, highlightthickness=0, bd=0)
        logo.pack(side="left", padx=(16, 10))
        self._logo = logo
        namebox = tk.Frame(tb, bg=PANEL)
        namebox.pack(side="left")
        tk.Label(namebox, text="LOOPCUT", bg=PANEL, fg=TEXT,
                 font=(DISPLAY, 15, "bold"), anchor="w").pack(side="left")
        tk.Label(namebox, text="循环裁切器", bg=PANEL, fg=MUTED,
                 font=(CJK, 10), anchor="w").pack(side="left", padx=(10, 0))
        tk.Label(namebox, text="v" + VERSION, bg=PANEL, fg=CYAN,
                 font=(MONO, 9), anchor="w").pack(side="left", padx=(10, 0))

        # 窗口按钮
        wb = tk.Frame(tb, bg=PANEL)
        wb.pack(side="right", padx=(0, 6))
        WinButton(wb, "close", self._close, bg=PANEL).pack(side="right")
        WinButton(wb, "max", self._toggle_max, bg=PANEL).pack(side="right")
        WinButton(wb, "min", self._minimize, bg=PANEL).pack(side="right")

        # 关于 / 说明
        hb = tk.Frame(tb, bg=PANEL)
        hb.pack(side="right", padx=(0, 14))
        NeonButton(hb, text="使用说明", command=self._help, width=84, height=28,
                   bg=PANEL, font=(CJK, 9)).pack(side="right", padx=(6, 0))
        NeonButton(hb, text="关于", command=self._about, width=60, height=28,
                   bg=PANEL, font=(CJK, 9)).pack(side="right")

        # 标题栏频谱
        self.spec = tk.Canvas(tb, width=150, height=34, bg=PANEL, highlightthickness=0, bd=0)
        self.spec.pack(side="right", padx=(0, 18))
        tk.Frame(shell, bg=LINE, height=1).pack(side="top", fill="x")

        # 标题栏拖拽：整条标题栏（Logo / 名称 / 频谱 / 空白处）都能拖动、双击最大化；
        # 窗口按钮与「使用说明 / 关于」保持自己的点击事件
        self._tb = tb
        self._bind_drag(tb, skip=(wb, hb))
        self._neon_line = tk.Canvas(shell, height=2, bg=BG, highlightthickness=0, bd=0)
        self._neon_line.pack(side="top", fill="x")
        self._neon_line.bind("<Configure>", lambda e: self._draw_neon_line())

        # ---- ⑦ 底部固定操作面板（最后一步 · 手动点击）：先于内容区 pack 到 bottom，永远先分配空间
        bottom = tk.Frame(shell, bg=PANEL, highlightbackground=LINE, highlightthickness=1)
        bottom.pack(side="bottom", fill="x", padx=14, pady=(0, 12))
        self.action_bar = bottom
        tk.Frame(bottom, bg=CYAN, height=2, width=46).place(x=0, y=0)
        ai = tk.Frame(bottom, bg=PANEL)
        ai.pack(fill="x", padx=14, pady=(11, 6))
        chip = tk.Canvas(ai, width=26, height=20, bg=PANEL, highlightthickness=0, bd=0)
        chip.pack(side="left", padx=(0, 8))
        chip.create_polygon(_chamfer(1, 1, 24, 18, 4), fill=PANEL2, outline=CYAN, width=1)
        chip.create_text(13, 10, text="7", fill=CYAN, font=(DISPLAY, 10, "bold"))
        tk.Label(ai, text="开始处理", bg=PANEL, fg=TEXT,
                 font=(CJK, 11, "bold")).pack(side="left", padx=(0, 10))
        tk.Label(ai, text="手动点击 · 最后一步，导出文件", bg=PANEL, fg=DIM,
                 font=(CJK, 9)).pack(side="left", padx=(0, 14))
        self.btn_export = NeonButton(ai, text="开始处理", kind="primary",
                                     command=lambda: self._start(False),
                                     width=168, height=36, bg=PANEL)
        self.btn_export.pack(side="left", padx=(0, 8))
        self.btn_cancel = NeonButton(ai, text="取消", kind="danger", command=self._cancel,
                                     width=76, height=36, bg=PANEL, state="disabled")
        self.btn_cancel.pack(side="left", padx=(0, 8))
        NeonButton(ai, text="打开输出目录", command=self._open_out,
                   width=124, height=36, bg=PANEL).pack(side="left")
        self.action_hint = tk.Label(ai, text="", bg=PANEL, fg=MUTED, font=(CJK, 9))
        self.action_hint.pack(side="right")

        st = tk.Frame(bottom, bg=PANEL)
        st.pack(fill="x", padx=14, pady=(0, 11))
        self.pbar = NeonProgress(st, width=300, height=10, bg=PANEL)
        self.pbar.pack(side="left", padx=(0, 12))
        self.status = tk.Label(st, text="就绪 · 添加音频后先点 ③「分析预览」，确认无误再点 ⑦「开始处理」",
                               bg=PANEL, fg=MUTED, font=(CJK, 9))
        self.status.pack(side="left")
        tk.Label(st, text="OFFLINE · 完全离线运行 · by %s" % AUTHOR, bg=PANEL, fg=DIM,
                 font=(MONO, 9)).pack(side="right")

        # ---- 主体
        body = tk.Frame(shell, bg=BG)
        body.columnconfigure(0, weight=0, minsize=440)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        left_outer = tk.Frame(body, bg=BG)
        left_outer.grid(row=0, column=0, sticky="nsew", padx=(14, 12))
        cv = tk.Canvas(left_outer, bg=BG, highlightthickness=0)
        lsb = NeonScrollbar(left_outer, command=cv.yview, width=10, bg=BG)
        cv.configure(yscrollcommand=lsb.set)
        cv.pack(side="left", fill="both", expand=True)
        lsb.place(relx=1.0, rely=0, relheight=1.0, anchor="ne", width=10)
        lsb.place_forget()
        left = tk.Frame(cv, bg=BG)
        self._left_win = cv.create_window((0, 0), window=left, anchor="nw")
        left.bind("<Configure>", lambda e, _cv=cv: (
            _cv.configure(scrollregion=_cv.bbox("all")), self._schedule_sync()))
        cv.bind("<Configure>", lambda e, _cv=cv, _id=self._left_win: (
            _cv.itemconfig(_id, width=max(320, e.width - 16)), self._schedule_sync()))
        cv.bind("<MouseWheel>",
                lambda e, _cv=cv: _cv.yview_scroll(int(-1 * (e.delta / 120)), "units"))
        self.left_canvas = cv
        self.left_panel = left
        self.left_sb = lsb

        right = tk.Frame(body, bg=BG)
        right.grid(row=0, column=1, sticky="nsew", padx=(0, 14))

        # ---- ① 源文件 / 统一输入队列
        c1, i1 = make_card(left, 1, "源文件 · 输入队列")
        c1.pack(fill="x", pady=(0, 10))
        row = tk.Frame(i1, bg=PANEL)
        row.pack(fill="x")
        self.path_var = tk.StringVar()
        # width 给小值：Entry 默认请求 20 字符宽，会把右边两个按钮挤压缩（v1.3.2 之前「添加文件夹…」被裁）
        ent = make_entry(row, self.path_var, width=6)
        ent.pack(side="left", fill="x", expand=True, ipady=6)
        ent.bind("<Return>", lambda e: self._add_typed())
        NeonButton(row, text="添加文件…", command=self._pick_files, width=104, height=32,
                   bg=PANEL).pack(side="left", padx=(8, 4))
        NeonButton(row, text="添加文件夹…", command=self._pick_folder, width=116, height=32,
                   bg=PANEL).pack(side="left")

        sub = tk.Frame(i1, bg=PANEL)
        sub.pack(fill="x", pady=(9, 6))
        self.recursive_var = tk.BooleanVar(value=True)
        NeonCheck(sub, "包含子文件夹", self.recursive_var,
                  command=self._rescan_folder, bg=PANEL).pack(side="left")
        NeonButton(sub, text="移除选中", command=self._remove_selected, width=86, height=28,
                   bg=PANEL, font=(CJK, 9)).pack(side="right", padx=(4, 0))
        NeonButton(sub, text="清空", command=self._clear_queue, width=58, height=28,
                   bg=PANEL, font=(CJK, 9)).pack(side="right")

        wrap = tk.Frame(i1, bg=PANEL, height=116)
        wrap.pack(fill="x")
        wrap.pack_propagate(False)   # 队列区固定高度：条目多了走自身滚动条，左栏高度不跳
        cols = ("no", "file", "status", "verdict")
        self.tree = ttk.Treeview(wrap, columns=cols, show="headings", height=4)
        for col, txt, w, anchor, stretch in (
            ("no", "#", 32, "center", False),
            ("file", "文件", 172, "w", True),
            ("status", "状态", 58, "center", False),
            ("verdict", "判定", 106, "center", False),
        ):
            self.tree.heading(col, text=txt)
            self.tree.column(col, width=w, anchor=anchor, stretch=stretch)
        vs = NeonScrollbar(wrap, command=self.tree.yview, width=10, bg=PANEL)
        self.tree.configure(yscrollcommand=vs.set)
        self.tree.pack(side="left", fill="x", expand=True)
        vs.pack_forget()
        self.tree_sb = vs
        self.tree.tag_configure("ok", foreground=LIME)
        self.tree.tag_configure("warn", foreground=AMBER)
        self.tree.tag_configure("err", foreground=RED)
        self.tree.tag_configure("run", foreground=CYAN)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        self.mode_lbl = tk.Label(i1, text="", bg=PANEL, fg=CYAN, font=(CJK, 9),
                                 anchor="w", justify="left", wraplength=400)
        self.mode_lbl.pack(fill="x", pady=(9, 0))
        tk.Label(i1, text="路径框可粘贴后按回车 · 支持 mp3 / wav / flac / ogg / m4a · 源曲建议 ≥ 90 秒",
                 bg=PANEL, fg=DIM, font=(CJK, 9), anchor="w", justify="left",
                 wraplength=380).pack(fill="x", pady=(3, 0))

        # ---- ② 参数
        c2, i2 = make_card(left, 2, "参数")
        c2.pack(fill="x", pady=(0, 10))
        g = tk.Frame(i2, bg=PANEL)
        g.pack(fill="x")
        g.columnconfigure(1, weight=1)

        self.length_var = tk.StringVar(value="60")
        self.snap_var = tk.BooleanVar(value=True)
        self.target_var = tk.StringVar(value="")
        self.mode_var = tk.StringVar(value="preroll")
        self.preroll_var = tk.StringVar(value="0.5")
        self.mp3_var = tk.BooleanVar(value=True)
        self.outdir_var = tk.StringVar(value="")

        def lab(parent, text, r, c=0, **kw):
            tk.Label(parent, text=text, bg=PANEL, fg=MUTED, font=(CJK, 10),
                     anchor="w", **kw).grid(row=r, column=c, sticky="w", pady=5)

        r = 0
        lab(g, "目标时长", r)
        box = tk.Frame(g, bg=PANEL)
        box.grid(row=r, column=1, sticky="w", pady=5)
        make_spin(box, self.length_var, 10, 300).pack(side="left")
        tk.Label(box, text="秒", bg=PANEL, fg=DIM, font=(CJK, 9)).pack(side="left", padx=6)

        r += 1
        NeonCheck(g, "自动校正 BPM 到最近的 4 的倍数", self.snap_var,
                  bg=PANEL).grid(row=r, column=0, columnspan=2, sticky="w", pady=(8, 2))

        r += 1
        lab(g, "目标 BPM", r)
        box2 = tk.Frame(g, bg=PANEL)
        box2.grid(row=r, column=1, sticky="w", pady=5)
        make_entry(box2, self.target_var, width=10, mono=True).pack(side="left", ipady=4)
        tk.Label(box2, text="留空 = 自动", bg=PANEL, fg=DIM, font=(CJK, 9)).pack(side="left", padx=8)

        r += 1
        lab(g, "循环方式", r)
        rb = tk.Frame(g, bg=PANEL)
        rb.grid(row=r, column=1, sticky="w", pady=5)
        NeonRadio(rb, "预卷式（推荐）", self.mode_var, "preroll", bg=PANEL).pack(anchor="w")
        NeonRadio(rb, "普通 crossfade", self.mode_var, "xfade", bg=PANEL).pack(anchor="w")

        r += 1
        lab(g, "预卷长度", r)
        box3 = tk.Frame(g, bg=PANEL)
        box3.grid(row=r, column=1, sticky="w", pady=5)
        make_spin(box3, self.preroll_var, 0.25, 2.0, inc=0.25).pack(side="left")
        tk.Label(box3, text="秒", bg=PANEL, fg=DIM, font=(CJK, 9)).pack(side="left", padx=6)

        r += 1
        lab(g, "输出目录", r)
        orow = tk.Frame(g, bg=PANEL)
        orow.grid(row=r, column=1, sticky="ew", pady=5)
        make_entry(orow, self.outdir_var).pack(side="left", fill="x", expand=True, ipady=4)
        NeonButton(orow, text="…", command=self._browse_out, width=34, height=28,
                   bg=PANEL, font=(DISPLAY, 11, "bold")).pack(side="left", padx=(6, 0))

        r += 1
        NeonCheck(g, "同时生成 mp3 试听版（需系统 ffmpeg，可选）", self.mp3_var,
                  bg=PANEL).grid(row=r, column=0, columnspan=2, sticky="w", pady=(10, 0))

        # ---- ③ 分析预览（手动点击）：只分析不写文件，结果显示在 ④⑤⑥
        right.columnconfigure(0, weight=1)
        right.rowconfigure(2, weight=3, minsize=145)
        right.rowconfigure(3, weight=2, minsize=115)
        pv = tk.Frame(right, bg=PANEL, highlightbackground=LINE, highlightthickness=1)
        pv.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        tk.Frame(pv, bg=CYAN, height=2, width=46).place(x=0, y=0)
        tk.Frame(pv, bg=MAGENTA, height=2, width=18).place(relx=1.0, x=-18, y=0)
        pi = tk.Frame(pv, bg=PANEL)
        pi.pack(fill="x", padx=14, pady=7)
        chip = tk.Canvas(pi, width=26, height=20, bg=PANEL, highlightthickness=0, bd=0)
        chip.pack(side="left", padx=(0, 8))
        chip.create_polygon(_chamfer(1, 1, 24, 18, 4), fill=PANEL2, outline=CYAN, width=1)
        chip.create_text(13, 10, text="3", fill=CYAN, font=(DISPLAY, 10, "bold"))
        tk.Label(pi, text="分析预览", bg=PANEL, fg=TEXT,
                 font=(CJK, 11, "bold")).pack(side="left", padx=(0, 10))
        tk.Label(pi, text="手动点击 · 只分析不写文件", bg=PANEL, fg=DIM,
                 font=(CJK, 9)).pack(side="left")
        self.btn_analyze = NeonButton(pi, text="分析预览", command=lambda: self._start(True),
                                      width=150, height=30, bg=PANEL)
        self.btn_analyze.pack(side="right")

        # ---- ④ 指标概览（HUD 指标条）—— 与 ③⑤⑥ 一样带 1px 面板外框 + 霓虹角标 + 分隔线（v1.3.7 补）
        hudwrap = tk.Frame(right, bg=PANEL, highlightbackground=LINE, highlightthickness=1)
        hudwrap.grid(row=1, column=0, sticky="ew", pady=(0, 12))
        tk.Frame(hudwrap, bg=CYAN, height=2, width=46).place(x=0, y=0)
        tk.Frame(hudwrap, bg=MAGENTA, height=2, width=18).place(relx=1.0, x=-18, y=0)
        hhead = tk.Frame(hudwrap, bg=PANEL)
        hhead.pack(fill="x", padx=14, pady=(11, 0))
        chip = tk.Canvas(hhead, width=26, height=20, bg=PANEL, highlightthickness=0, bd=0)
        chip.pack(side="left", padx=(0, 8))
        chip.create_polygon(_chamfer(1, 1, 24, 18, 4), fill=PANEL2, outline=CYAN, width=1)
        chip.create_text(13, 10, text="4", fill=CYAN, font=(DISPLAY, 10, "bold"))
        tk.Label(hhead, text="指标概览", bg=PANEL, fg=TEXT,
                 font=(CJK, 11, "bold"), anchor="w").pack(side="left")
        tk.Label(hhead, text="原始 / 有效 BPM · 拍长 · 采用窗口 · 接缝能量比",
                 bg=PANEL, fg=DIM, font=(CJK, 9), anchor="w").pack(side="left", padx=(10, 0))
        tk.Frame(hudwrap, bg=LINE, height=1).pack(fill="x", padx=14, pady=(9, 0))
        hud = tk.Frame(hudwrap, bg=PANEL)
        hud.pack(fill="x", padx=14, pady=(9, 10))
        self.hud = {}
        _tiles = (("raw", "原始 BPM"), ("bpm", "有效 BPM"), ("beat", "拍长"),
                  ("win", "采用窗口"), ("seam", "接缝比"))
        for _i, (key, cap) in enumerate(_tiles):
            tile = tk.Frame(hud, bg=PANEL2, highlightbackground=LINE2, highlightthickness=1)
            tile.pack(side="left", fill="x", expand=True,
                      padx=(0, 8) if _i < len(_tiles) - 1 else (0, 0))
            tk.Frame(tile, bg=CYAN if key in ("raw", "bpm") else MAGENTA,
                     height=2, width=30).place(x=0, y=0)
            tk.Label(tile, text=cap, bg=PANEL2, fg=MUTED, font=(CJK, 9),
                     anchor="w").pack(fill="x", padx=10, pady=(9, 0))
            v = tk.Label(tile, text="— —", bg=PANEL2, fg=TEXT, font=(DISPLAY, 15, "bold"),
                         anchor="w")
            v.pack(fill="x", padx=10, pady=(1, 9))
            self.hud[key] = v

        # ---- ⑤ 曲线
        c4, i4 = make_card(right, 5, "能量曲线", "洋红带 = 选中窗口")
        c4.grid(row=2, column=0, sticky="nsew", pady=(0, 12))
        self.canvas = tk.Canvas(i4, bg="#090C14", highlightthickness=0, height=210)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda e: self._draw_curve(self.last_result))

        # ---- ⑥ 结果
        c5, i5 = make_card(right, 6, "分析结果")
        c5.grid(row=3, column=0, sticky="nsew")
        wrap2 = tk.Frame(i5, bg=PANEL)
        wrap2.pack(fill="both", expand=True)
        self.out = tk.Text(wrap2, height=11, font=(CJK, 10), bg="#090C14", fg=TEXT,
                           relief="flat", bd=0, wrap="word", padx=12, pady=10,
                           insertbackground=CYAN, selectbackground="#123244",
                           selectforeground=CYAN, highlightthickness=1,
                           highlightbackground=LINE, highlightcolor=CYAN)
        sb = NeonScrollbar(wrap2, command=self.out.yview, width=10, bg=PANEL)
        self.out.configure(yscrollcommand=sb.set, state="disabled")
        self.out.pack(side="left", fill="both", expand=True)
        sb.pack_forget()
        self.text_sb = sb
        self.out.bind("<Configure>", lambda e: self._schedule_sync())
        for tag, color in (("ok", LIME), ("warn", AMBER), ("err", RED),
                           ("muted", MUTED), ("bold", CYAN)):
            self.out.tag_configure(tag, foreground=color,
                                   font=(CJK, 10, "bold") if tag in ("ok", "warn", "err", "bold")
                                   else (CJK, 10))

        body.pack(side="top", fill="both", expand=True, pady=(12, 10))

        self._build_grips()
        self._update_mode()
        self._set_hud(None)
        self._draw_curve(None)
        self._draw_logo()
        self._draw_neon_line()

    # ------------------------------------------------------------ 动画
    def _animate(self):
        if not self._anim_on:
            return
        try:
            self._anim_phase += 1
            self._draw_logo()
            self._draw_spectrum()
            if self.busy:
                self.pbar.tick()
            elif self.last_result is None:
                self._draw_curve(None)
        except tk.TclError:
            return
        self.after(90, self._animate)

    def _draw_logo(self):
        c = self._logo
        c.delete("all")
        ph = self._anim_phase * (0.20 if self.busy else 0.05)
        cx = cy = 17
        r = 11
        # 旋转的循环环
        a0 = (ph * 57.3) % 360
        c.create_arc(cx - r, cy - r, cx + r, cy + r, start=a0, extent=250,
                     style="arc", outline=CYAN, width=2.4)
        import math
        ang = math.radians(a0 + 250)
        px, py = cx + r * math.cos(ang), cy - r * math.sin(ang)
        c.create_polygon([(px + 4, py - 1), (px - 4, py - 4), (px - 2, py + 4)],
                         fill=CYAN, outline="")
        pulse = 2.2 + (1.2 if self.busy else 0.6) * abs(math.sin(ph * 2))
        c.create_oval(cx - pulse, cy - pulse, cx + pulse, cy + pulse,
                      fill=MAGENTA, outline="")

    def _draw_spectrum(self):
        c = self.spec
        c.delete("all")
        import math
        n = 22
        ph = self._anim_phase * (0.35 if self.busy else 0.12)
        amp = 1.0 if self.busy else 0.42
        for i in range(n):
            v = abs(math.sin(ph + i * 0.55) * math.cos(ph * 0.6 - i * 0.21))
            h = 3 + v * 26 * amp
            x = i * 6.6
            col = CYAN if i % 3 else MAGENTA
            c.create_rectangle(x, 32 - h, x + 4, 32, fill=col, outline="")

    def _draw_neon_line(self):
        c = self._neon_line
        w = max(int(c.winfo_width()), 10)
        c.delete("all")
        c.create_line(0, 1, w * 0.35, 1, fill=CYAN, width=2)
        c.create_line(w * 0.35, 1, w * 0.55, 1, fill=VIOLET, width=2)
        c.create_line(w * 0.55, 1, w, 1, fill=MAGENTA, width=2)

    # ------------------------------------------------------------ HUD
    def _set_hud(self, r):
        def put(key, text, color=TEXT):
            self.hud[key].configure(text=text, fg=color)
        if not r or not getattr(r, "ok", False):
            for k in self.hud:
                put(k, "— —", DIM)
            return
        put("raw", "%.2f" % r.raw_bpm, TEXT)
        put("bpm", "%.2f" % r.bpm, CYAN if not r.snapped else LIME)
        put("beat", "%.4f s" % r.beat, TEXT)
        put("win", "%.1f–%.1f" % r.window, MAGENTA)
        ratio = r.seam_ratio
        put("seam", "%.2f" % ratio, LIME if 0.8 <= ratio <= 1.25 else AMBER)

    # ------------------------------------------------------------ 队列管理
    def _add_paths(self, paths, silent=False):
        """把文件/文件夹路径加入队列，自动展开文件夹并去重。"""
        if not paths:
            return 0  # 自检/空调用不产生任何提示，避免无意义弹窗
        expanded = []
        for p in paths:
            ap = os.path.abspath(os.path.expanduser(str(p).strip().strip('"')))
            if os.path.isdir(ap):
                expanded.extend(batch.scan_audio(ap, bool(self.recursive_var.get())))
                self.source_folder = ap
            elif os.path.isfile(ap) and batch.is_audio(ap):
                expanded.append(ap)
        existing = set(self.iid_path.values())
        added = 0
        for ap in expanded:
            if ap in existing or not os.path.isfile(ap):
                continue
            existing.add(ap)
            iid = self.tree.insert("", "end", values=(
                str(len(self.items) + 1), os.path.basename(ap), "待处理", "—"))
            self.items.append((iid, ap))
            self.iid_path[iid] = ap
            self.path_iid[ap] = iid
            added += 1
        if added:
            self.batch_summary = ""
        self._update_mode()
        if not silent and added == 0:
            messagebox.showinfo(APP_NAME, "没有新增可识别的音频文件。\n支持 " + " / ".join(batch.AUDIO_EXT))
        return added

    def _pick_files(self):
        ps = filedialog.askopenfilenames(
            title="选择音频文件（可多选）",
            filetypes=[("音频文件", "*.mp3 *.wav *.flac *.ogg *.m4a"), ("所有文件", "*.*")])
        if ps:
            self._add_paths(ps)

    def _pick_folder(self):
        p = filedialog.askdirectory(title="选择包含音乐的文件夹")
        if not p:
            return
        self.path_var.set(p)
        self.source_folder = os.path.abspath(p)
        if not self.outdir_var.get().strip():
            self.outdir_var.set(os.path.join(p, "LoopCut输出"))
        n = self._add_paths([p], silent=True)
        self.status.configure(text="扫描到 %d 首音频，新增 %d 首" %
                              (len(batch.scan_audio(self.source_folder, bool(self.recursive_var.get()))), n))
        if n == 0:
            messagebox.showinfo(APP_NAME, "该文件夹里没有新增可识别的音频文件。")

    def _add_typed(self):
        p = self.path_var.get().strip()
        if not p:
            return
        if os.path.isdir(p) and not self.outdir_var.get().strip():
            self.outdir_var.set(os.path.join(p, "LoopCut输出"))
        n = self._add_paths([p])
        if n:
            self.status.configure(text="已添加 %d 首到队列" % n)
            self.path_var.set("")

    def _rescan_folder(self):
        """切换「包含子文件夹」时重新扫描已选文件夹，保留手动添加的其他文件。"""
        if not self.source_folder or not os.path.isdir(self.source_folder) or self.busy:
            return
        prefix = self.source_folder.lower().rstrip(os.sep) + os.sep
        keep = [p for _i, p in self.items if not p.lower().startswith(prefix)]
        want = batch.scan_audio(self.source_folder, bool(self.recursive_var.get()))
        current = {p for _i, p in self.items if p.lower().startswith(prefix)}
        if set(want) == current:
            return
        self._clear_queue(silent=True)
        self._add_paths(keep, silent=True)
        self._add_paths(sorted(want), silent=True)
        self.status.configure(text="重新扫描：文件夹内 %d 首，队列共 %d 首" %
                              (len(want), len(self.items)))

    def _remove_selected(self):
        if self.busy:
            return
        for iid in self.tree.selection():
            p = self.iid_path.pop(iid, None)
            if p:
                self.path_iid.pop(p, None)
                self.results.pop(p, None)
            self.tree.delete(iid)
        self.items = [(i, p) for i, p in self.items if self.tree.exists(i)]
        for k, (iid, _p) in enumerate(self.items, 1):
            self.tree.set(iid, "no", str(k))
        self.batch_summary = ""
        self._update_mode()

    def _clear_queue(self, silent=False):
        if self.busy:
            return
        for iid, _p in self.items:
            if self.tree.exists(iid):
                self.tree.delete(iid)
        self.items = []
        self.iid_path = {}
        self.path_iid = {}
        self.results = {}
        self.results_list = []
        self.batch_summary = ""
        self.last_result = None
        if not silent:
            self._set_out("队列已清空。\n添加 1 首进入单曲模式，添加多首进入批量模式。", "muted")
            self._set_hud(None)
            self._draw_curve(None)
        self._update_mode()

    @staticmethod
    def _short_verdict(v):
        if v.startswith("✅"):
            return "✅ 可直接用"
        if v.startswith("⚠"):
            return "⚠ " + v.split("，")[-1].replace("可用，但", "")
        if v.startswith("❌"):
            return "❌ 不建议"
        return v or "—"

    def _update_mode(self):
        n = len(self.items)
        single = n <= 1
        self.btn_analyze.configure(text="分析预览" if single else "批量预览（%d 首）" % n)
        self.btn_export.configure(text=("开始处理（1 首）" if n == 1 else ("开始处理（%d 首）" % n))
                                 if n else "开始处理")
        if n == 0:
            self.mode_lbl.configure(text="当前：队列为空 · 添加 1 首为单曲模式，多首为批量模式")
            self.curve_hint = "添加音频并分析后，这里显示能量曲线"
        elif single:
            self.mode_lbl.configure(text="当前：单曲模式（1 首）· 右侧显示该曲能量曲线与完整分析")
            self.curve_hint = "分析或导出后显示该曲全曲能量曲线"
        else:
            self.mode_lbl.configure(text="当前：批量模式（%d 首）· 共用参数，点队列看单首" % n)
            self.curve_hint = "批量模式：点左侧队列任意一首查看该首能量曲线"
        self.action_hint.configure(
            text=("单曲模式 · 1 首" if n == 1 else ("批量模式 · %d 首" % n)) if n else "先在 ① 添加音频")
        if not self.busy:
            self.btn_cancel.configure(state="disabled")
        self._schedule_sync()

    # ------------------------------------------------------------ 事件
    def _browse_out(self):
        p = filedialog.askdirectory(title="选择输出目录")
        if p:
            self.outdir_var.set(p)

    def _open_out(self):
        p = self.outdir_var.get().strip()
        if not p and self.items:
            p = os.path.dirname(self.items[0][1])
        if p and os.path.isdir(p):
            try:
                os.startfile(p)
            except Exception:
                subprocess.Popen(["explorer", p])
        else:
            messagebox.showinfo(APP_NAME, "输出目录尚不存在，请先导出一次。")

    def _on_select(self, _event=None):
        """点队列某首 -> 右侧显示该首详情与能量曲线；无选中 -> 回到批量汇总。"""
        sel = self.tree.selection()
        if not sel:
            if self.batch_summary:
                self._set_out(self.batch_summary)
                self.last_result = None
                self._set_hud(None)
                self._draw_curve(None)
            return
        iid = sel[0]
        p = self.iid_path.get(iid, "")
        if not p:
            return
        rec = self.results.get(p)
        if rec is None:
            self._set_out("待处理：%s\n\n点「分析预览」或「开始处理」后，这里显示该首完整分析。" %
                          os.path.basename(p), "muted")
            self.last_result = None
            self._set_hud(None)
            self._draw_curve(None)
            return
        r, err = rec
        if not r or not r.ok:
            self._set_out("处理失败：%s\n%s" % (os.path.basename(p), err or (r.message if r else "未知")), "err")
            self.last_result = None
            self._set_hud(None)
            self._draw_curve(None)
            return
        idx = next((i for i, (_i, pp) in enumerate(self.items, 1) if pp == p), 0)
        prefix = "【队列 %d / %d】%s\n\n" % (idx, len(self.items), os.path.basename(p))
        self._set_out(prefix + self._format(r))
        self.last_result = r
        self._set_hud(r)
        self._draw_curve(r)

    def _make_options(self, dry):
        def num(var, default, cast=float):
            try:
                return cast(var.get().strip())
            except (ValueError, tk.TclError):
                return default
        return engine.Options(
            length=max(10.0, min(300.0, num(self.length_var, 60.0))),
            auto_snap=bool(self.snap_var.get()),
            target_bpm=num(self.target_var, 0.0),
            loop_mode=self.mode_var.get(),
            preroll=max(0.25, min(2.0, num(self.preroll_var, 0.5))),
            outdir=self.outdir_var.get().strip(),
            make_mp3=bool(self.mp3_var.get()),
            dry_run=dry,
        )

    def _start(self, dry):
        if self.busy:
            return
        if not self.items:
            messagebox.showwarning(APP_NAME, "队列为空。\n请先添加音频文件，或添加一个文件夹自动识别。")
            return
        opt = self._make_options(dry)
        n = len(self.items)
        if n > 1 and not dry and opt.make_mp3 and n >= 5:
            if not messagebox.askyesno(
                    APP_NAME,
                    "批量 %d 首，每首都要调用 ffmpeg 生成 mp3 试听版，会明显变慢。\n\n仍要生成 mp3 吗？" % n):
                opt.make_mp3 = False
        self.busy = True
        self.cancel_evt.clear()
        self.btn_analyze.configure(state="disabled")
        self.btn_export.configure(state="disabled")
        self.btn_cancel.configure(state="normal" if n > 1 else "disabled")
        self.pbar["value"] = 0
        self.status.configure(text="处理中…")
        items = list(self.items)
        if n == 1:
            threading.Thread(target=self._worker_single, args=(items[0][1], opt), daemon=True).start()
        else:
            folder = self.source_folder or os.path.dirname(items[0][1])
            for iid, _p in items:
                self.tree.set(iid, "status", "待处理")
                self.tree.set(iid, "verdict", "—")
                self.tree.item(iid, tags=())
            self.batch_summary = ""
            threading.Thread(target=self._worker_batch,
                             args=(items, opt, dry, folder), daemon=True).start()

    def _cancel(self):
        if self.busy:
            self.cancel_evt.set()
            self.status.configure(text="正在取消…（当前这首完成后停止）")

    # ------------------------------------------------------------ 后台
    def _worker_single(self, path, opt):
        try:
            r = engine.process(path, opt, lambda m, p: self.q.put(("progress", m, p)))
            self.q.put(("done", r))
        except Exception as exc:
            self.q.put(("error", "%s: %s" % (type(exc).__name__, exc)))

    def _worker_batch(self, items, opt, dry, folder):
        total = len(items)
        results = []
        for idx, (iid, path) in enumerate(items):
            if self.cancel_evt.is_set():
                self.q.put(("cancelled_item", iid))
                continue
            self.q.put(("item", iid))
            try:
                one = engine.Options(**vars(opt))

                def cb(msg, pct, _idx=idx, _total=total):
                    self.q.put(("progress",
                                "[%d/%d] %s" % (_idx + 1, _total, msg),
                                (_idx + pct / 100.0) / _total * 100.0))

                r = engine.process(path, one, cb)
                results.append((path, r, None))
                self.q.put(("done_item", iid, path, r))
            except Exception as exc:
                err = "%s: %s" % (type(exc).__name__, exc)
                results.append((path, None, err))
                self.q.put(("fail_item", iid, path, err))
            self.q.put(("progress", "已完成 %d / %d" % (idx + 1, total),
                        (idx + 1) / total * 100.0))
        report = batch.write_report(results, opt, opt.outdir, folder, dry=dry)
        self.q.put(("all_done", results, report, self.cancel_evt.is_set(),
                    dry, opt, opt.outdir or folder))

    # ------------------------------------------------------------ 轮询
    def _poll(self):
        try:
            while True:
                item = self.q.get_nowait()
                kind = item[0]
                if kind == "progress":
                    self.status.configure(text=item[1])
                    self.pbar["value"] = item[2]
                elif kind == "done":
                    self._finish_single(item[1])
                elif kind == "error":
                    self._finish_error(item[1])
                elif kind == "item":
                    iid = item[1]
                    self.tree.set(iid, "status", "处理中")
                    self.tree.item(iid, tags=("run",))
                    self.tree.see(iid)
                elif kind == "done_item":
                    iid, path, r = item[1], item[2], item[3]
                    tag = "ok" if r.verdict.startswith("✅") else (
                        "warn" if r.verdict.startswith("⚠") else "err")
                    self.results[path] = (r, None)
                    self.tree.set(iid, "status", "完成" if r.ok else "失败")
                    self.tree.set(iid, "verdict", self._short_verdict(r.verdict) if r.ok else "❌")
                    self.tree.item(iid, tags=(tag,))
                elif kind == "fail_item":
                    iid, path, msg = item[1], item[2], item[3]
                    self.results[path] = (None, msg)
                    self.tree.set(iid, "status", "失败")
                    self.tree.set(iid, "verdict", "❌")
                    self.tree.item(iid, tags=("err",))
                elif kind == "cancelled_item":
                    self.tree.set(item[1], "status", "已取消")
                elif kind == "all_done":
                    self._finish_batch(*item[1:])
        except queue.Empty:
            pass
        except tk.TclError:
            return
        try:
            self.after(80, self._poll)
        except tk.TclError:
            return

    def _unlock(self):
        self.busy = False
        self.btn_analyze.configure(state="normal")
        self.btn_export.configure(state="normal")
        self.btn_cancel.configure(state="disabled")
        self._update_mode()

    def _finish_single(self, r):
        self._unlock()
        self.pbar["value"] = 100
        self.last_result = r if r.ok else None
        self.status.configure(text=r.message if r.ok else "处理失败")
        if self.items:
            iid = self.items[0][0]
            tag = "ok" if r.ok and r.verdict.startswith("✅") else (
                "warn" if r.ok and r.verdict.startswith("⚠") else "err")
            self.tree.set(iid, "status", "完成" if r.ok else "失败")
            self.tree.set(iid, "verdict", self._short_verdict(r.verdict) if r.ok else "❌")
            self.tree.item(iid, tags=(tag,))
            self.results[self.items[0][1]] = (r, None)
        if not r.ok:
            self._set_out("处理失败：\n%s" % r.message, "err")
            self._set_hud(None)
            self._draw_curve(None)
            return
        self._set_out(self._format(r))
        self._set_hud(r)
        self._draw_curve(r)

    def _finish_error(self, msg):
        self._unlock()
        self.status.configure(text="出错")
        self._set_out("发生错误：\n%s" % msg, "err")
        messagebox.showerror(APP_NAME, "处理失败：\n%s" % msg)

    def _finish_batch(self, results, report, cancelled, dry, opt, outdir):
        self._unlock()
        self.pbar["value"] = 100
        self.results_list = results
        self.batch_summary = batch.summary_text(results, opt, report, dry, cancelled, outdir)
        ok = sum(1 for _p, r, _e in results if r and r.ok)
        self.status.configure(text="完成：成功 %d 首 / 共 %d 首%s" %
                              (ok, len(results), "（已取消）" if cancelled else ""))
        self.last_result = None
        self._set_hud(None)
        sel = self.tree.selection()
        if sel:
            self.tree.selection_remove(*sel)
        self._set_out(self.batch_summary)
        self._draw_curve(None)

    def _format(self, r):
        lines = []
        lines.append("源文件：%s" % os.path.basename(r.source))
        lines.append("源时长：%.3f 秒" % r.src_dur)
        lines.append("原始实测 BPM：%.2f  |  节拍清晰度 %.2f" % (r.raw_bpm, r.clarity))
        if r.snapped:
            lines.append("BPM 校正：%.2f → %d（OLA 变速不变调，比 %.5f）" %
                         (r.raw_bpm, int(r.bpm), r.snap_ratio))
        else:
            lines.append("BPM 校正：未启用")
        lines.append("有效 BPM：%.2f  |  拍长 %.4f 秒" % (r.bpm, r.beat))
        lines.append("采用窗口：%.3f — %.3f 秒" % r.window)
        lines.append("循环方式：%s（%.2f 秒预卷）" %
                     ("预卷式" if r.loop_mode == "preroll" else "普通 crossfade", r.preroll))
        lines.append("循环接缝：值跳变 %.6f  |  首/末能量比 %.2f" % (r.val_jump, r.seam_ratio))
        if r.longest >= 3:
            lines.append("最长低谷：%d 秒（窗口内相对 %.1f 秒处）" % (r.longest, r.dip_start))
        lines.append("")
        lines.append("【适用性判定】%s" % r.verdict)
        for x in r.issues:
            lines.append("  · " + x)
        lines.append("")
        if r.wav_path:
            lines.append("输出 WAV：%s" % r.wav_path)
            if r.mp3_path:
                lines.append("试听 MP3：%s" % r.mp3_path)
            lines.append("剪辑报告：%s" % r.report_path)
            lines.append("（报告含 M01—M27 按实测 BPM 量化的 Marker）")
        else:
            lines.append("分析预览模式，未写出文件。确认参数后点「开始处理」。")
        return "\n".join(lines)

    # ------------------------------------------------------------ 绘制
    def _draw_curve(self, r):
        c = self.canvas
        c.delete("all")
        W, H = max(c.winfo_width(), 400), max(c.winfo_height(), 160)
        pad, top, bottom = 34, 14, 26
        pw, ph = W - 2 * pad, H - top - bottom
        c.create_rectangle(pad, top, pad + pw, top + ph, outline=LINE2, fill="#0A0E17")
        # 网格
        for i in range(1, 4):
            y = top + ph * i / 4.0
            c.create_line(pad, y, pad + pw, y, fill="#141A28", width=1)
        if not r or r.curve is None or len(r.curve[0]) < 2:
            import math
            n = 46
            ph2 = self._anim_phase * 0.16
            bw = pw / float(n)
            for i in range(n):
                v = abs(math.sin(ph2 + i * 0.42) * math.cos(ph2 * 0.55 - i * 0.17))
                h = 4 + v * ph * 0.42
                x = pad + i * bw
                c.create_rectangle(x + 1, top + ph - h, x + bw - 2, top + ph,
                                   fill="#12303A" if i % 3 else "#3A1230", outline="")
            c.create_text(W / 2, top + ph / 2, text=self.curve_hint,
                          fill=MUTED, font=(CJK, 10))
            return
        t, e = r.curve
        total = float(t[-1]) or 1.0
        mx = float(e.max()) or 1.0
        ws, we = r.window
        xa = pad + ws / total * pw
        xb = pad + min(we, total) / total * pw
        # 选中窗口
        c.create_rectangle(xa, top, xb, top + ph, fill=MAGENTA_D, outline="")
        for k in range(int(xa), int(xb), 8):
            c.create_line(k, top + ph, k + 4, top + ph - 6, fill="#6A1A48", width=1)
        pts = []
        step = max(1, len(t) // 900)
        for i in range(0, len(t), step):
            x = pad + t[i] / total * pw
            y = top + ph - (e[i] / mx) * ph
            pts.extend([x, y])
        if len(pts) >= 4:
            base = [pad, top + ph]
            poly = base + pts + [pts[-2], top + ph]
            c.create_polygon(poly, fill="#0E2A33", outline="")
            c.create_line(pts, fill=CYAN_D, width=4)
            c.create_line(pts, fill=CYAN, width=1.6)
        for x, lab in ((xa, "起点 %.1fs" % ws), (xb, "终点 %.1fs" % we)):
            c.create_line(x, top, x, top + ph, fill=MAGENTA, width=1.6, dash=(4, 3))
            tw = _measure((MONO, 8), lab) + 8
            lx = x + 4 if x + 4 + tw < pad + pw else x - 4 - tw
            c.create_rectangle(lx, top + 3, lx + tw, top + 19, fill="#1A0814", outline="")
            c.create_text(lx + 4, top + 5, text=lab, anchor="nw", fill=MAGENTA, font=(MONO, 8))
        for k in range(0, int(total) + 1, max(10, int(total) // 6)):
            x = pad + k / total * pw
            c.create_line(x, top + ph, x, top + ph + 4, fill=MUTED)
            c.create_text(x, top + ph + 14, text="%ds" % k, fill=MUTED, font=(MONO, 8))
        c.create_text(pad, top + ph + 14, text="0", anchor="e", fill=MUTED, font=(MONO, 8))

    # ------------------------------------------------------------ 杂项
    def _set_out(self, text, tag=None):
        self.out.configure(state="normal")
        self.out.delete("1.0", "end")
        if tag:
            self.out.insert("end", text, tag)
        else:
            for line in text.split("\n"):
                t = None
                if line.startswith("【适用性判定】"):
                    t = "ok" if "✅" in line else ("warn" if "⚠" in line else "err")
                elif line.startswith("【批量") or line.startswith("输出 WAV") or \
                        line.startswith("剪辑报告") or line.startswith("汇总报告"):
                    t = "bold"
                elif line.startswith("判定分布"):
                    t = "bold"
                elif line.strip().startswith("· ") or line.strip().startswith("·"):
                    t = "warn"
                elif "❌" in line or "失败" in line:
                    t = "err"
                if t:
                    self.out.insert("end", line + "\n", t)
                else:
                    self.out.insert("end", line + "\n")
        self.out.configure(state="disabled")
        self.out.see("1.0")
        self._schedule_sync()

    # ------------------------------------------------------------ 滚动条按需显示
    def _schedule_sync(self):
        """合并多次布局变化，避免递归与闪烁。"""
        if self._sync_pending:
            return
        self._sync_pending = True
        try:
            self.after_idle(self._sync_scrollbars)
        except tk.TclError:
            self._sync_pending = False

    def _toggle_sb(self, key, sb, need):
        """只在状态真的变化时才动布局，防止 Configure 回调往复。"""
        if bool(need) == self._sb_shown[key]:
            return
        self._sb_shown[key] = bool(need)
        if key == "left":
            if need:
                sb.place(relx=1.0, rely=0, relheight=1.0, anchor="ne", width=10)
            else:
                sb.place_forget()
            return
        if need:
            # 必须插回主控件之前，否则 expand=True 的主控件会把滚动条挤成 0 宽
            partner = {"tree": self.tree, "text": self.out}[key]
            sb.pack(side="right", fill="y", before=partner)
        else:
            sb.pack_forget()

    def _sync_scrollbars(self):
        """三处滚动条只在内容显示不完整时出现。"""
        self._sync_pending = False
        try:
            need = self.left_panel.winfo_reqheight() > self.left_canvas.winfo_height() + 2
            self._toggle_sb("left", self.left_sb, need)
        except tk.TclError:
            pass
        try:
            vis = int(self.tree.cget("height"))
            self._toggle_sb("tree", self.tree_sb, len(self.items) > vis)
        except (tk.TclError, ValueError):
            pass
        try:
            top, bottom = self.out.yview()
            self._toggle_sb("text", self.text_sb, (bottom - top) < 0.999)
        except (tk.TclError, ValueError):
            pass

    # ------------------------------------------------------------ 弹窗（同样无边框）
    def _info(self, title, text):
        w = tk.Toplevel(self)
        w.overrideredirect(True)
        _set_icon(w)
        w.configure(bg=BORDER)
        w.geometry("700x560")
        w.transient(self)
        try:
            x = self.winfo_rootx() + (self.winfo_width() - 700) // 2
            y = self.winfo_rooty() + (self.winfo_height() - 560) // 2
            w.geometry("700x560+%d+%d" % (max(0, x), max(0, y)))
        except Exception:
            pass
        shell = tk.Frame(w, bg=BG)
        shell.pack(fill="both", expand=True, padx=1, pady=1)
        head = tk.Frame(shell, bg=PANEL, height=42)
        head.pack(fill="x")
        head.pack_propagate(False)
        tk.Label(head, text=title, bg=PANEL, fg=TEXT, font=(CJK, 11, "bold"),
                 anchor="w").pack(side="left", padx=16)
        WinButton(head, "close", w.destroy, bg=PANEL).pack(side="right", padx=(0, 6))
        drag = {"d": None}

        def press(e):
            drag["d"] = (e.x_root - w.winfo_rootx(), e.y_root - w.winfo_rooty())

        def move(e):
            if drag["d"]:
                w.geometry("+%d+%d" % (e.x_root - drag["d"][0], e.y_root - drag["d"][1]))

        for wid in (head,) + tuple(head.winfo_children()):
            if isinstance(wid, WinButton):
                continue
            wid.bind("<ButtonPress-1>", press)
            wid.bind("<B1-Motion>", move)
        tk.Frame(shell, bg=CYAN, height=2).pack(fill="x")
        f = tk.Frame(shell, bg=BG)
        f.pack(fill="both", expand=True, padx=14, pady=12)
        tx = tk.Text(f, font=(CJK, 10), bg="#090C14", fg=TEXT, wrap="word", height=12,
                     relief="flat", bd=0, padx=14, pady=12, insertbackground=CYAN,
                     highlightthickness=1, highlightbackground=LINE, highlightcolor=CYAN)
        sb = NeonScrollbar(f, command=tx.yview, width=10, bg=BG)
        tx.configure(yscrollcommand=sb.set)
        tx.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        tx.insert("1.0", text)
        tx.configure(state="disabled")
        NeonButton(shell, text="关闭", command=w.destroy, width=110, height=34,
                   bg=BG).pack(pady=(0, 14))
        w.grab_set()

    def _help(self):
        self._info("使用说明 · LoopCut v" + VERSION, HELP_TEXT)

    def _about(self):
        self._info("关于 · " + APP_NAME, ABOUT_TEXT)


def _safe_print(text):
    """无控制台 / GBK 控制台下打印含 emoji 的 JSON 不炸。"""
    try:
        print(text)
    except UnicodeEncodeError:
        try:
            print(text.encode("ascii", "replace").decode("ascii"))
        except Exception:
            pass


def main():
    # 隐藏自检：引擎 / 批量链路 / GUI 构建，均不弹窗
    if len(sys.argv) >= 3 and sys.argv[1] == "--selftest":
        import json
        r = engine.process(sys.argv[2], engine.Options(dry_run=True, make_mp3=False), None)
        payload = json.dumps({
            "version": VERSION, "ok": r.ok, "message": r.message,
            "raw_bpm": round(r.raw_bpm, 2), "effective_bpm": round(r.bpm, 2),
            "snapped": r.snapped, "clarity": round(r.clarity, 2),
            "window": [round(x, 3) for x in r.window],
            "seam_ratio": round(r.seam_ratio, 3),
            "val_jump": round(r.val_jump, 6),
            "verdict": r.verdict, "issues": r.issues,
            "markers": len(r.cuts),
        }, ensure_ascii=False)
        try:
            with open(os.path.join(os.environ.get("TEMP", "."), "loopcut_selftest.json"),
                      "w", encoding="utf-8") as f:
                f.write(payload)
        except Exception:
            pass
        _safe_print(payload)
        return

    if len(sys.argv) >= 3 and sys.argv[1] == "--batchtest":
        import json
        folder = sys.argv[2]
        opt = engine.Options(dry_run=True, make_mp3=False)
        files = batch.scan_audio(folder)
        results = []
        for p in files:
            try:
                r = engine.process(p, opt, None)
                results.append((p, r, None))
            except Exception as exc:
                results.append((p, None, str(exc)))
        payload = json.dumps({
            "version": VERSION, "files": len(files),
            "ok": sum(1 for _p, r, _e in results if r and r.ok),
            "summary": batch.summary_text(results, opt, "", True, False, "")[:300],
        }, ensure_ascii=False)
        try:
            with open(os.path.join(os.environ.get("TEMP", "."), "loopcut_batchtest.json"),
                      "w", encoding="utf-8") as f:
                f.write(payload)
        except Exception:
            pass
        _safe_print(payload)
        return

    if len(sys.argv) >= 2 and sys.argv[1] == "--guitest":
        import traceback
        import tkinter.messagebox as mb
        p = os.path.join(os.environ.get("TEMP", "."), "loopcut_guitest.txt")
        # 自检绝不允许弹窗：任何一次 messagebox 调用都会让自检失败
        def _no_dialog(*_a, **_k):
            raise RuntimeError("自检中不允许弹出对话框")
        for name in ("showinfo", "showwarning", "showerror", "askyesno",
                     "askokcancel", "askquestion", "askretrycancel"):
            setattr(mb, name, _no_dialog)
        try:
            app = App()
            assert app.overrideredirect(), "window must be borderless"
            # 标题栏拖拽：整条标题栏都要能拖（Logo / 名称 / 频谱 / 空白处），按钮区不受影响
            assert app._tb.bind("<B1-Motion>"), "titlebar drag not bound"
            for _w in (app._logo, app.spec, app._tb):
                assert _w.bind("<ButtonPress-1>"), "titlebar child drag not bound"
            app.geometry("1080x880+140+100")
            app.update()
            x0, y0 = app.winfo_rootx(), app.winfo_rooty()
            app._tb.event_generate("<ButtonPress-1>", x=300, y=20,
                                   rootx=x0 + 300, rooty=y0 + 20)
            app._tb.event_generate("<B1-Motion>", x=300, y=20,
                                   rootx=x0 + 360, rooty=y0 + 55)
            app.update()
            assert (app.winfo_rootx(), app.winfo_rooty()) == (x0 + 60, y0 + 35), \
                "titlebar drag did not move window: %s -> %s" % (
                    (x0, y0), (app.winfo_rootx(), app.winfo_rooty()))
            app._tb.event_generate("<ButtonRelease-1>", x=300, y=20,
                                   rootx=x0 + 360, rooty=y0 + 55)
            app.update()
            # 图标：ico 文件可定位，且窗口真的拿到了图标句柄（打包后靠 --add-data 带进来）
            app.update()
            app.update_idletasks()
            assert _icon_path(), "res/app.ico not found (打包时漏了 --add-data?)"
            from ctypes import windll as _wd
            assert _wd.user32.SendMessageW(app._hwnd(), 0x007F, 1, 0), \
                "window icon not set (WM_GETICON empty)"
            assert app.tree.winfo_exists(), "queue tree missing"
            assert app.btn_cancel.winfo_exists(), "cancel button missing"
            assert app.btn_export.winfo_exists(), "export button missing"
            assert not hasattr(batch, "BatchWindow"), "legacy batch window still present"
            assert app._add_paths([]) == 0, "empty add should be silent"
            assert len([w for w in app.winfo_children() if isinstance(w, tk.Toplevel)]) == 0, \
                "unexpected dialog window"
            app._update_mode()
            # 几何自检：多种窗口尺寸下主按钮都必须在可视区内（v1.1.0 就栽在这里）
            for geom in ("1080x880", "1080x830", "1080x760", "940x640", "1180x700"):
                app.geometry(geom)
                app.update()
                win_h = app.winfo_height()
                y = app.btn_export.winfo_rooty() - app.winfo_rooty()
                bh = app.btn_export.winfo_height()
                assert bh > 10, "main button has no height"
                assert 0 <= y and y + bh <= win_h, \
                    "%s: main button outside visible area y=%d h=%d win=%d" % (geom, y, bh, win_h)
            assert str(app.action_bar) in app.btn_export.winfo_parent(), "action bar not top-level"
            # 自绘控件不得被压缩或画到 Canvas 之外（v1.3.3 修：按钮被挤窄、进度条右/下描边被裁）
            def _collect(w, out):
                for ch in w.winfo_children():
                    if isinstance(ch, (NeonButton, NeonCheck, NeonProgress)):
                        out.append(ch)
                    _collect(ch, out)
            for geom in ("1080x880", "940x640", "1000x700"):
                app.geometry(geom)
                app.update()
                app.update_idletasks()
                items = []
                _collect(app, items)
                for it in items:
                    if isinstance(it, NeonButton):
                        want = int(it["width"])
                        assert it.winfo_width() == want, \
                            "%s: 按钮被压缩 %d != %d" % (it._text, it.winfo_width(), want)
                    # 自绘内容顶点必须在 Canvas 像素范围内（否则右/下描边会被裁掉）
                    cw, ch = it.winfo_width(), it.winfo_height()
                    if isinstance(it, NeonProgress):
                        for val in (0, 55, 100):
                            it["value"] = val
                            for item in it.find_all():
                                if it.type(item) in ("polygon", "rectangle", "line"):
                                    co = it.coords(item)
                                    xs, ys = co[0::2], co[1::2]
                                    assert min(xs) >= 0 and min(ys) >= 0 \
                                        and max(xs) <= cw - 1 and max(ys) <= ch - 1, \
                                        "进度条画到 Canvas 之外（边框被裁）: %s in %dx%d" % (
                                            it.coords(item), cw, ch)
                        it["value"] = 0
                    else:
                        for item in it.find_all():
                            if it.type(item) in ("polygon", "rectangle", "line"):
                                co = it.coords(item)
                                xs, ys = co[0::2], co[1::2]
                                assert min(xs) >= 0 and min(ys) >= 0 \
                                    and max(xs) <= cw - 1 and max(ys) <= ch - 1, \
                                    "%s 画到 Canvas 之外: %s in %dx%d" % (
                                        type(it).__name__, it.coords(item), cw, ch)
            # 步骤序号徽章必须对齐（v1.3.6 修：④ 曾比 ③⑤⑥ 左移 14px）
            def _chips(w, out):
                for c in w.winfo_children():
                    try:
                        cw, ch = int(c.cget("width")), int(c.cget("height"))
                    except Exception:
                        cw = ch = -1
                    if isinstance(c, tk.Canvas) and cw == 26 and ch == 20 and c.find_all():
                        out.append(c)
                    _chips(c, out)
            app.geometry("1080x880")
            app.update()
            app.update_idletasks()
            chips = []
            _chips(app, chips)
            assert len(chips) == 7, "应有 7 个步骤徽章，实际 %d" % len(chips)
            groups = {}
            for c in chips:
                groups.setdefault(c.winfo_rootx() - app.winfo_rootx(), []).append(c)
            assert len(groups) == 2, "步骤徽章未按左右两栏对齐: %s" % sorted(groups)
            for gx, grp in groups.items():
                assert len(grp) in (3, 4), "徽章分组异常 x=%d n=%d" % (gx, len(grp))
            app.geometry("1080x880")
            app.update()
            # 无边框：缩放抓手存在、最大化可切换
            assert len(app._grips) == 8, "resize grips missing"
            app._toggle_max()
            app.update()
            assert app._max, "maximize failed"
            app._toggle_max()
            app.update()
            assert not app._max, "restore failed"
            # 空队列 / 空结果 / 内容完整时，三条滚动条都应隐藏
            app.geometry("1080x880"); app.update(); app._sync_scrollbars()
            assert not app.tree_sb.winfo_ismapped(), "tree scrollbar visible when not needed"
            assert not app.text_sb.winfo_ismapped(), "text scrollbar visible when not needed"
            assert not app.left_sb.winfo_ismapped(), "left scrollbar visible when content fits"
            # 队列超过可见行数 -> 出现
            for i in range(6):
                iid = app.tree.insert("", "end", values=(str(i + 1), "测试%d.mp3" % i, "待处理", "—"))
                app.items.append((iid, r"C:\fake\测试%d.mp3" % i))
            app._update_mode(); app.update(); app._sync_scrollbars()
            assert app.tree_sb.winfo_ismapped(), "tree scrollbar missing on overflow"
            assert not app.left_sb.winfo_ismapped(), "left scrollbar visible though content fits"
            # 结果文本很长 -> 出现
            app._set_out("\n".join("结果行 %d" % i for i in range(80)))
            app.update(); app._sync_scrollbars()
            assert app.text_sb.winfo_ismapped(), "text scrollbar missing on overflow"
            # 窗口变矮 -> 左栏滚动条出现
            app.geometry("940x640"); app.update(); app._sync_scrollbars()
            assert app.left_sb.winfo_ismapped(), "left scrollbar missing on small window"
            # 恢复大窗口并回到空状态 -> 三条滚动条全部自动隐藏
            app.geometry("1080x880"); app.update()
            app._clear_queue(silent=True)
            app._set_out("")
            app.update(); app._sync_scrollbars()
            assert not app.left_sb.winfo_ismapped(), "left scrollbar not hidden when content fits"
            assert not app.tree_sb.winfo_ismapped(), "tree scrollbar not hidden when empty"
            assert not app.text_sb.winfo_ismapped(), "text scrollbar not hidden when empty"
            # 主按钮在所有尺寸下仍可见
            wh = app.winfo_height()
            y = app.btn_export.winfo_rooty() - app.winfo_rooty()
            assert 0 <= y and y + app.btn_export.winfo_height() <= wh
            app._anim_on = False
            app.destroy()
            with open(p, "w", encoding="utf-8") as f:
                f.write("GUI_OK; QUEUE_OK; NO_DIALOG; LAYOUT_OK; SCROLL_OK; FRAMELESS_OK; "
                    "ICON_OK; DRAG_OK; DRAW_OK; ALIGN_OK")
            os._exit(0)
        except Exception:
            with open(p, "w", encoding="utf-8") as f:
                f.write(traceback.format_exc())
            os._exit(2)
        return

    # 演示模式：注入假数据用于界面截图检查（开发用）
    if len(sys.argv) >= 2 and sys.argv[1] == "--demo":
        try:
            from ctypes import windll
            windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
        import math
        import numpy as np
        app = App()
        names = ["jimeng-2026-11-19-7675-轻驰.mp3", "night-drive-loop_v2.wav",
                 "sunrise_groove_128.mp3", "ambient_test_01.flac"]
        for i, nm in enumerate(names, 1):
            iid = app.tree.insert("", "end", values=(str(i), nm, "完成" if i < 3 else "待处理",
                                                     "✅ 可直接用" if i == 1 else ("⚠️ 需处理 2 项" if i == 2 else "—")))
            app.items.append((iid, r"C:\fake\%s" % nm))
            app.iid_path[iid] = r"C:\fake\%s" % nm
        app._update_mode()
        t = np.linspace(0, 128, 900)
        e = np.clip(0.45 + 0.35 * np.sin(t / 6.0) + 0.2 * np.sin(t * 1.7) +
                    0.08 * np.random.RandomState(3).rand(900), 0.02, 1.0)
        r = engine.Result(ok=True, message="导出完成", source=r"C:\fake\%s" % names[0],
                          src_dur=128.0, bpm=120.0, raw_bpm=119.63, clarity=3.4,
                          snapped=True, snap_ratio=1.003, window=(31.5, 91.5),
                          verdict="✅ 可直接用", issues=[], seam_ratio=1.02, val_jump=0.0004,
                          longest=2, dip_start=40.0, beat=0.5, loop_mode="preroll",
                          preroll=0.5, curve=(t, e))
        app.results[r.source] = (r, None)
        app.last_result = r
        app._set_out(app._format(r))
        app._set_hud(r)
        app._draw_curve(r)
        app.pbar["value"] = 100
        app.status.configure(text="导出完成")
        if len(sys.argv) >= 4:
            app.geometry(sys.argv[3])
        if len(sys.argv) >= 5 and sys.argv[4] == "help":
            app.after(300, app._help)
        if len(sys.argv) >= 3:
            app.after(1200, lambda: _capture(app, sys.argv[2]))
        app.mainloop()
        return

    try:
        from ctypes import windll
        windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    app = App()
    app.mainloop()


def _capture(app, path):
    """把窗口截成 BMP（开发期界面检查用）：先置顶，再从屏幕抓取实际像素。"""
    try:
        import ctypes
        import struct
        from ctypes import c_long, c_ulong, windll
        try:
            wins = [app] + [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)]
            for w in wins:
                w.attributes("-topmost", True)
                w.lift()
            app.focus_force()
        except Exception:
            pass
        app.update()
        w, h = app.winfo_width(), app.winfo_height()
        x, y = app.winfo_rootx(), app.winfo_rooty()
        hdc = windll.user32.GetDC(0)
        mdc = windll.gdi32.CreateCompatibleDC(hdc)
        bmp = windll.gdi32.CreateCompatibleBitmap(hdc, w, h)
        windll.gdi32.SelectObject(mdc, bmp)
        windll.gdi32.BitBlt(mdc, 0, 0, w, h, hdc, x, y, 0x00CC0020)

        class BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [("biSize", c_ulong), ("biWidth", c_long), ("biHeight", c_long),
                        ("biPlanes", ctypes.c_ushort), ("biBitCount", ctypes.c_ushort),
                        ("biCompression", c_ulong), ("biSizeImage", c_ulong),
                        ("biXPelsPerMeter", c_long), ("biYPelsPerMeter", c_long),
                        ("biClrUsed", c_ulong), ("biClrImportant", c_ulong)]
        bi = BITMAPINFOHEADER()
        bi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bi.biWidth, bi.biHeight = w, -h
        bi.biPlanes, bi.biBitCount, bi.biCompression = 1, 32, 0
        buf = ctypes.create_string_buffer(w * h * 4)
        windll.gdi32.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bi), 0)
        with open(path, "wb") as f:
            f.write(struct.pack("<2sIHHI", b"BM", 14 + 40 + w * h * 4, 0, 0, 54))
            f.write(bytes(bi))
            f.write(buf.raw)
        windll.gdi32.DeleteObject(bmp)
        windll.gdi32.DeleteDC(mdc)
        windll.user32.ReleaseDC(0, hdc)
    except Exception as exc:
        with open(path + ".err.txt", "w", encoding="utf-8") as f:
            f.write(str(exc))
    app._anim_on = False
    app.destroy()


if __name__ == "__main__":
    main()
