# Boss 名称动效 · 逐帧复现

将自定义主标题和副标题渲染成透明动画，支持 1080p 和原生 4K。字形从彩色碎片中聚合，经过反相和闪光后定格，最后沿菱形网格消散。

![永恒超验统辖矩阵 · 全域监护者，中文换字示范定格](docs/media/hero.jpg)

**[打开在线动效编辑器](https://metatron-title.pages.dev/)** · [使用与部署说明](docs/web.md)

直接在浏览器里换字、调整布局、拖动时间轴。副标题、分隔线、光点、中心十字和入退场特效都能单独开关。可导出带背景的 MP4、透明 MOV、PNG 序列或当前帧。入场含短暂强闪，可以在「特效」里关闭「曝光闪光」。

**打开「导出作品 → 浏览器导出」即可换字、预览透明帧并导出。** 首选「自动」。面板会显示本次使用的文件或算法，无需安装 Python、FFmpeg 或启动本机服务。要直接观看中英文成片，点击画布上方的「发布样片」。

| 目标 | 操作 | 一致性 |
| --- | --- | --- |
| 获取 [Release](https://github.com/black-zero358/metatron-title/releases/tag/samples-v1) 原件 | 「自动」下选「Matrix 预设」，使用默认参数和完整范围。中文选「中文示范」 | 下载经过 SHA-256 分块校验的发布附件。中文示范仅有 1080p MP4 |
| 提取 Matrix 片段或透明帧 | 选择透明 MOV 片段、PNG 或序列 ZIP | 从发布母版提取 RGBA，保留透明通道。重新编码的文件字节可能不同 |
| 改字、改特效或强制重算 | 修改面板文字或开关，或选择「原版算法」 | 在浏览器运行项目 Python 拟合模型，Rust/WASM 加速计算并编码 QTRLE。字体、浮点和编码差异仍可能改变像素 |
| 本机与网页使用同一套算法导出自定义文件 | 网页选「原版算法」，本机用[离线命令](docs/web.md#使用网页的原版算法离线渲染) | 相同构建和参数下，可直接比较 MOV 和 PNG 的 SHA-256 |
| 更快地试排 | 「Rust 快速」使用近似光效。「网页快速」保留画布布局、配色和背景 | 两者均与发布成片有差异 |
| 与同机命令行对照 | 选「本机 Python」，按[说明配对](docs/web.md#本机-python) | 使用同一台机器的 `render.py`、字体和 FFmpeg |

画布用于实时编辑。要检查最终透明图层，使用导出面板里的「预览透明帧」。原版算法首次加载约 32 MB，整片可能需要数分钟，建议先检查 F017、F045、F135 和 F257。详见[一致性测试](docs/web.md#与发布附件对照)。

## 示范与对比

**[下载示范视频](https://github.com/black-zero358/metatron-title/releases/download/samples-v1/zh-Demo.mp4)** · **[下载同步对比](https://github.com/black-zero358/metatron-title/releases/download/samples-v1/zh-Compare.mp4)** · [全部素材](https://github.com/black-zero358/metatron-title/releases/tag/samples-v1)

两段中文示例均为 1080p、60 fps、5.20 秒，无音频。**开头有短暂强闪。** 对比视频上方是泛式版原片，下方是本项目渲染的深蓝底字效。

<details>
<summary>展开观看两段动图预览（20 fps，含强闪）</summary>

| 中文换字示范 | 原片与复现同步对比 |
| :---: | :---: |
| ![永恒超验统辖矩阵的入场、定格与退场](docs/media/demo.webp) | ![上方为泛式版原片，下方为渲染结果](docs/media/compare.webp) |
| [示范 MP4 · 2.6 MB](https://github.com/black-zero358/metatron-title/releases/download/samples-v1/zh-Demo.mp4) | [对比 MP4 · 9.1 MB](https://github.com/black-zero358/metatron-title/releases/download/samples-v1/zh-Compare.mp4) |

</details>

## 4K 输出

下列素材使用默认英文标题。剪辑时可直接下载透明 MOV，逐帧处理可选 PNG 序列。

| 用途 | 文件 |
| --- | --- |
| 透明图层 | [透明标题 MOV · 1.03 GB](https://github.com/black-zero358/metatron-title/releases/download/samples-v1/4K-BossTitle.mov) · [透明 PNG 序列 · 555 MB](https://github.com/black-zero358/metatron-title/releases/download/samples-v1/4K-BossTitle-frames.zip) |
| 观看效果 | [深蓝底预览 MP4 · 13.1 MB](https://github.com/black-zero358/metatron-title/releases/download/samples-v1/4K-Isolated.mp4) · [透明定格](docs/media/Title.png) |
| 查看细节 | [锐度对比](docs/media/Sharpness.png) · [十组关键帧](docs/media/Keyframes.png) |

在项目根目录运行 `uv run render.py --4k`，默认写入 `output/4K/Custom.mov`。先用 `--frame 135` 检查定格再渲染整段，可以节省时间。

- 在 NVIDIA 电脑上用 `uv run --extra cuda render.py --4k --preview output/4K/Custom.mp4`，一次绘制同时导出透明 MOV 和预览 MP4。已安装 CUDA 可选依赖时，普通 `uv run render.py` 也会自动使用。
- MP4 优先用 NVENC 编码，透明 MOV 始终使用无损 QTRLE。需要复现原 CPU 画面时加 `--device cpu`。详见 [加速设置与实测](docs/performance.md)。
- `--4k` 等同于 `--resolution 4k`。不指定分辨率时保持 1080p。
- `--sharpness` 接受 0 到 2 的小数。4K 默认 1，1080p 默认 0。调低可让轮廓更柔和，调高可增强笔画边界。推荐先用 1 查看光晕和字身的分界。
- 两种分辨率共用帧号。4K 直接按输出尺寸计算字形和特效，重新绘制默认小字，原片未提供的细节属于重建。详见 [4K 输出与验证](docs/uhd.md)。

## 对照原片

默认英文标题覆盖原片 01:49.800 至 01:55.000，结束点不包含在内。F000 对应原片 01:50.000（第 6600 帧），在导出文件中索引为 12。导出范围为 F-12 至 F299，共 312 帧。

- [上下对照 MP4](https://github.com/black-zero358/metatron-title/releases/download/samples-v1/1080p-Compare.mp4) 将原片放在上方、复现放在下方，各取第 390 至 929 行。可重点看 F040 → F041 的反相缩放和 F044 → F045 的曝光变化。
- [纯字效 MP4](https://github.com/black-zero358/metatron-title/releases/download/samples-v1/1080p-Isolated.mp4) 使用深蓝底。[完整合成 MP4](https://github.com/black-zero358/metatron-title/releases/download/samples-v1/1080p-Preview.mp4) 将三个图层叠回估算背景。另有 F135 的[定格对照](https://github.com/black-zero358/metatron-title/releases/download/samples-v1/1080p-Still.png)和[透明定格](https://github.com/black-zero358/metatron-title/releases/download/samples-v1/1080p-Title.png)。

### 本地逐帧播放

只看示范和对比，展开上方动图或下载 MP4 即可。要在本机逐帧查看，先下载仓库，再将上面的「上下对照 MP4」和「定格对照」分别保存为 `output/Compare.mp4` 和 `output/Still.png`，双击打开 [index.html](index.html)。其他 1080p 文件也去掉 `1080p-` 前缀放入 `output/`，4K 文件去掉 `4K-` 前缀放入 `output/4K/`。

- 播放器默认停在 F135。按 **空格** 从头播放，用 **← / →** 逐帧移动，按住 **Shift** 一次移动十帧。**Home / End** 跳到首尾，**F** 切换全屏。
- 切换 1080p 和 4K 字效时保留帧号、倍率和查看位置。可放大 2 倍或 4 倍，拖动画面平移，双击还原。
- 拉帘模式另需本地生成 `viewer/Pair.mp4`，左右分别显示原片和复现。详见 [1080p 对照流程](docs/checks.md#重新运行) 和 [4K 输出说明](docs/uhd.md)。

## 在剪辑软件里使用

通常只需要 [4K 透明标题](https://github.com/black-zero358/metatron-title/releases/download/samples-v1/4K-BossTitle.mov) 或 [1080p 透明标题](https://github.com/black-zero358/metatron-title/releases/download/samples-v1/1080p-BossTitle.mov)。如要还原完整排版，把三个文件起点对齐，按下表从上到下放置。在 60 fps 时间线上使用原速，透明通道选择 **Straight / 直通 / 非预乘**，混合模式选择正常。

| 4K | 1080p | 内容 | 有非零透明度的帧 |
| --- | --- | --- | --- |
| [Caption.mov](https://github.com/black-zero358/metatron-title/releases/download/samples-v1/4K-Caption.mov) | [Caption.mov](https://github.com/black-zero358/metatron-title/releases/download/samples-v1/1080p-Caption.mov) | 最下方单独出现的双行小字 | F-02 至 F250 |
| [BossTitle.mov](https://github.com/black-zero358/metatron-title/releases/download/samples-v1/4K-BossTitle.mov) | [BossTitle.mov](https://github.com/black-zero358/metatron-title/releases/download/samples-v1/1080p-BossTitle.mov) | 星芒、主名称、水平光线和线下副标题 | F004 至 F291 |
| [Shade.mov](https://github.com/black-zero358/metatron-title/releases/download/samples-v1/4K-Shade.mov) | [Shade.mov](https://github.com/black-zero358/metatron-title/releases/download/samples-v1/1080p-Shade.mov) | 可选的蓝紫色暗底，适合明亮背景 | F033 至 F290 |
| 自己的素材 | 自己的素材 | 原始背景画面 | 自定 |

每组的三个 MOV 都采用 QuickTime Animation（QTRLE）无损编码，8 位 ARGB。部分普通播放器会把透明区域显示为黑色。也可解压主标题透明 PNG 序列 [4K](https://github.com/black-zero358/metatron-title/releases/download/samples-v1/4K-BossTitle-frames.zip) 或 [1080p](https://github.com/black-zero358/metatron-title/releases/download/samples-v1/1080p-BossTitle-frames.zip)，选择 06588.png 作为序列第一帧，以 60 fps 导入。包括开头和结尾的全透明帧，共 312 张。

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
