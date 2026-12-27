# 渲染加速与复测

本机 RTX 3050 Laptop GPU（4 GB）已通过 CUDA 计算和 NVENC 编码测试。渲染器只依赖项目代码和 assets，不读取原片或旧版成片。默认 60 fps，帧号、锐度、采样尺寸和透明 MOV 格式不变。

## 一次绘制，两份输出

```powershell
uv run --extra cuda render.py --4k --title "永恒超验统辖矩阵" -o output/4K/Custom.mov --preview output/4K/Custom.mp4
```

只要预览时用 `-o output/4K/Custom.mp4`。只要透明 MOV 可去掉 `--preview` 及其文件名。另加 `--png-dir 目录` 可输出同批透明 PNG。所有导出共用一份帧数据。

- 新环境可用 `uv sync --locked --extra cuda` 安装 CuPy、运行时和 cuBLAS。已安装时直接执行 `uv run render.py` 即可。仅执行 `uv sync --locked` 会移除可选依赖，下次用 `--extra cuda` 恢复。
- `--device auto` 默认优先 CUDA。缺依赖、驱动不可用或 GPU 运算失败时提示并用 CPU 重算当前步骤，后续沿用 CPU。指定 `--device cuda` 后，调用 GPU 失败会报错。强制纯 CPU 用 `--device cpu`，此时默认 MP4 也用 x264。
- `--encoder auto` 在输出 MP4 前按目标分辨率试编码一帧。失败时选 x264。可独立指定 `--encoder nvenc` 或 `--encoder x264`。编码过程中发生故障时会中止该输出。MP4 为深蓝底、有损 H.264，MOV 始终使用无损 QTRLE 直通 ARGB。
- `tools/uhd.py` 接受两项选择，`tools/cache.py` 接受 `--device`，`tools/assemble.py` 接受 `--encoder`。Python 接口为保持原有像素结果，`Title()` 默认 CPU，需要加速可传 `Title(device="auto")`。

## 加速范围

[bossfx/material.py](../bossfx/material.py) 为折射、曝光和笔画衰减共用同一套特征和四层矩阵计算。CUDA 每批最多 131072 个像素，每个渲染实例的 CuPy 内存池上限 1 GiB。下表测试期间各帧结束时记录到的最大池容量为 682 MiB，显卡驱动、上下文和编码器另占显存。第一次使用可能需要编译，内核缓存在项目的 `.work/`。

默认标题在 F013–034 使用折射，F044–073 和 F065–281 还会按原时间线使用曝光和衰减拟合。自定义标题只用折射拟合，后续光效主要在 CPU 上运行。字形、模糊、星芒等仍由 CPU 处理。CPU 路径也优化了特征排列、透明度转换、光线缓存和预览合成。

## 本机实测

[4K 逐帧计时与误差](performance.csv) 对比优化前的 fb20c47 和优化后的 CUDA 模式。每个标题复用一个 Title 实例，按表中次序各渲染一次。用 perf_counter 包围 frame(n)，两次均启用 cProfile、OpenCV 3 线程、OpenBLAS 2 线程。包含首帧设备初始化和数据回传，已存在 CUDA 编译缓存。排除字体初始化、文件读写及编码。不同帧耗时差距较大，整片加速比需要单独测量。

| 4K 场景 | 原版 CPU | 优化后 | 加速 |
| --- | ---: | ---: | ---: |
| 默认标题 12 帧合计 | 114.83 秒 | 29.37 秒 | 3.91 倍 |
| 永恒超验统辖矩阵 6 帧合计 | 34.62 秒 | 13.40 秒 | 2.58 倍 |
| 以上 18 帧合计 | 149.44 秒 | 42.77 秒 | 3.49 倍 |
| 默认标题 F022 折射 | 13.68 秒 | 1.45 秒 | 9.43 倍 |
| 默认标题 F069 闪光衰减 | 19.43 秒 | 5.06 秒 | 3.84 倍 |
| 中文标题 F018 折射 | 15.62 秒 | 2.59 秒 | 6.03 倍 |
| 中文标题 F257 退场 | 2.42 秒 | 2.10 秒 | 1.15 倍 |

- 4K 18 帧对比原版 CPU 渲染，BGRA 和深蓝底合成后的最大通道差均为 1/255。CPU 和 CUDA 的浮点舍入可能不同。中文 F017–019 同时输出 MOV、PNG、NVENC MP4，MOV 解码后与同步生成的 PNG 全通道完全一致。
- 1080p 默认标题从 F-12 到 F299 全部 312 帧与旧版透明 PNG 对照，BGRA 共 2918 个通道值相差 1，其余一致。完全透明像素无残色。MOV 逐帧解码后与旧版 PNG 的差值统计和编码前一致。MOV 和 NVENC MP4 都是 312 帧，PTS 从零按 1/60 秒递增。
- 优化后 CPU 路径抽测 1080p 的 F004、015、032、041、045、069、090、135、136、246、275、291，均与旧版透明 PNG 完全一致。另测 x264 预览 F038–041，时间戳连续。

## 复测

```powershell
$env:BOSSFX_TEST_CUDA = '1'
uv run --extra cuda python -m unittest discover -s tests -v
Remove-Item Env:BOSSFX_TEST_CUDA
uv run --extra cuda render.py --4k --device cuda --start 17 --end 20 --title "永恒超验统辖矩阵" --png-dir .work/check/png -o .work/check/title.mov --preview .work/check/title.mp4
uv run render.py --4k --device cpu --start 17 --end 20 --title "永恒超验统辖矩阵" -o .work/check/cpu.mov
```

未启用 BOSSFX_TEST_CUDA 时会跳过需要实际显卡的对照测试。命令行进度时间包含启动和输出开销。要单独计时可在 Python 中初始化 `fx = Title(resolution="4k", device="cuda")`，然后依次对 [表中](performance.csv) 的帧调用 `fx.frame(n)`。中文组另传 `title="永恒超验统辖矩阵"`。
