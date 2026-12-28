# 项目约定

- 当前项目按用户提供的本地视频重建 Boss 名称动画。以原片 01:50.000 为 F000，每秒 60 帧，1920×1080 为设计尺寸，支持 3840×2160 输出，全程使用零起始帧号。
- 使用 uv 管理 Python 和依赖，若使用 Node.js 则由 pnpm 管理。系统 FFmpeg 和 FFprobe 用于读写和验证视频。
- 用户要逐帧复现。调整时同时检查入场、反相、闪光、定格、退场和透明通道，避免只用几张静帧判断。
- 原始视频留在原地，仅读取。缓存、测试及分析临时文件放在 .work/，备份统一放在 backups/。
- Git 跟踪源码、assets/、测试和文档，忽略本地交付物 output/ 和 viewer/Pair.mp4。
- 本文件最多 100 个非空行，更多项目记录按主题拆分到 docs/ 并在这里索引。

## 文件与验证

- [使用说明](README.md) 包含播放器操作、透明图层和换字命令。渲染入口为 render.py，默认只读 bossfx/ 与 assets/，不要把原片作为运行时依赖。
- [实现与时间线](docs/method.md) 说明各段效果和拟合参数。[逐帧表](docs/frames.csv) 由 bossfx/timeline.py 导出，F-12 至 F299 共 312 帧。
- [复核与重新生成](docs/checks.md) 说明缓存、视频、PNG、浏览器和完整性检查。原片只用于测量、对照和复核，禁止原地修改。
- [汇总](docs/validation.json)、[逐帧误差](docs/validation.csv)、[相邻帧对比](docs/edges.csv) 随成片更新。透明层编码无损与原片视觉相似度分别报告。
- [4K 输出](docs/uhd.md) 记录 --4k、--sharpness 和原生空间采样。4K 交付物在 output/4K/，用 tools/uhd.py 重建，tools/check_uhd.py 生成 [4K 校验](docs/uhd.json)。
- 使用 uv run python -m unittest discover -s tests -v 测试。输出在 output/，拉帘模式额外需要 viewer/Pair.mp4。
- [渲染加速](docs/performance.md) 记录 CUDA 可选依赖、NVENC、一次渲染双输出及实测。对照原 CPU 像素时用 --device cpu，GPU 回归测试设置 BOSSFX_TEST_CUDA=1。
- 泛式版对照从原片 01:53.000 起取 5.20 秒，30 fps 重帧到 60 fps，与永恒超验统辖矩阵-预览.mp4 各取第 390 至 929 行上下拼接。两份输入均为 1080p，成片在 output/4K/永恒超验统辖矩阵-同步对比.mp4。
- README 和 4K 文档使用 docs/media/ 里的预览图、动图及 [samples-v1 发布附件](https://github.com/black-zero358/metatron-title/releases/tag/samples-v1)。公开链接不得指向本地 output/。打包时包含预览图，MOV、MP4 和序列包单独发布。
- [Web 编辑器](docs/web.md) 源码在 web/，pnpm build 用 uv 提取帧表、星芒和字形，pnpm test:web 测试。根目录 index.html 仍是原播放对照工具。
- 通过 Cloudflare 插件向 Pages 项目 metatron-title 直接上传，仅发布 .work/web/public.json 列出的 .work/web/dist/ 文件。不要上传本机服务、口令和任务目录。
- 网页快速模式为 Canvas 重绘、PNG 编码 MOV。本机 Python 模式由 tools/web_render.py 在 127.0.0.1 调用 render.py --device cpu，透明 MOV 用 QTRLE。pnpm test:native 验证实际下载和 CLI 像素，追加 --full 复核整片。
- 浏览器默认校验 samples-v1 发布附件或运行原版 bossfx，按 docs/web.md 用 pnpm test:release --full --render 复核。区分发布原件、解码像素和独立重算，禁止将近似结果当成母版。
- Rust 快速模式与本机 Rust 共享渲染和 QTRLE 编码。在 pnpm install 后安装 wasm32-unknown-unknown 目标，先 pnpm build:rust 生成 .work/ 依赖，再 cargo test --manifest-path rust/Cargo.toml --release。pnpm test:wasm --full 检查静态站和本机 Rust 的整片一致性。原 Python 拟合模型单独验证。
