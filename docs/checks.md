# 如何复核

1080p 对照和旧版回归检查见下文。[4K 输出与验证](uhd.md) 包含 4K 交付物的单独验证流程及 [逐帧解码检查汇总](uhd.json)。

## 已执行的检查

| 项目 | 结果 |
| --- | --- |
| 取帧 | 从视频开头顺序解码，按原片帧号选出 6588 至 6899。与定位提取的 312 张原始 BGR 帧逐张计算 SHA-256，312 张相同 |
| 导出时间戳 | 3 个 MOV、3 个预览 MP4 和播放器双幅视频均有 312 帧。从 0 开始，PTS 每次增加 1000，时基为 1/60000，均为 60 fps，无音轨 |
| 透明通道 | 三个 MOV 各重新解码为 312 张 BGRA，与渲染器的 8 位颜色和 alpha 逐帧比对，全部无损 |
| 透明 PNG | 逐项解压并解码，06588.png 至 06899.png 与主标题层完全相同 |
| 浏览器 | 本机 Chrome 离线打开，在 1080p 上下对照和 4K 字效中分别设置 312 个位置，requestVideoFrameCallback 返回的实际显示时间均与预定帧号一致。另测五种视图、倍率与位置保持、下载路径、键盘、速率、循环、首尾和 5 种窗口尺寸 |
| 1080p 回归 | 启用 4K 功能后，按默认参数重新绘制全部 312 帧主标题。逐张与原 1080p 透明 PNG 序列比较，312 张 BGRA 完全一致 |
| 程序 | 运行 11 项单元测试，包含图层边界、乱序取帧、换字、透明合成、出入场帧与倍率跳变，以及 4K 网格、参数校验和锐度控制 |
| 源码包 | 从独立目录载入程序和参数，未附带视频与帧缓存。F006、F024、F031、F041、F044、F066、F135、F260 的渲染结果逐像素等于分发的透明 PNG |

上述无损结果用于验证导出过程。原片没有提供独立的字效或 alpha 通道，无法与真实原始字效层做逐像素核对。

## 比较原片与复现

[validation.csv](validation.csv) 的 rgb_mae 是原片与程序合成画面在整个标题带（x = 0 至 1919，y = 557 至 752）上的平均绝对通道差，8 位色值范围为 0 至 255。比较在 MP4 二次压缩之前进行，包含背景差异。原片亮度或相机运动也会影响该值。

[validation.json](validation.json) 同时记录黑字和白字阶段的轮廓重合度。用灰度不高于 109 的区域比较黑字，灰度不低于 225 的区域比较白字。每帧按交集面积除以并集面积计算 IoU，然后在对应区间取均值。

| 帧区间 | 阈值区域 | 平均 IoU |
| --- | --- | ---: |
| F040 至 F042 | 暗部 | 0.86054 |
| F122 至 F241 | 亮部 | 0.93494 |
| F246 至 F270 | 亮部 | 0.89728 |

阈值区域也会选中背景高光，或漏掉模糊的笔画。IoU 仅用于判断该区域内的轮廓重合度，不能当作整段动画的还原百分比。

[edges.csv](edges.csv) 是另一项检查。从成片 Compare.mp4 取上下两幅图，缩到单幅 768 × 216，先取第 39 至 175 行，灰度图减去标准差 4 像素的高斯模糊，再计算归一化相关系数。每个复现帧与原片同帧及前后各两帧比较。在同一帧号取得最高相关的帧数为 F004 至 F037 的 34/34、F044 至 F066 的 22/23、F242 至 F274 的 26/33。相邻帧有时得分更高，详见 best_offset 和 best_minus_same。此检查用来寻找可疑时刻，未用它重排帧或替换时间戳。

## 重新运行

仅改字或输出字效可按 [README](../README.md) 操作。下面是带原片的 1080p 对照流程，需安装 uv、FFmpeg 和 FFprobe，并预留约 9 GB 磁盘空间。请在项目根目录运行，将第一行改为本机同版原片的绝对路径。缓存只写入 .work，导出时同名成片和检查报告将更新。

```powershell
$source = "E:\IDM\原片.mp4"
uv sync --locked
uv run python -m unittest discover -s tests -v
uv run tools/source.py "$source"
uv run tools/cache.py --mode both
uv run tools/assemble.py
uv run tools/sequence.py
uv run tools/verify.py --source "$source"
uv run tools/edges.py
uv run tools/bundle.py
```

- source.py 使用 109.800 秒作为定位点，额外保留片尾少量帧用于背景估计。默认保留现有静态蒙版。参数 `--lettering` 会从原片重新提取两张小字蒙版。
- cache.py 生成原始尺寸的图层与背景缓存，更新帧表和 SVG。完整生成后，可以用 `--start 31 --end 35 --mode layers` 只重绘指定字效帧。
- assemble.py 默认导出所有图层和预览。也可通过 `uv run tools/assemble.py BossTitle Isolated` 只输出指定文件。
- sequence.py 生成透明 PNG 压缩包并逐张回读。bundle.py 将运行程序、参数、播放页代码、测试和文档打成独立源码包，排除视频、虚拟环境和缓存。
- verify.py 从原片开头解码，以免输入定位点受关键帧偏移影响。请勿以 Python 的 -O 优化模式运行验证程序。
- 额外的浏览器检查可用 `uv run --with playwright==1.66.1 tools/check_player.py --full --uhd`。仅有 1080p 文件时去掉 --uhd。默认使用 Windows 上已安装的 Google Chrome。其他路径可设置环境变量 CHROME_BIN。浏览器测试不需要联网或登录。
- 模型拟合和原片测量无需重复运行。tools 中的 fit_prism.py 等用于重新估计参数，可能更新 assets。训练时使用独立的 PyTorch 环境，渲染不依赖 PyTorch。若要重新拟合，先把现有参数留存到 backups 下，GPU 计算和库版本会影响结果。
