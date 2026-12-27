# 原生 4K 字效

[4K 视频预览](https://github.com/black-zero358/metatron-title/releases/download/samples-v1/4K-Isolated.mp4) · [定格笔画对比](media/Sharpness.png) · [十组关键帧](media/Keyframes.png) · [检查结果](uhd.json)

## 使用

在项目根目录执行。单帧和序列可独立输出，MOV 和 MP4 需要 FFmpeg。安装可选依赖后，命令行默认优先用 CUDA 计算拟合特效。折射、强闪和退场会比定格耗时。可以先用单帧选定字体与锐度。参见 [加速设置与实测](performance.md)。

```powershell
uv sync --locked --extra cuda  # 仅 CPU 环境可省略 --extra cuda
uv run render.py --4k --frame 135 --sharpness 1 -o output/4K/Check.png
uv run render.py --4k
uv run render.py --4k --sharpness 1.5 --title "寒霜之主" --subtitle "永恒的守望者" -o output/4K/Frost.mov
uv run render.py -r 4k --start 39 --end 46 --png-dir output/4K/test
uv run render.py --4k --layer all -o output/4K/All.mov
```

`--4k`、`--resolution 4k` 和 `-r 3840x2160` 等价。省略分辨率选项时沿用 1920 × 1080。默认输出为透明 MOV。单帧 PNG 使用原片绝对帧号命名。输出视频的默认文件名为 `Custom.mov`，4K 和 1080p 分别写入 `output/4K/` 与 `output/`。指定 `-o` 时按给定的扩展名选择编码。

| 选项 | 作用 |
| --- | --- |
| `--sharpness 0` | 保留较柔和的光学边缘。1080p 的默认值 |
| `--sharpness 1` | 明确笔画边界，保留外围柔光。已交付的 4K 文件使用这个默认值 |
| `--sharpness 2` | 轮廓最硬，适合缩小使用或需要更清楚的笔画时 |
| `--layer title` | 主名称、星芒、光线和线下副标题，默认使用 |
| `--layer caption` | 最底下的两行小字 |
| `--layer shade` | 蓝紫色底衬 |
| `--layer both`、`--layer all` | 两组文字合并，后者再加入底衬 |

锐度允许 0 至 2 的任意小数。0 也按所选尺寸采样。剪辑时使用 3840 × 2160 的 60 fps 时间线，三个 MOV 从同一帧开始，按直通 alpha 解释。将 `Caption` 放在 `BossTitle` 上方，将 `Shade` 放在标题与画面之间。透明序列第一张是 `06588.png`，最后一张是 `06899.png`，文件名按原片帧号排列。MP4 使用深蓝底，适合预览。

## 程序接入

```python
from bossfx.engine import Title
from bossfx.export import write_png
from bossfx.layers import flatten, shade

fx = Title(resolution="4k", sharpness=1.0, caption=True, device="auto")
frame = fx.frame(135)  # (2160, 3840, 4)，uint8，直通 BGRA
write_png("output/4K/TwoLines.png", frame)
write_png("output/4K/Caption.png", fx.caption_frame(135))
write_png("output/4K/Shade.png", shade(135, fx.scale))
write_png("output/4K/All.png", flatten(frame, 135))
```

只要主标题时可去掉 `caption=True`。保留同一个 Title 实例以复用已加载的字形和稳定阶段的绘制结果。输入帧号的顺序不影响动画时间。

## 采样和重建

- 两种输出共用 [时间线](frames.csv)。F000 为 01:50.000，F-12 到 F299 含首尾共 312 帧。放大倍率、出入场和 F040 → F041、F044 → F045 的跳变保持不变。
- 字体轮廓按输出网格每轴三倍采样。4K 主字形先绘制到 11520 × 1440 的局部平面，按当前倍率过滤、投影，再计算轮廓距离、色散和曝光。输出像素中心映回同一设计坐标，防止位置漂移。
- 默认副标题和底部两行字使用 [单独重绘的轮廓与字距](../bossfx/smalltype.py)，每轴五倍采样后计算覆盖率。自定义文字按本机字体绘制。1080p 默认使用从原片提取的小字蒙版。
- 入场折射、反相黑字和稳定白字分别控制锐度。白字在原轮廓内增强覆盖率，并保留外围光晕。F044 至 F055 保留强曝光。退场时笔画增强同步受菱形遮罩裁切，避免消失的笔画再次出现。
- 原片为 1080p，只有合成后的画面。4K 细节来自重新绘制和原片拟合，原片没有可供逐像素验证的 4K 字体图层。带场景的上下对照、拉帘和完整合成保持原来尺寸。

## 本次交付的检查

| 检查对象 | 结果 |
| --- | --- |
| 三个 MOV 与预览 MP4 | 每个文件 3840 × 2160、60 fps、5.20 秒、无音轨。312 个视频时间戳从零开始，按 1/60 秒递增 |
| 主标题 MOV 与 PNG | 312 帧逐像素一致。首个可见帧 F004，最后可见帧 F291，标题带上下边界保持透明 |
| 底部两行小字和底衬 | 两个 MOV 各 312 帧逐像素等于程序生成结果，小字可见区间为 F-02 至 F250，底衬为 F033 至 F290 |
| 播放器 | 本机 Chrome 离线实测，4K 字效与 1080p 上下对照各 312 帧的显示时间均与输入帧号吻合。两种纯字效间切换保留帧号、缩放和查看位置 |
| 旧版兼容 | 用新代码按默认 1080p 重绘的 312 帧主标题均与旧版透明 PNG 完全一致 |

以上无损校验针对输出文件和程序的绘制结果。MP4 是有损预览，透明素材使用 MOV 或 PNG。

## 重建和复核

```powershell
uv run tools/uhd.py
uv run tools/check_uhd.py
uv run tools/detail.py
uv run --with playwright==1.66.1 tools/check_player.py --full --uhd
```

1. `uhd.py` 无需原片即可重建默认 4K 三层 MOV、主标题 PNG 序列、F135 透明定格及深蓝底 MP4。可分别运行 `--only layers` 和 `--only title`。已有 312 张由 `render.py --4k --png-dir .work/uhd/sequence` 生成的默认主标题帧时，用 `uv run tools/uhd.py --only title --from-png .work/uhd/sequence` 复用这些帧。
2. `check_uhd.py` 用 FFprobe 校验编码、声轨、尺寸及每帧 PTS。FFmpeg 解码后主标题与压缩包内同号 PNG 比较，字幕和底衬与程序逐帧输出比较，含透明像素的四个通道。校验依赖 Python 断言，运行时请保留断言。
3. `detail.py` 需要两种尺寸的 F135 标题图，存在两份序列包时还会生成关键帧并排图。锐度检查将 1080p 定格按 Lanczos 放大到 4K，与原生 4K 使用相同深蓝底。在 M 左侧直笔的 x=59…99、y=1200…1379 区域，按行找最大相邻灰度增量，再求 180 行的中位数。8 位亮度下，两者分别为 22 和 69。这个局部指标只用于检查轮廓边缘。
4. 浏览器检查使用本机 Chrome 和完整交付目录。播放器切换两种纯字效时保留时间、放大倍率和位置。快捷定位可在本地页面网址后加 `?view=uhd&f=135`。播放器打开的是视频预览，下载区域提供透明素材。
