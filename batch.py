# -*- coding: utf-8 -*-
"""LoopCut 批量处理工具模块 v1.2.1

自 v1.1.0 起，批量处理已整合进主窗口 ① 源文件区，不再有独立批量窗口。
本模块只保留两个纯函数：音频扫描与汇总报告生成，供 app.py 调用。
"""
from __future__ import annotations

import os
import time

import engine

AUDIO_EXT = (".mp3", ".wav", ".flac", ".ogg", ".m4a")


def scan_audio(folder: str, recursive: bool = True):
    """返回排序去重后的音频文件绝对路径列表。"""
    found = []
    if recursive:
        for root, _dirs, files in os.walk(folder):
            for name in files:
                if os.path.splitext(name)[1].lower() in AUDIO_EXT:
                    found.append(os.path.join(root, name))
    else:
        for name in os.listdir(folder):
            p = os.path.join(folder, name)
            if os.path.isfile(p) and os.path.splitext(name)[1].lower() in AUDIO_EXT:
                found.append(p)
    return sorted(set(os.path.abspath(p) for p in found), key=lambda p: p.lower())


def is_audio(path: str) -> bool:
    return os.path.splitext(path)[1].lower() in AUDIO_EXT


def write_report(results, opt, outdir: str, folder: str, dry: bool = False):
    """生成批量汇总报告。

    results: [(path, engine.Result|None, error_str|None), ...] 按处理顺序
    dry=True 时（分析预览）不写文件，直接返回空字符串。
    """
    if dry:
        return ""
    outdir = outdir or folder or os.getcwd()
    try:
        os.makedirs(outdir, exist_ok=True)
    except Exception:
        outdir = os.getcwd()
    path = os.path.join(outdir, "LoopCut_批量报告_%s.md" % time.strftime("%Y%m%d_%H%M%S"))
    ok = [x for x in results if x[1] and x[1].ok]
    fail = [x for x in results if not x[1] or not x[1].ok]
    tally = {"✅": 0, "⚠": 0, "❌": 0}
    for _p, r, _e in ok:
        v = r.verdict
        tally["✅" if v.startswith("✅") else ("⚠" if v.startswith("⚠") else "❌")] += 1
    lines = [
        "# LoopCut 批量处理报告", "",
        "- 生成时间：%s" % time.strftime("%Y-%m-%d %H:%M:%S"),
        "- 参数：目标 %.0f 秒 | BPM 校正 %s%s | 循环 %s | 预卷 %.2f 秒 | mp3 预览 %s" %
        (opt.length, "开" if opt.auto_snap else "关",
         ("（目标 %d）" % int(opt.target_bpm)) if opt.target_bpm else "（自动）",
         "预卷式" if opt.loop_mode == "preroll" else "普通 crossfade",
         opt.preroll, "开" if opt.make_mp3 else "关"),
        "- 输出目录：`%s`%s" % (outdir, "（未指定统一目录，各首输出到源文件所在目录）" if not opt.outdir else ""),
        "- 文件总数：%d | 成功：%d | 失败：%d" % (len(results), len(ok), len(fail)),
        "- 判定分布：✅ %d / ⚠️ %d / ❌ %d" % (tally["✅"], tally["⚠"], tally["❌"]),
        "", "## 逐首结果", "",
        "| # | 文件 | 原始 BPM | 有效 BPM | 校正 | 窗口 | 接缝比 | 判定 | 输出 |",
        "|---:|---|---:|---:|---|---|---:|---|---|",
    ]
    for i, (p, r, err) in enumerate(results, 1):
        if r and r.ok:
            lines.append("| %d | %s | %.2f | %.2f | %s | %.1f—%.1f | %.2f | %s | %s |" %
                         (i, os.path.basename(p), r.raw_bpm, r.bpm,
                          "是" if r.snapped else "否", r.window[0], r.window[1],
                          r.seam_ratio, r.verdict,
                          os.path.basename(r.wav_path) if r.wav_path else "（预览）"))
        else:
            lines.append("| %d | %s | — | — | — | — | — | ❌ 失败 | %s |" %
                         (i, os.path.basename(p),
                          (err or (r.message if r else "未知"))[:80]))
    lines += ["", "## 需人工处理的项", ""]
    any_issue = False
    for p, r, _e in ok:
        if r.issues:
            any_issue = True
            lines.append("- **%s**（%s）" % (os.path.basename(p), r.verdict))
            for x in r.issues:
                lines.append("  - %s" % x)
    if not any_issue:
        lines.append("- 无")
    lines += ["", "## 提醒", "",
              "- 判定为 ❌ 的文件仍会输出，但不要直接交付。",
              "- 素材权属由生成端决定；裁切、变速、crossfade 均为后期处理，不改变权属。",
              "- 请保留每首的生成记录、seed、订阅凭证与平台当日条款截图。",
              "", "— LoopCut v%s" % engine.VERSION, ""]
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        return path
    except Exception:
        return ""


def summary_text(results, opt, report: str, dry: bool, cancelled: bool, outdir: str):
    """批量结束后显示在主窗口 ⑤ 结果区的文本。"""
    ok = [x for x in results if x[1] and x[1].ok]
    fail = [x for x in results if not x[1] or not x[1].ok]
    tally = {"✅": 0, "⚠": 0, "❌": 0}
    for _p, r, _e in ok:
        v = r.verdict
        tally["✅" if v.startswith("✅") else ("⚠" if v.startswith("⚠") else "❌")] += 1
    head = "【批量%s】成功 %d 首 / 失败 %d 首" % ("预览" if dry else "导出", len(ok), len(fail))
    if cancelled:
        head += "（已取消，剩余未处理）"
    lines = [
        head,
        "判定分布：✅ %d   ⚠ %d   ❌ %d" % (tally["✅"], tally["⚠"], tally["❌"]),
        "参数：%.0f 秒 | BPM 校正 %s | %s | 预卷 %.2f 秒" %
        (opt.length, "开" if opt.auto_snap else "关",
         "预卷式" if opt.loop_mode == "preroll" else "普通 crossfade", opt.preroll),
        "输出目录：%s" % (outdir or "（各首源文件所在目录）"),
        "",
        "逐首结果",
    ]
    for i, (p, r, err) in enumerate(results, 1):
        if r and r.ok:
            lines.append("  %2d. %-28s BPM %.2f→%.2f  窗口 %.1f—%.1f  %s" %
                         (i, os.path.basename(p)[:28], r.raw_bpm, r.bpm,
                          r.window[0], r.window[1], r.verdict))
        else:
            lines.append("  %2d. %-28s ❌ 失败：%s" %
                         (i, os.path.basename(p)[:28], (err or (r.message if r else "未知"))[:50]))
    issues = [(p, r) for p, r, _e in ok if r.issues]
    lines += ["", "需人工处理的项：%s" % ("%d 首" % len(issues) if issues else "无")]
    for p, r in issues:
        lines.append("  · %s — %s" % (os.path.basename(p), "；".join(r.issues)))
    lines += ["", "汇总报告：%s" % (report if report else "（预览模式不写出文件）"),
              "", "提示：点左侧队列任意一首，可查看该首完整分析与能量曲线。"]
    return "\n".join(lines)
