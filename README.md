# LoopCut 循环裁切器

把任意长度的音乐裁成**可无缝循环的 60 秒**（或其他时长）片段的 Windows 桌面工具。
常用于需要「首尾相接、无限循环」的场景：户外立屏、商场大屏、展台背景音乐、短视频循环素材。

![LoopCut 界面](docs/preview.png)

## 它解决什么问题

AI 音乐生成工具（MiniMax Music、Suno 等）无法精确控制时长，输出通常是 2 分钟以上的长曲。
直接截前 60 秒，循环点会「咔」一下；手动做 crossfade 又容易有回声感。
LoopCut 自动完成：估 BPM → 择优窗口 → 可选变速校正 → 预卷式无缝循环 → 适用性体检。

| 能力 | 说明 |
|---|---|
| 精确时长 | 裁到指定秒数（默认 60.000 秒），样本级精确 |
| 无缝循环 | **预卷式**：把「开头之前的源曲片段」补到末尾，循环点两侧本来就是相邻样本，波形最干净；另提供普通 crossfade 模式 |
| BPM 校正 | 把非整数 BPM 用 OLA 变速不变调拉到最近的 4 的倍数，让切点落在拍线上 |
| 适用性体检 | 接缝值跳变、首尾能量比、最长静音、静音低谷等指标，给出 ✅ 可直接用 / ⚠️ 需人工处理 / ❌ 不建议 |
| 批量处理 | 拖一个文件夹进去，自动识别全部 mp3 / wav / flac / ogg / m4a，共用同一套参数逐首导出 |
| 完全离线 | 纯 Python 实现，不上传任何文件；不捆绑 ffmpeg（可选的 mp3 试听版才需要系统 ffmpeg） |

## 界面流程（7 步）

1. **源文件 · 输入队列** —— 添加文件 / 文件夹，队列 1 首为单曲模式，多首为批量模式
2. **参数** —— 目标时长、BPM 校正、目标 BPM、循环方式、预卷长度、输出目录、mp3 试听版
3. **分析预览**（手动点击）—— 只分析不写文件，先看结论
4. **指标概览** —— 原始 / 有效 BPM、拍长、采用窗口、接缝能量比
5. **能量曲线** —— 全曲能量包络，洋红带标出被选中的窗口
6. **分析结果** —— 完整分析文本与适用性判定
7. **开始处理**（手动点击）—— 导出 WAV（可选 mp3）与报告

## 运行

### 直接用发行版

从 [Releases](../../releases) 下载 `LoopCut_Setup_vX.Y.Z.exe`（中文安装包）或 `LoopCut.exe`（绿色单文件），双击即可。

### 从源码运行

需要 Python 3.9+（开发环境为 3.11）：

```bash
pip install numpy miniaudio
python app.py
```

可选依赖：`Pillow`（仅 `res/make_icon.py` 生成图标时需要）、系统 `ffmpeg`（仅导出 mp3 试听版时需要）。

## 打包

```bash
build.bat
```

脚本会准备虚拟环境、用 PyInstaller 打单文件 exe、再用 Inno Setup 6 编译安装包，产物在 `dist/`。
三处本机路径可用环境变量覆盖：

| 变量 | 含义 | 默认 |
|---|---|---|
| `LOOPCUT_PY` | Python 解释器 | `C:\Users\Administrator\.workbuddy\binaries\python\versions\3.11.9-full\python.exe` |
| `LOOPCUT_VENV` | 构建虚拟环境 | `%TEMP%\wb_loopbuild\venv` |
| `LOOPCUT_ISCC` | Inno Setup 编译器 | `C:\Users\Administrator\AppData\Local\Programs\Inno Setup 6\ISCC.exe` |

## 自检（隐藏入口）

| 命令 | 作用 |
|---|---|
| `python app.py --guitest` | 界面自检：布局、滚动条按需、无边框、图标、标题栏拖拽、自绘控件、步骤徽章对齐 |
| `python app.py --selftest <音频>` | 引擎链路自检，结果写入 `%TEMP%\loopcut_selftest.json` |
| `python app.py --batchtest <目录>` | 批量扫描与汇总报告自检 |
| `python app.py --demo <截图路径> [尺寸]` | 注入假数据并截图，用于界面检查 |

## 目录结构

```
app.py            图形界面（tkinter，无边框 + 赛博音乐视觉）
engine.py         核心引擎：解码、BPM、OLA 变速、窗口选择、预卷循环、预检、报告
batch.py          批量扫描与汇总报告
res/make_icon.py  程序化生成多尺寸应用图标 res/app.ico
res/check_icon.py 用 Win32 API 提取并校验图标
build.bat         一键打包（PyInstaller + Inno Setup）
installer.iss     Inno Setup 安装包脚本
docs/preview.png  界面预览
```

## 说明

- 工具只做后期处理，**音轨权属由生成端决定**。使用 AI 生成的素材时，请保留提示词、seed、订阅凭证与平台条款截图。
- 60 秒 = BPM 拍 = BPM/4 小节，所以只有整数 BPM 才落在拍线上；4 的倍数（120 / 128 / 100 / 140 …）才能回到小节强拍。

## 许可证

[MIT](LICENSE)
