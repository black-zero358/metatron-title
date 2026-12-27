# Metatron 标题动效编辑器

[打开线上编辑器](https://metatron-title.pages.dev/)

## 调整画面

首次进入停在 F135，可以直接看清标题。按空格或点击画面从头播放，拖动时间轴后从选定位置播放。左右方向键移动一帧，按住 Shift 移动十帧。菱形标记可跳到对应帧，轨道旁的眼睛控制整层。入场含强闪，播放前可以先到「特效」关闭「曝光闪光」。

- 在「文字」修改主、副标题，各自设置字体、颜色、字号和字间距。长标题会压缩字宽。「其他图层」里的底部双行小字跟随标题内容。
- 「分隔装饰」总开关隐藏整组。分隔线、光点和中心十字可分别保留。线型可选实线、点线或虚线，另有长度、宽度、十字大小及颜色。要只留中间的十字，打开总开关，只勾选「中心十字」。
- 在「特效」控制辉光、星芒、碎片、色散、缩放、反相、曝光及菱形消散。关闭菱形消散时改用淡出。
- 在「布局」调节缩放、位置、行距、定格时长和蓝紫暗底。默认按星空画面居中。「原片位置」把标题锚点移回 (960, 660)，「预设」中的 Matrix 可恢复英文构图。
- 预览区可选星空、深蓝渐变、纯黑、自定颜色和透明网格。安全框和透明网格不会写入文件。

设置保存在当前浏览器。「预设」可保存和导入 JSON 配置。内置的思源宋体系列字库使用 Noto Serif SC，示例先载入小字集，其他简体中文按需加载。其余字体依赖系统。可以加载本地 TTF、OTF、WOFF 或 WOFF2，字体文件只在当前页面生效，保存的配置不包含字体文件。文字、用户字体和渲染结果留在本机。

## 导出

| 需要的结果 | 在「导出作品」中选择 | 运行环境 |
| --- | --- | --- |
| 与同机 `render.py --device cpu` 相同的拟合光效、字形和编码 | 本地同款 | 在线页面配对本机渲染器，或在本机打开编辑器 |
| 保留画布里的配色、字号、位置、背景和定格时长 | 网页快速 | 浏览器直接渲染 |
| 直接取得已发布的英文 Matrix 成片 | 原版下载 | [GitHub Releases](https://github.com/black-zero358/metatron-title/releases/tag/samples-v1) 的 1080p 和 4K MOV、MP4，不应用编辑内容 |

### 本地同款

1. 在打开网页的电脑安装 [uv](https://docs.astral.sh/uv/) 和 [FFmpeg](https://ffmpeg.org/download.html)。仅生成单帧或序列 PNG 时可以省略 FFmpeg。[下载仓库](https://github.com/black-zero358/metatron-title/archive/refs/heads/master.zip) 后解压，在有 `render.py` 的目录运行 `uv run python -m tools.web_render`。线上编辑器配对无需安装 Node.js。
2. 保持终端开启。在[线上编辑器](https://metatron-title.pages.dev/)选择「导出作品 → 本地同款」，输入终端里 `Pages token` 后面的配对码，点击「连接本机」。浏览器询问时允许该站点访问本机。配对码在渲染器重启后失效，网页刷新后需重新输入。
3. 检查主副标题、图层和特效开关。「读取网页设置」重新带入编辑器中能对应到本地命令的选项。「原版 Matrix」可恢复英文标题、默认图层、锐度和开关。设置 F135 预览透明帧，再检查 F041 反相、F045 闪光或 F257 消散。
4. 选好格式和帧范围后开始导出。全片开始帧填 `-12`，结束帧填 `300`，共 312 帧。可取消正在进行的任务。完成后浏览器会尝试下载，必要时点击「下载文件」。文件在本机临时目录中最多保留约 30 分钟。等下载完成再按 Ctrl+C 停止服务。

**一致性的范围**　[网页面板](../web/native.js)把表单转换成固定参数，由[本机服务](../tools/web_render.py)调用与命令行相同的 [render.py](../render.py)。所有图像均由原版拟合渲染器直接生成，下载前不再进入 Canvas 或 WebCodecs。要作逐像素对照，请使用同一台电脑、同一版代码和依赖、相同的字体和 FFmpeg，指定 `--device cpu`。CUDA 的浮点舍入和 NVENC 的有损编码可能产生差异。

| 面板 | 对应的本地行为 |
| --- | --- |
| 透明 MOV / 深蓝底 MP4 | QTRLE 直通 Alpha / x264、BT.709、YUV 4:2:0，60 fps |
| 透明单帧 / PNG 序列 ZIP | `--frame` / `--png-dir`。ZIP 保留原片帧号和每张 PNG 的原始内容 |
| 标题与图层 | `--title`、`--subtitle`、`--no-subtitle`、`--layer title\|caption\|shade\|both\|all` |
| 星芒、分隔线和十字、曝光闪光 | 关闭对应 `--no-lights`、`--no-line`、`--no-burst`，分隔线和十字一起控制 |
| 分辨率及锐度 | 1080p 默认 0，4K 默认 1，可填 0 到 2。区间按 `--start` 含、`--end` 不含 |

本地同款沿用命令行的布局、配色和时间轴。网页预览的独立字体、色散、背景、字号、位置、额外定格等设置不参与该模式。自定义字体要在启动服务时指定，例如 `uv run python -m tools.web_render --font "C:/Windows/Fonts/msyhbd.ttc"`，对应 CLI 的 `--font`。未指定时使用项目原有选字规则。

服务默认使用 CPU 和 x264，便于复核。若要对齐平时启用 CUDA 的本地命令，可在同一环境运行 `uv run --extra cuda python -m tools.web_render --device auto`。也可通过启动参数 `--device cuda --encoder nvenc` 明确指定设备与 MP4 编码器，相关硬件和依赖要求见[加速说明](performance.md)。这些选项由启动服务的人控制。

服务只监听 `127.0.0.1`，一次运行一个任务。最多保留最近 32 项，单项上限为 2 小时。磁盘可用空间低于 256 MiB 时服务会中止渲染，导出 4K 前建议留出数 GiB 的空间。

线上仅允许正式域名配对，端口固定为 4173。配对码和下载链接请勿分享。若浏览器拦截访问或下载，先停止服务，按下方「本地开发」步骤打开同源编辑器，无需配对。两种地址的浏览器存储相互独立，可用预设 JSON 转移设置。

### 网页快速

默认片长 5.20 秒，F-12 到 F299 共 312 帧。动画固定 60 fps，预览倍速不影响导出。分辨率可选 720p、1080p 和 4K。渲染期间可取消。若浏览器未自动保存，可点击提示中的「下载文件」。

| 选项 | 输出 |
| --- | --- |
| MP4 | H.264 预览，包含背景，透明区域填黑。需浏览器支持所选尺寸的 WebCodecs H.264 编码 |
| MOV | 每帧为带透明通道的无损 PNG，支持读取 QuickTime PNG 的剪辑软件可直接导入 |
| PNG 序列 | ZIP 内是直通 RGBA 图片，从 06588.png 起连续编号，导入时选择 60 fps |
| 当前帧 PNG | 选择透明或包含当前背景 |

高分辨率透明动画可能占用较多内存和磁盘空间。可先导出当前帧检查排版。MOV 单个数据块上限为 4 GiB。

## 本地开发

使用 pnpm、uv 和本机的 Chrome 或 Edge。自动化测试用 FFprobe 核对编码和尺寸，可通过环境变量 `CHROME_PATH` 指定 Chromium 系浏览器路径。

```powershell
pnpm install --frozen-lockfile
pnpm dev
```

打开 [本地编辑器](http://127.0.0.1:4173/)。改完源码需重新构建。旧的根目录 index.html 仍然用于离线对照。

```powershell
pnpm build
pnpm test:web
pnpm test:native
pnpm test:native --full
pnpm exec node web/test.mjs --full
$env:WEB_URL = 'https://metatron-title.pages.dev/'
pnpm exec node web/test.mjs --full
Remove-Item Env:WEB_URL
```

- [构建脚本](../web/build.mjs) 使用 esbuild 打包。构建前由 [web_assets.py](../tools/web_assets.py) 从 bossfx 导出逐帧曝光表、星芒事件、英文字形路径及示例字库。中间数据和浏览器测试结果在 .work/web/。
- [界面与交互](../web/editor.js)、[参数面板](../web/panel.js)、[画面](../web/scene.js)、[星空](../web/sky.js) 和 [编码](../web/export.js) 都在浏览器运行。透明输出省略背景和辅助框。追加或缩短定格会改变退场在导出时间轴上的位置。
- 画布预览和网页快速模式采用 Canvas 2D 重绘光效，未加载 Python 的神经网络权重和光场，碎片、反相、光束、光晕及退场边缘与离线拟合版存在差异。浏览器预览可能随设备性能跳帧，导出按每个整数帧渲染。
- [本地同款测试](../web/test-native.mjs)启动临时本机服务，用 Chromium 操作导出面板，独立运行 CLI 作对照。快速用例包含中文改字、4K 单帧和 1080p 短视频。加 `--full` 还会生成默认 Matrix 全片，检查编码、尺寸、PTS 与全部帧。MOV 比较每帧 ARGB，包括完全透明像素，MP4 比较解码后的 YUV 三个平面。全片需要数分钟以上，临时文件位于 `.work/native-test/`。
- [浏览器测试](../web/test.mjs) 覆盖桌面与手机尺寸、换字、字库、图层开关、透明像素、预设、撤销重做、刷新恢复、时间轴和 4K PNG。加 `--full` 还导出 1080p MP4、1080p MOV 和 720p PNG 序列。

## Cloudflare Pages 发布

线上项目为 `metatron-title`，生产分支为 `master`，使用 Pages Direct Upload。没有绑定 Git 自动发布。

1. 运行 `pnpm build`，核对 .work/web/public.json 清单。只从 .work/web/dist/ 取这些文件，保留字库授权和依赖授权文件。不要上传仓库根目录、视频、备份、测试或中间数据。
2. 使用 Cloudflare 插件查询 Pages 项目，获取临时上传令牌。检查资源哈希并上传缺失文件，注册哈希，再将站点路径到哈希的映射作为 manifest 提交到项目 deployments，指定生产分支。令牌仅在插件调用内使用。
3. 等待部署状态为 success，确认生产别名指向新版本。核对首页、脚本、字体、编码模块和授权文件，再用上面的 WEB_URL 命令进行线上测试。

## 首次上线复核

2026-12-27 通过 Cloudflare 插件直接发布到 [生产域名](https://metatron-title.pages.dev/)，首次部署为 [c4e0a71f](https://c4e0a71f.metatron-title.pages.dev/)。清单中的 12 个文件与线上逐字节一致。

- Windows Chrome 实测 1440 × 900、1366 × 768、390 × 844 三个视口。小屏为浏览器模拟，未实测手机硬件。
- 默认效果从线上导出 4K 透明 PNG、1080p MP4 和 MOV、720p PNG 序列。两段视频均为 312 帧、60 fps。线上与本地的序列解压后 312 张图片全部一致。
- 另在本地将 720p MOV 解码为 BGRA，与同尺寸序列逐帧比较，颜色及 Alpha 均一致。默认画面有非零 Alpha 的范围为 F004 至 F291。
- 在线改为「寒霜之主」，关闭副标题、分隔线、光点、中心十字、星芒和曝光闪光。4K MP4 和透明 MOV 均为 3840 × 2160、312 帧、60 fps。F135 原副标题区域的 Alpha 全为零。主标题辉光仍延伸至设计坐标 y 约 599。
