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

在[线上编辑器](https://metatron-title.pages.dev/)点击「导出作品 → 浏览器导出」。首次使用建议保留「自动」，核对「渲染方式」下方的数据来源。无需安装本机服务。画布用于实时试排，要查看真实成片，请点「发布样片」或在导出面板中预览透明帧。

| 需求 | 操作 | 文件来源 |
| --- | --- | --- |
| 取得英文发布原件 | 自动 → Matrix 预设 → 默认锐度和开关，全片范围 | 1080p、4K 的标题、小字、暗底 MOV，标题序列 ZIP、F135 PNG、深蓝背景 MP4 |
| 取得中文示范原件 | 自动 → 中文示范 | 「永恒超验统辖矩阵 / 全域监护者」仅发布了 1080p MP4。中文透明帧和 MOV 需重新计算 |
| 从英文母版截取 | 选择透明 MOV 或 PNG 序列的帧范围，或单张 PNG 帧号 | 从发布的 MOV 或 PNG 序列中读取原始像素，按需重新封装 |
| 修改标题、开关或锐度 | 「读取网页设置」或直接填入本次参数 | 无对应母版时运行原版算法。可主动选择「原版算法」强制重新计算 |
| 快速试排 | 「Rust 快速」或「网页快速」 | Rust 近似光效，或 Canvas 画布效果。后者保留画布的自选字体、位置、颜色、背景和定格时长 |
| 对照同机的原生 Python 命令行 | 「本机 Python」 | 在已配对的电脑运行 `render.py`，详见下文 |

### 浏览器导出

1. 「读取网页设置」带入主副标题、图层、星芒、分隔线和曝光开关。按原版布局和时间轴导出，分隔线和十字一起控制。面板会提示无法单独映射的选项。
2. 先检查 F135 定格、F017 碎片、F041 反相、F045 闪光、F257 消散。预览按钮只输出透明 PNG。已发布的 MP4 包含背景，使用「发布样片」可直接查看。
3. 选 1080p 或 4K，填写起止帧。完整范围为 `[-12, 300)`，共 312 帧、60 fps、5.20 秒。确认提示后点击「校验并下载」或「开始导出」。母版无法获取或校验失败时会报错，不会自动改用近似渲染。
4. 透明 MOV 使用 QuickTime Animation / QTRLE，保留直通 Alpha。PNG 序列保留原片帧号。重新计算的 MP4 需要浏览器支持 WebCodecs H.264，系统编码器会影响码流。Rust 快速模式可额外选 WebGPU 合成背景，无法使用时回退到 WASM。

**性能**　原版算法首次按需加载约 32 MB，建议在支持 WebAssembly SIMD 和模块化 Web Worker 的桌面浏览器使用。自定义 1080p 全片可能需要数分钟。4K 连续关键帧测试中，单个渲染任务的 WASM 内存峰值约 1.25 GiB，另需留出文件和浏览器内存。可分段导出。「取消渲染」会终止执行中的 Worker。

**实现**　[选择逻辑](../web/source.js)只在参数匹配时读取[发布文件](https://github.com/black-zero358/metatron-title/releases/tag/samples-v1)。[Pages Worker](../web/pages.js)只代理固定文件的固定字节区间，浏览器[逐块验证](../web/release.js) SHA-256。完整文件直接交付，截取时用[解码器](../web/master.js)读取原始 RGBA，避免 Canvas 预乘造成色值损失。裁剪后文件的封装和压缩可以不同。

重新计算时，[Worker](../web/worker.js)使用站内托管的 Pyodide、NumPy、OpenCV 和 Pillow，调用项目的 [bossfx](../bossfx) 及 prism、impact、decay 拟合模型。[适配层](../web/original.py)为自定义文字指定内置 Noto Serif SC，并使用 [Rust SIMD](../tools/matmul.rs) 加速矩阵乘法。透明动画使用 [Rust QTRLE 编码器](../rust/src/mov.rs)。自定义文字留在设备内。原生 Python 的系统字体、字形栅格化和浮点运算可能产生不同像素。

### 与发布附件对照

测试将三种结果分开记录。下载原文件比对 SHA-256，提取帧比对全部 RGBA 字节，独立重算另行统计误差。不能用下载文件的校验结果证明独立计算逐像素相同。

- 1080p 与 4K 各三份 MOV 和一份标题 ZIP 共 2,496 帧，逐帧解码与 FFmpeg 读取的对应 MOV 完全相同，包括 Alpha 为零时的颜色。
- 1080p Matrix 强制选择「原版算法」重算 F135 时，2,073,600 像素中有 44,761 个像素的至少一个通道与发布帧不同，Alpha 最大绝对误差为 1。该检查禁止请求任何母版文件。
- Rust 快速模式与[本机 Rust](../rust/src/lib.rs)共享光效和编码器，使用解析近似，和发布母版存在差异。Rust 两端的测试不能替代上述对照。

可用[透明视频对照工具](../tools/compare_mov.py)检查两段同尺寸、同帧率的透明影片。它会按有理数核对每帧时间戳，再流式解码，统计全部像素和 Alpha 差异。加 `--require-exact` 可在任一 RGBA 字节不同时返回非零状态。

```powershell
uv run python tools/compare_mov.py output/browser.mov output/local.mov --csv .work/frames.csv --json .work/summary.json
```

例子采用「寒霜之主 / 永恒的守望者」1080p 主标题层。将浏览器重算的全部 312 帧与本机 Python CPU 逐帧比较，两边主副标题均使用构建包内的同一个字体文件。下表的误差按 0 到 255 的全画面通道值计算，RGB 先乘以归一化 Alpha。即使字体文件一致，栅格化版本也会影响透明边缘。

| 本机对照环境 | 预乘 RGB 平均绝对误差 | Alpha 平均绝对误差 | Alpha 最大绝对误差 |
| --- | ---: | ---: | ---: |
| Pillow 13.0.0、FreeType 2.14.3 | 0.276533 | 0.296475 | 255 |
| Pillow 11.3.0、FreeType 2.13.3，与浏览器一致 | 0.003302 | 0.002799 | 38 |

两组本机测试均使用 NumPy 2.5.5 和 OpenCV 5.1.0。浏览器使用 NumPy 2.2.5 和 OpenCV 4.11.0。表格只说明该样例在测试环境下的差异，不要求修改原生环境的依赖。

### 使用网页的原版算法离线渲染

需要本机和网页交付相同的自定义透明文件时，使用同一次构建的 [离线命令](../tools/render_wasm.mjs) 和网页的「原版算法」。离线命令直接在 Node.js 的独立线程加载构建后的 Worker，使用相同的内置字库、Python 运行时、矩阵计算和 QTRLE 或 PNG 编码器。构建完成后无需联网、浏览器或本机服务。此路径总是重新计算，不读取样片。

安装下文的构建依赖后执行以下命令。去掉 `--start` 和 `--end` 即为整片。

```powershell
pnpm install --frozen-lockfile
rustup target add wasm32-unknown-unknown
pnpm build
node tools/render_wasm.mjs --title "寒霜之主" --subtitle "永恒的守望者" --start 134 --end 137 -o output/Frost.mov
node tools/render_wasm.mjs --frame 17 --4k -o output/Still.png
node tools/render_wasm.mjs --help
```

可用 PowerShell 的 `Get-FileHash` 分别检查本机与网页文件的 SHA-256。比较时保持版本、文字、帧范围、图层、开关、锐度和分辨率一致。该命令只接受透明 MOV 与单帧 PNG。原生 Python 的 `render.py` 保持原有依赖和选字方式，仍可独立使用。

### 在本机运行同一套 Rust 引擎

只使用网页时可跳过这一节。开发者在仓库根目录安装 pnpm、uv、Rust stable 和 wasm32 标准库，然后执行下列命令。首次构建从锁定依赖提取字形、光学数据与时间线，生成文件留在 `.work/`。Rust 源码使用 `include_bytes!` 读取生成物，新的检出需先运行 `pnpm build:rust`。

```powershell
pnpm install --frozen-lockfile
rustup target add wasm32-unknown-unknown
pnpm build:rust
cargo run --locked --release --manifest-path rust/Cargo.toml -- --title "寒霜之主" --subtitle "永恒的守望者" -o output/Frost.mov
cargo run --locked --release --manifest-path rust/Cargo.toml -- --4k --frame 135 -o output/Still.png
```

MOV 和 PNG 由 Rust 程序直接写入，原生 MP4 需要 FFmpeg 与 libx264。用 `--help` 查看图层、帧范围和开关。若只需编译命令行，可先执行 `uv run --extra web python -m tools.rust_assets` 和 `uv run --extra web python rust/src/optics/prepare.py`，再运行 Cargo。

### 本机 Python

1. 在打开网页的电脑安装 [uv](https://docs.astral.sh/uv/) 和 [FFmpeg](https://ffmpeg.org/download.html)。仅生成单帧或序列 PNG 时可以省略 FFmpeg。[下载仓库](https://github.com/black-zero358/metatron-title/archive/refs/heads/master.zip) 后解压，在有 `render.py` 的目录运行 `uv run python -m tools.web_render`。线上编辑器配对无需安装 Node.js。
2. 保持终端开启。在[线上编辑器](https://metatron-title.pages.dev/)选择「导出作品 → 本机 Python」，输入终端里 `Pages token` 后面的配对码，点击「连接本机」。浏览器询问时允许该站点访问本机。配对码在渲染器重启后失效，网页刷新后需重新输入。
3. 检查主副标题、图层和特效开关。「读取网页设置」重新带入编辑器中能对应到本地命令的选项。「Matrix 预设」可恢复英文标题、默认图层、锐度和开关。设置 F135 预览透明帧，再检查 F041 反相、F045 闪光或 F257 消散。
4. 选好格式和帧范围后开始导出。全片开始帧填 `-12`，结束帧填 `300`，共 312 帧。可取消正在进行的任务。完成后浏览器会尝试下载，必要时点击「下载文件」。文件在本机临时目录中最多保留约 30 分钟。等下载完成再按 Ctrl+C 停止服务。

**一致性的范围**　[网页面板](../web/native.js)把表单转换成固定参数，由[本机服务](../tools/web_render.py)调用与命令行相同的 [render.py](../render.py)。所有图像均由原版拟合渲染器直接生成，下载前不再进入 Canvas 或 WebCodecs。要作逐像素对照，请使用同一台电脑、同一版代码和依赖、相同的字体和 FFmpeg，指定 `--device cpu`。CUDA 的浮点舍入和 NVENC 的有损编码可能产生差异。

| 面板 | 对应的本地行为 |
| --- | --- |
| 透明 MOV / 深蓝底 MP4 | QTRLE 直通 Alpha / x264、BT.709、YUV 4:2:0，60 fps |
| 透明单帧 / PNG 序列 ZIP | `--frame` / `--png-dir`。ZIP 保留原片帧号和每张 PNG 的原始内容 |
| 标题与图层 | `--title`、`--subtitle`、`--no-subtitle`、`--layer title\|caption\|shade\|both\|all` |
| 星芒、分隔线和十字、曝光闪光 | 关闭对应 `--no-lights`、`--no-line`、`--no-burst`，分隔线和十字一起控制 |
| 分辨率及锐度 | 1080p 默认 0，4K 默认 1，可填 0 到 2。区间按 `--start` 含、`--end` 不含 |

本机 Python 沿用命令行的布局、配色和时间轴。网页预览的独立字体、色散、背景、字号、位置、额外定格等设置不参与该模式。自定义字体要在启动服务时指定，例如 `uv run python -m tools.web_render --font "C:/Windows/Fonts/msyhbd.ttc"`，对应 CLI 的 `--font`。未指定时使用项目原有选字规则。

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

完成上面的构建准备，使用 Node.js 22.12 或更新版、curl 和本机的 Chrome 或 Edge。首次构建通过 curl 下载[锁定的运行时依赖](../tools/pyodide-lock.json)，校验后缓存到 `.work/runtime/cache/`，用 rustc 的 `wasm32-unknown-unknown` 目标编译 SIMD 内核。自动化测试用 FFprobe 核对编码和尺寸，可通过环境变量 `CHROME_PATH` 指定 Chromium 系浏览器路径。

```powershell
pnpm install --frozen-lockfile
pnpm dev
```

打开 [本地编辑器](http://127.0.0.1:4173/)。改完源码需重新构建。旧的根目录 index.html 仍然用于离线对照。

```powershell
pnpm build
pnpm test:web
pnpm test:release --full --render
pnpm test:wasm
pnpm test:wasm --full
pnpm test:gpu
cargo test --manifest-path rust/Cargo.toml --locked --release -- --include-ignored
pnpm test:native
pnpm test:native --full
pnpm exec node web/test.mjs --full
$env:WEB_URL = 'https://metatron-title.pages.dev/'
pnpm exec node web/test.mjs --full
pnpm exec node web/test-wasm.mjs --full
pnpm exec node web/test-release.mjs --full --render --uhd
Remove-Item Env:WEB_URL
```

- [构建脚本](../web/build.mjs) 使用 esbuild 打包。构建前由 [web_assets.py](../tools/web_assets.py) 从 bossfx 导出逐帧曝光表、星芒事件、英文字形路径及示例字库。中间数据和浏览器测试结果在 .work/web/。
- [界面与交互](../web/editor.js)、[参数面板](../web/panel.js)、[画面](../web/scene.js)、[星空](../web/sky.js) 和 [编码](../web/export.js) 都在浏览器运行。透明输出省略背景和辅助框。追加或缩短定格会改变退场在导出时间轴上的位置。
- 画布预览和网页快速模式采用 Canvas 2D 重绘光效，未加载 Python 的神经网络权重和光场，碎片、反相、光束、光晕及退场边缘与离线拟合版存在差异。浏览器预览可能随设备性能跳帧，导出按每个整数帧渲染。
- [发布对照测试](../web/test-release.mjs)从真实页面导出发布原件、截取片段、自定义 MOV 和 PNG，拒绝渲染 API 请求。默认测试会联网读取公开发布附件。`--render` 额外独立计算英文 F135，并用离线命令逐字节核对该 PNG 和自定义三帧 MOV。`--custom-full` 会在浏览器和 Node 各计算一遍完整中文片，再比对 SHA-256，耗时较长。`--full` 额外校验完整 1080p MOV，`--uhd` 再下载约 1 GB 的 4K MOV。
- [逐帧解码测试](../web/test-master.mjs)用本机 FFmpeg 作参照。将 [清单](../web/releases.json) 中的附件按原始文件名放到 `.work/release-audit/`，执行 `node web/test-master.mjs .work/release-audit`。更新附件时先独立核对 GitHub 的摘要及大小，再运行 `node tools/release_blocks.mjs .work/release-audit` 生成分块摘要。常规构建不下载母版。
- [Rust 快速模式测试](../web/test-wasm.mjs)使用仅提供静态文件的站点，拒绝任何渲染 API 请求，验证中文换字、4K 透明预览、取消、ZIP、无损 MOV 和浏览器支持的 MP4。加 `--full` 分别对照 Matrix 和中文换字两份 312 帧 MOV 文件及时间戳。网页打包通过 [build-rust.mjs](../web/build-rust.mjs) 开启 SIMD，直接构建无 SIMD 的 WASM 不在一致性保证范围内。
- [WebGPU 测试](../web/test-gpu.mjs)在支持 WebGPU 的 Chromium 上对比合成后的未编码像素。无硬件加速的开发环境可用 `pnpm test:gpu --swiftshader` 做软件实现的对照。
- [本机 Python 测试](../web/test-native.mjs)启动临时本机服务，用 Chromium 操作导出面板，独立运行 CLI 作对照。快速用例包含中文改字、4K 单帧和 1080p 短视频。加 `--full` 还会生成默认 Matrix 全片，检查编码、尺寸、PTS 与全部帧。MOV 比较每帧 ARGB，包括完全透明像素，MP4 比较解码后的 YUV 三个平面。全片需要数分钟以上，临时文件位于 `.work/native-test/`。
- [浏览器测试](../web/test.mjs) 覆盖桌面与手机尺寸、换字、字库、图层开关、透明像素、预设、撤销重做、刷新恢复、时间轴和 4K PNG。加 `--full` 还导出 1080p MP4、1080p MOV 和 720p PNG 序列。

## Cloudflare Pages 发布

线上项目为 `metatron-title`，生产分支为 `master`，使用 Pages Direct Upload。没有绑定 Git 自动发布。

1. 运行 `pnpm build`，核对 .work/web/public.json 清单。只从 .work/web/dist/ 取这些文件，保留字库授权和依赖授权文件。不要上传仓库根目录、视频、备份、测试或中间数据。
2. 使用 Cloudflare 插件查询 Pages 项目，获取临时上传令牌。检查资源哈希并上传缺失文件，注册哈希，将静态路径到哈希的映射作为 manifest 提交。`_worker.js` 和 `_routes.json` 作为同一次 multipart 部署的独立字段，不能放入静态 manifest。指定提交哈希，先发预览分支，通过测试后发布到生产分支。令牌仅在插件调用内使用。
3. 等待部署状态为 success，确认生产别名指向新版本。核对首页、Worker、WASM、字库、编码模块和授权文件，再用上面的 WEB_URL 命令进行线上测试。

## 首次上线复核

2026-12-27 通过 Cloudflare 插件直接发布到 [生产域名](https://metatron-title.pages.dev/)，首次部署为 [c4e0a71f](https://c4e0a71f.metatron-title.pages.dev/)。清单中的 12 个文件与线上逐字节一致。

- Windows Chrome 实测 1440 × 900、1366 × 768、390 × 844 三个视口。小屏为浏览器模拟，未实测手机硬件。
- 默认效果从线上导出 4K 透明 PNG、1080p MP4 和 MOV、720p PNG 序列。两段视频均为 312 帧、60 fps。线上与本地的序列解压后 312 张图片全部一致。
- 另在本地将 720p MOV 解码为 BGRA，与同尺寸序列逐帧比较，颜色及 Alpha 均一致。默认画面有非零 Alpha 的范围为 F004 至 F291。
- 在线改为「寒霜之主」，关闭副标题、分隔线、光点、中心十字、星芒和曝光闪光。4K MP4 和透明 MOV 均为 3840 × 2160、312 帧、60 fps。F135 原副标题区域的 Alpha 全为零。主标题辉光仍延伸至设计坐标 y 约 599。
