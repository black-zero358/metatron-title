# Boss 名称动效 · 逐帧复现

Git 仓库和源码包不含 `output/` 和 `viewer/Pair.mp4`。仅渲染字效可直接使用下文命令。要使用播放器，请先复制对应的成片，或按 [1080p 对照流程](docs/checks.md#重新运行) 和 [4K 输出说明](docs/uhd.md) 生成。

双击 [index.html](index.html) 在本地查看。默认停在 F135，按空格从开头播放。开头包含短暂强闪，可以先用方向键逐帧看。

**3840 × 2160 或 1920 × 1080，60 fps，312 帧，5.20 秒，无音频。** 原片范围为 01:49.800 至 01:55.000，结束点不包含在内。全部帧号从零开始。F000 对应原片 01:50.000、第 6600 帧，也是导出文件中索引为 12 的画面。导出第一帧为 F-12，最后一帧为 F299。

## 4K 输出

[透明标题 MOV](output/4K/BossTitle.mov) · [透明 PNG 序列](output/4K/BossTitle-frames.zip) · [深蓝底预览](output/4K/Isolated.mp4) · [透明定格](output/4K/Title.png) · [锐度对比](output/4K/Sharpness.png) · [十组关键帧](output/4K/Keyframes.png)

在播放器中切换 **1080p 字效** 和 **4K 字效**，会保留当前帧号、倍率和放大位置。使用 2× 或 4× 放大笔画，拖动画面平移，双击还原。下方「素材」可以独立切换下载分辨率。原片和带原片的对照视图保持 1080p。

在项目根目录运行 `uv run render.py --4k`，默认写入 `output/4K/Custom.mov`。先用 `--frame 135` 检查定格再渲染整段，可以节省时间。

- 在 NVIDIA 电脑上用 `uv run --extra cuda render.py --4k --preview output/4K/Custom.mp4`，一次绘制同时导出透明 MOV 和预览 MP4。已安装 CUDA 可选依赖时，普通 `uv run render.py` 也会自动使用。
- MP4 优先用 NVENC 编码，透明 MOV 始终使用无损 QTRLE。需要复现原 CPU 画面时加 `--device cpu`。详见 [加速设置与实测](docs/performance.md)。
- `--4k` 等同于 `--resolution 4k`。不指定分辨率时保持 1080p。
- `--sharpness` 接受 0 到 2 的小数。4K 默认 1，1080p 默认 0。调低可让轮廓更柔和，调高可增强笔画边界。推荐先用 1 查看光晕和字身的分界。
- 两种分辨率共用帧号。4K 直接按输出尺寸计算字形和特效，重新绘制默认小字，原片未提供的细节属于重建。详见 [4K 输出与验证](docs/uhd.md)。

## 对照原片

- [上下对照](output/Compare.mp4) 同帧显示原片在上、复现在下，两边各取原画面第 390 至 929 行。看 F013 至 F045，尤其留意 F040 → F041、F044 → F045 的跳变。
- 播放器的「拉帘对照」左侧是原片，右侧是复现。两幅画面来自同一视频帧，拖动分界线查看差异。可放大 2 倍或 4 倍，放大后拖动画面平移。
- [纯字效](output/Isolated.mp4) 显示主标题层在深蓝底上的效果。[完整合成](output/Preview.mp4) 显示三层叠回估算背景的效果。[定格对照](output/Still.png) 和 [透明定格](output/Title.png) 取自 F135。
- 按 **← / →** 逐帧移动，按住 **Shift** 一次移动十帧。输入相对帧号并回车也能定位。**Home / End** 到首尾，**F** 切换全屏。支持 0.1、0.25、0.5 和 1 倍速。

## 在剪辑软件里使用

通常只需要 [4K 透明标题](output/4K/BossTitle.mov) 或 [1080p 透明标题](output/BossTitle.mov)。如要还原完整排版，把三个文件起点对齐，按下表从上到下放置。在 60 fps 时间线上使用原速，透明通道选择 **Straight / 直通 / 非预乘**，混合模式选择正常。

| 4K | 1080p | 内容 | 有非零透明度的帧 |
| --- | --- | --- | --- |
| [Caption.mov](output/4K/Caption.mov) | [Caption.mov](output/Caption.mov) | 最下方单独出现的双行小字 | F-02 至 F250 |
| [BossTitle.mov](output/4K/BossTitle.mov) | [BossTitle.mov](output/BossTitle.mov) | 星芒、主名称、水平光线和线下副标题 | F004 至 F291 |
| [Shade.mov](output/4K/Shade.mov) | [Shade.mov](output/Shade.mov) | 可选的蓝紫色暗底，适合明亮背景 | F033 至 F290 |
| 自己的素材 | 自己的素材 | 原始背景画面 | 自定 |

每组的三个 MOV 都采用 QuickTime Animation（QTRLE）无损编码，8 位 ARGB。部分普通播放器会把透明区域显示为黑色。也可解压主标题透明 PNG 序列 [4K](output/4K/BossTitle-frames.zip) 或 [1080p](output/BossTitle-frames.zip)，选择 06588.png 作为序列第一帧，以 60 fps 导入。包括开头和结尾的全透明帧，共 312 张。

## 改字或输出指定帧

在项目根目录运行。Python 和依赖由 uv 管理，导出视频另需 PATH 中的 FFmpeg。默认渲染只读代码和 assets，脱离原片也能运行，无需显卡、训练环境或网页服务。

```powershell
uv sync --locked --extra cuda  # 仅 CPU 环境可省略 --extra cuda
uv run render.py --4k --frame 135 --sharpness 1 -o output/4K/Check.png
uv run render.py --4k --title "寒霜之主" --subtitle "永恒的守望者" --sharpness 1.3 -o output/4K/Custom.mov
uv run render.py --4k --start 40 --end 46 --png-dir output/4K/frames
uv run render.py --title "寒霜之主" --subtitle "永恒的守望者" -o output/Custom.mov
uv run render.py --frame 41 -o output/F041.png
uv run render.py --start 13 --end 46 --png-dir output/frames
uv run render.py --layer all -o output/All.mov
uv run render.py --help
```

- `--start` 包含起始帧，`--end` 不包含结束帧。序列名用原片帧号，如 F041 为 `06641.png`。单帧和 PNG 序列无需 FFmpeg。
- `--layer` 可以选 `title`（默认）、`caption`、`shade`、`both`（主标题与底部小字）、`all`（三层合并）。输出名改为 .mp4 会加上深蓝背景。
- `--no-lights`、`--no-burst`、`--no-line`、`--no-subtitle` 分别关闭散布星芒、大范围闪光、分隔线及中央星、线下副标题。
- 原名称使用重绘的字形和字距。[白色矢量字形](assets/title.svg) 可在深色底上查看。自定义文字优先复用已有字形，缺字时调用本机字体。可用 `--font "C:/Windows/Fonts/msyhbd.ttc"` 指定主标题字体。
- `--analytic` 可切换为公式计算的折射、边缘和闪光，便于研究或改字。复刻原效果请保留默认拟合模式。

## 复现范围

原片只有合成画面。程序按原片帧号逐帧绘制，主字形、彩色折射、瞬时曝光、星芒和退场遮罩都可以独立计算。部分光学参数由原片拟合，默认小字在 1080p 使用两张实测蒙版，在 4K 使用为这段标题重绘的字形轮廓。强光下的颜色和透明度、极细的碎片边缘、被字挡住的背景均有估计误差。帧号对齐不表示成片与原片像素完全相同。

[逐帧参数表](docs/frames.csv) · [实现与时间线](docs/method.md) · [如何复核](docs/checks.md) · [逐帧差异记录](docs/validation.csv) · [验证汇总](docs/validation.json)

源码压缩包仅包含程序、资源、文档和播放器代码。若只解压源码包，先用上面的命令导出字效。需要带原片对照的本地播放器时，按复核说明生成对应的视频文件。
