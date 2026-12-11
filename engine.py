# -*- coding: utf-8 -*-
"""LoopCut 核心引擎 v1.2.1

纯 Python 实现，不依赖外部 ffmpeg：
  - miniaudio 内存解码（mp3 / wav / flac / ogg，支持中文路径）
  - 自相关 + 抛物线插值估 BPM
  - OLA 变速不变调，把非整数 BPM 校正到最近的 4 的倍数
  - 择优 60 秒窗口、预卷式无缝循环、适用性预检
"""
from __future__ import annotations

import io
import os
import wave
from dataclasses import dataclass, field

import numpy as np

SR = 44100
CH = 2
VERSION = "1.3.7"

# 户外立屏版模板的 27 个切点（120 BPM / 0.5 秒拍线）
TEMPLATE_CUTS = [1.0, 2.0] + [float(x) for x in range(4, 52, 2)] + [54.0]


# ---------------------------------------------------------------- 解码

def _resample(a: np.ndarray, src: int, dst: int) -> np.ndarray:
    n = int(len(a) * dst / src)
    idx = np.linspace(0, len(a) - 1, n)
    out = np.empty((n, 2), np.float32)
    for c in range(2):
        out[:, c] = np.interp(idx, np.arange(len(a)), a[:, c])
    return out


def decode_audio(path: str):
    """解码为 float32 立体声 (n, 2) @ 44100Hz。"""
    raw = open(path, "rb").read()  # 内存解码，绕开中文路径编码问题
    try:
        import miniaudio
        s = miniaudio.decode(
            raw,
            output_format=miniaudio.SampleFormat.FLOAT32,
            nchannels=CH,
            sample_rate=SR,
        )
        a = np.asarray(s.samples, dtype=np.float32).reshape(-1, CH)
        return a, SR
    except Exception as exc:
        # 标准库 WAV 回退（miniaudio 不可用时仍可处理 WAV）
        if raw[:4] != b"RIFF":
            raise RuntimeError("音频解码组件不可用（%s）；请安装完整版 LoopCut" % exc)
        w = wave.open(io.BytesIO(raw), "rb")
        sw, ch, rate, n = w.getsampwidth(), w.getnchannels(), w.getframerate(), w.getnframes()
        buf = w.readframes(n)
        w.close()
        if sw == 2:
            a = np.frombuffer(buf, dtype="<i2").astype(np.float32) / 32768.0
        elif sw == 4:
            a = np.frombuffer(buf, dtype="<i4").astype(np.float32) / 2147483648.0
        else:
            raise ValueError("不支持的 WAV 位深，请安装 miniaudio 后重试")
        a = a.reshape(-1, ch)
        if ch == 1:
            a = np.repeat(a, 2, axis=1)
        elif ch > 2:
            a = a[:, :2]
        if rate != SR:
            a = _resample(a, rate, SR)
        return a, SR


# ---------------------------------------------------------------- 分析

def rms_env(mono: np.ndarray, hop: float = 0.01, win: float = 0.03):
    h, w = int(SR * hop), int(SR * win)
    e = np.array(
        [np.sqrt(np.mean(mono[i:i + w] ** 2)) for i in range(0, len(mono) - w, h)],
        dtype=np.float64,
    )
    return np.arange(len(e)) * hop, e


def estimate_bpm(e: np.ndarray, hop: float = 0.01):
    """自相关整数峰位估 BPM。返回 (bpm, 节拍清晰度)。

    实测：抛物线插值在尖锐峰上反而引入 ±0.5 BPM 偏差（120.00 会读成 120.51），
    整数 lag 对规整节奏更稳定，故不采用插值。
    """
    x = np.concatenate([e - e.mean(), np.zeros(len(e))])
    f = np.fft.rfft(x)
    ac = np.fft.irfft(f * np.conj(f))[:len(e)]
    lo, hi = int(0.30 / hop), int(0.80 / hop)
    if hi >= len(ac):
        return 120.0, 0.0
    lag = max(range(lo, hi), key=lambda k: ac[k])
    bpm = 60.0 / (lag * hop)
    while bpm < 90:
        bpm *= 2
    while bpm > 160:
        bpm /= 2
    clarity = ac[lag] / (np.mean(ac[lo:hi]) + 1e-9)
    return float(bpm), float(clarity)


def low_env(mono: np.ndarray, hop: float = 0.01, win: int = 2048):
    fr = np.fft.rfftfreq(win, 1 / SR)
    mask = fr < 160
    h = int(SR * hop)
    out = []
    for i in range(0, len(mono) - win, h):
        s = np.abs(np.fft.rfft(mono[i:i + win] * np.hanning(win)))
        out.append(s[mask].sum())
    return np.arange(len(out)) * hop, np.array(out)


def kick_times(mono: np.ndarray) -> np.ndarray:
    lt, le = low_env(mono)
    le = le / (le.max() + 1e-9)
    ls = np.convolve(le, np.ones(5) / 5, mode="same")
    d = np.maximum(np.diff(ls, prepend=ls[0]), 0)
    out, last = [], -9.0
    for i in range(2, len(d) - 2):
        if d[i] > d[i - 1] and d[i] >= d[i + 1] and d[i] > 0.03 and lt[i] - last > 0.28:
            out.append(float(lt[i]))
            last = lt[i]
    return np.array(out)


def per_second(t, e, start: float, length: float):
    vals = []
    for s in range(int(length)):
        m = (t >= start + s) & (t < start + s + 1)
        vals.append(e[m].mean() if m.any() else 0.0)
    return np.array(vals)


def score_window(t, e, kicks, start: float, length: float):
    per = per_second(t, e, start, length)
    if per.sum() <= 0:
        return -1e9, per
    mean, head, tail, tail5 = per.mean(), per[:2].mean(), per[-2:].mean(), per[-5:].mean()
    score = mean * 3.0
    score -= per.std() * 1.5
    score -= max(0.0, mean - head) * 2.0
    score -= max(0.0, mean - tail) * 3.0
    score -= max(0.0, mean * 0.8 - tail5) * 5.0
    low = per < mean * 0.45
    run = worst = 0
    for v in low:
        run = run + 1 if v else 0
        worst = max(worst, run)
    score -= worst * 0.35
    if len(kicks):
        d = np.min(np.abs(kicks - start))
        score += max(0.0, 0.5 - d) * 1.0
    if len(per) >= 26 and per[22:24].mean() < mean * 0.6 and per[24:26].mean() > mean * 0.9:
        score += 2.0
    return float(score), per


def longest_dip(per: np.ndarray):
    mask = per < per.max() * 0.40
    run, best, start, cur = 0, 0, -1, 0
    for i, v in enumerate(mask):
        if v:
            if run == 0:
                cur = i
            run += 1
            if run > best:
                best, start = run, cur
        else:
            run = 0
    return best, float(start)


# ---------------------------------------------------------------- BPM 校正

def snap_target(bpm: float) -> int:
    return int(4 * round(bpm / 4))


def _ola_mono(x: np.ndarray, ratio: float, F: int = 2048) -> np.ndarray:
    """Overlap-Add 变速不变调。ratio>1 加速（时长变短）。"""
    Ha = F // 4
    # 输出/输入时长 = Hs/Ha = 1/ratio，所以合成步进必须是 Ha/ratio
    Hs = max(1, int(round(Ha / ratio)))
    out_len = int(len(x) / ratio)
    out = np.zeros(out_len, np.float32)
    norm = np.zeros(out_len, np.float32)
    win = np.hanning(F).astype(np.float32)
    pos_in = pos_out = 0
    while pos_out + F <= out_len and pos_in + F <= len(x):
        out[pos_out:pos_out + F] += x[pos_in:pos_in + F] * win
        norm[pos_out:pos_out + F] += win
        pos_in += Ha
        pos_out += Hs
    nz = norm > 1e-6
    out[nz] /= norm[nz]
    out[~nz] = 0
    return out


def ola_stretch(a: np.ndarray, ratio: float) -> np.ndarray:
    """立体声 OLA，附带温和的音量补偿。"""
    src_rms = float(np.sqrt(np.mean(a.mean(axis=1) ** 2)))
    n = int(len(a) / ratio)
    out = np.empty((n, 2), np.float32)
    for c in range(2):
        out[:, c] = _ola_mono(a[:, c], ratio)
    dst_rms = float(np.sqrt(np.mean(out.mean(axis=1) ** 2)))
    if dst_rms > 1e-6:
        gain = float(np.clip(src_rms / dst_rms, 0.9, 1.12))
        out = np.clip(out * gain, -1.0, 1.0)
    return out


# ---------------------------------------------------------------- 循环

def make_loop(a: np.ndarray, start: float, length: float,
              preroll: float = 0.5, mode: str = "preroll",
              gain: float = 1.0) -> np.ndarray:
    i0, n, K = int(start * SR), int(length * SR), int(preroll * SR)
    body = a[i0:i0 + n].copy()
    w = np.linspace(0.0, 1.0, K).reshape(-1, 1)
    fo, fi = np.sqrt(1.0 - w), np.sqrt(w)
    if mode == "preroll" and i0 >= K:
        pre = np.clip(a[i0 - K:i0].copy() * gain, -1.0, 1.0)
        body[-K:] = body[-K:] * fo + pre * fi
    else:
        head = body[:K].copy()
        body[-K:] = body[-K:] * fo + head * fi
    return body


def seam_metrics(x: np.ndarray):
    m = x.mean(axis=1)
    h = int(0.5 * SR)
    val = abs(m[0] - m[-1])
    slope = abs((m[1] - m[0]) - (m[-1] - m[-2]))
    hr = float(np.sqrt(np.mean(m[:h] ** 2)))
    tr = float(np.sqrt(np.mean(m[-h:] ** 2)))
    return float(val), float(slope), hr, tr / (hr + 1e-9)


def quantize_cuts(bpm: float, length: float):
    beat = 60.0 / bpm
    out = []
    for t in TEMPLATE_CUTS:
        q = round(round(t / beat) * beat, 3)
        if 0 < q < length:
            out.append(q)
    return sorted(set(out)), beat


def preflight(dur, bpm, clarity, start, best_per, seam_ratio, longest, length):
    bar = 4.0 * 60.0 / bpm
    beats = length / (60.0 / bpm)
    bars = length / bar
    fatal, warn = [], []
    near = round(beats)
    off = abs(beats - near)
    if off > 0.6:
        fatal.append("实测 BPM %.2f 非整数 → 循环点不在拍线上，节奏会错位" % bpm)
    elif off > 0.02:
        warn.append("实测 BPM %.2f 接近整数 %d（差 %.2f），可能是测量误差；建议开启 BPM 校正" %
                    (bpm, near, off))
    elif abs(bars - round(bars)) > 0.02:
        warn.append("%.0f 秒 = %.2f 小节，循环点不在小节强拍（乐句可能没回到句首）" % (length, bars))
    if clarity < 2.0:
        fatal.append("节拍清晰度 %.2f 偏低：自由节奏／变速／纯氛围曲，拍线不可靠" % clarity)
    if dur < length + 30:
        warn.append("源曲仅 %.1f 秒，选窗口余量不足，难避开低谷与淡出" % dur)
    if start < 1.0:
        warn.append("窗口起点 %.2fs 太靠前，预卷空间不足" % start)
    t3 = best_per[-3:].mean() / (best_per.mean() + 1e-9)
    if t3 < 0.6:
        warn.append("窗口末尾 3 秒能量偏低（均值的 %.2f 倍），可能含淡出" % t3)
    if seam_ratio < 0.7:
        warn.append("循环点能量比 %.2f，建议在最后 1 秒做音量渐入" % seam_ratio)
    elif seam_ratio > 1.3:
        warn.append("循环点能量比 %.2f（末尾偏响），建议在最后 1 秒做音量渐出" % seam_ratio)
    if longest >= 5:
        warn.append("窗口内有 %d 秒连续低谷，会打断持续推进感" % longest)
    if fatal:
        verdict = "❌ 不建议直接用：需换曲或重新生成"
    elif len(warn) >= 2:
        verdict = "⚠️ 可用，但需人工处理 %d 项" % len(warn)
    elif warn:
        verdict = "✅ 基本可用，留意 1 项"
    else:
        verdict = "✅ 可直接用"
    return verdict, fatal + warn, beats, bars, bar


# ---------------------------------------------------------------- 输出

def write_wav(path: str, x: np.ndarray):
    pcm = (np.clip(x, -1.0, 1.0) * 32767.0).astype("<i2")
    w = wave.open(path, "wb")
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(pcm.tobytes())
    w.close()


@dataclass
class Options:
    length: float = 60.0
    auto_snap: bool = True
    target_bpm: float = 0.0
    loop_mode: str = "preroll"
    preroll: float = 0.5
    outdir: str = ""
    make_mp3: bool = True
    dry_run: bool = False


@dataclass
class Result:
    ok: bool = False
    message: str = ""
    source: str = ""
    src_dur: float = 0.0
    bpm: float = 0.0
    raw_bpm: float = 0.0
    clarity: float = 0.0
    snapped: bool = False
    snap_ratio: float = 1.0
    window: tuple = (0.0, 0.0)
    verdict: str = ""
    issues: list = field(default_factory=list)
    seam_ratio: float = 0.0
    val_jump: float = 0.0
    longest: int = 0
    dip_start: float = 0.0
    cuts: list = field(default_factory=list)
    beat: float = 0.5
    loop_mode: str = "preroll"
    preroll: float = 0.5
    pre_gain: float = 1.0
    wav_path: str = ""
    mp3_path: str = ""
    report_path: str = ""
    curve: tuple = (np.array([]), np.array([]))


def process(path: str, opt: Options, progress=None) -> Result:
    """完整流程：解码 → 可选 BPM 校正 → 择优窗口 → 循环 → 导出。"""
    def tick(msg, pct):
        if progress:
            progress(msg, pct)

    r = Result(source=path)
    tick("正在解码音频…", 5)
    a, _ = decode_audio(path)
    r.src_dur = len(a) / SR
    if r.src_dur < opt.length + 1:
        r.message = "音频不足 %.0f 秒，无法裁出有选择余地的窗口" % (opt.length + 1)
        return r

    mono = a.mean(axis=1)
    t, e_raw = rms_env(mono)
    e = e_raw / (e_raw.max() + 1e-9)
    r.raw_bpm, r.clarity = estimate_bpm(e)
    kicks = kick_times(mono)
    r.bpm = r.raw_bpm

    # BPM 校正：拉到最近的 4 的倍数（用户可指定目标）
    if opt.auto_snap:
        target = float(opt.target_bpm) if opt.target_bpm else float(snap_target(r.raw_bpm))
        ratio = target / r.raw_bpm
        if abs(ratio - 1.0) > 0.0002 and abs(ratio - 1.0) <= 0.06:
            tick("正在校正 BPM：%.2f → %d（%+.2f%%）…" % (r.raw_bpm, target, (ratio - 1) * 100), 15)
            a = ola_stretch(a, ratio)
            r.snapped, r.snap_ratio, r.bpm = True, ratio, target
            mono = a.mean(axis=1)
            t, e_raw = rms_env(mono)
            e = e_raw / (e_raw.max() + 1e-9)
            _, r.clarity = estimate_bpm(e)
            kicks = kick_times(mono)

    tick("正在扫描最佳窗口…", 40)
    beat = 60.0 / r.bpm
    step = max(0.25, beat / 2)
    starts = np.arange(0.0, len(a) / SR - opt.length, step)
    scored = []
    for s in starts:
        sc, _ = score_window(t, e, kicks, float(s), opt.length)
        scored.append((sc, float(s)))
    scored.sort(key=lambda z: -z[0])
    top = scored[:3]
    best = round(round(scored[0][1] / beat) * beat, 3)
    best = min(max(best, 0.0), len(a) / SR - opt.length)
    r.window = (best, best + opt.length)
    best_per = per_second(t, e, best, opt.length)
    r.longest, r.dip_start = longest_dip(best_per)

    tick("正在生成无缝循环…", 70)
    # 扫描候选预卷增益，按「能量匹配 + 波形连续」综合打分取最优（比迭代收敛可靠）
    gains = (0.7, 0.85, 1.0, 1.15, 1.3, 1.5) if opt.loop_mode == "preroll" else (1.0,)
    cands = []
    for g in gains:
        trial = make_loop(a, best, opt.length, opt.preroll, opt.loop_mode, g)
        v, _, _, s = seam_metrics(trial)
        score = abs(np.log(max(s, 1e-6))) + v * 20.0
        cands.append((score, g, trial, v, s))
    cands.sort(key=lambda z: z[0])
    _, gain, clip, r.val_jump, r.seam_ratio = cands[0]
    r.pre_gain = gain
    r.loop_mode, r.preroll = opt.loop_mode, opt.preroll
    r.cuts, r.beat = quantize_cuts(r.bpm, opt.length)
    r.verdict, r.issues, n_beats, n_bars, bar_len = preflight(
        r.src_dur, r.bpm, r.clarity, best, best_per, r.seam_ratio, r.longest, opt.length
    )
    r.curve = (t[::20], e[::20])

    if opt.dry_run:
        r.ok = True
        r.message = "分析完成（未导出）"
        tick("分析完成", 100)
        return r

    tick("正在导出文件…", 85)
    outdir = opt.outdir or os.path.dirname(os.path.abspath(path))
    os.makedirs(outdir, exist_ok=True)
    base = os.path.splitext(os.path.basename(path))[0]
    safe = ("%ds" % int(opt.length)) if float(opt.length).is_integer() else ("%gs" % opt.length)
    r.wav_path = os.path.join(outdir, "%s_LoopCut_%s.wav" % (base, safe))
    write_wav(r.wav_path, clip)

    if opt.make_mp3:
        try:
            import shutil
            import subprocess
            exe = shutil.which("ffmpeg")
            if exe:
                r.mp3_path = os.path.splitext(r.wav_path)[0] + ".mp3"
                subprocess.run([exe, "-y", "-v", "error", "-i", r.wav_path,
                                "-b:a", "256k", r.mp3_path], check=True, timeout=120)
        except Exception:
            r.mp3_path = ""

    # 报告
    r.report_path = os.path.splitext(r.wav_path)[0] + "_报告.md"
    lines = [
        "# LoopCut 循环裁切报告", "",
        "- 源文件：`%s`" % path,
        "- 源时长：%.3f 秒 | %d Hz | 立体声" % (r.src_dur, SR),
        "- 原始实测 BPM：**%.2f** | 节拍清晰度 %.2f" % (r.raw_bpm, r.clarity),
    ]
    if r.snapped:
        lines.append("- BPM 校正：**%.2f → %d**（OLA 变速不变调，比 %.5f）" %
                     (r.raw_bpm, int(r.bpm), r.snap_ratio))
    lines += [
        "- 有效 BPM：**%.2f** | 拍长 %.4f 秒 | 1 小节 %.3f 秒" % (r.bpm, r.beat, bar_len),
        "- 采用窗口：**%.3f — %.3f 秒**" % r.window,
        "- 循环方式：%s，预卷 %.2f 秒，预卷增益 %.2f" %
        ("预卷式（波形最干净）" if opt.loop_mode == "preroll" else "普通 crossfade", opt.preroll, r.pre_gain),
        "- 循环接缝：值跳变 %.6f | 首/末 0.5 秒能量比 %.2f" % (r.val_jump, r.seam_ratio),
        "- 输出：`%s`（%.3f 秒）" % (r.wav_path, opt.length),
        "", "## 适用性判定", "", "**%s**" % r.verdict, "",
        "- 拍位：%.0f 秒 = %.2f 拍 / %.3f 小节" % (opt.length, n_beats, n_bars),
    ]
    for x in r.issues:
        lines.append("- %s" % x)
    lines += [
        "", "## M01—M27 剪辑 Marker（按实测 BPM 量化）", "",
        "| Marker | 时间 | 拍号 |", "|---|---:|---:|",
    ]
    for i, c in enumerate(r.cuts, 1):
        lines.append("| M%02d | %.3f | %d |" % (i, c, round(c / r.beat)))
    lines += [
        "", "## 提醒", "",
        "- 判定为 ❌ 时文件仍会输出，但不要直接交付。",
        "- 循环接缝若有落差，在剪辑软件里对最后 1 秒做音量渐入。",
        "- 素材权属由生成端决定；裁切、变速、crossfade 均为后期处理，不改变权属。",
        "- 生成记录、seed、订阅凭证与平台当日条款截图仍需留存。",
        "", "— LoopCut v%s" % VERSION, "",
    ]
    with open(r.report_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    r.ok = True
    r.message = "导出完成"
    tick("完成", 100)
    return r
