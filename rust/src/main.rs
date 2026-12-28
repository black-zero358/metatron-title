//! Native command line. The web worker uses the library directly.
use metatron::{mov::Movie, Engine, Layer, Options, END, START, SUBTITLE, TITLE};
use std::fs::{self, File};
use std::io::{Seek, Write};
use std::path::{Path, PathBuf};
use std::process::{Command, ExitCode, Stdio};
use std::time::Instant;

const HELP: &str = r#"metatron [选项] [-o 输出文件]

按 60 fps 绘制透明标题。F000 对应原片 01:50.000。

  --title 文字           主标题，最多 64 个单行字符
  --subtitle 文字        横线下的副标题，最多 64 个单行字符
  --no-subtitle          隐藏副标题
  --no-line              关闭水平线和中央十字星
  --no-lights            关闭散布的星芒
  --no-burst             关闭大范围曝光闪光
  --layer 图层           title 主效果（默认），caption 底部双行，shade 底衬
                         both 主效果和双行，all 全部图层
  --4k                   3840×2160，默认 1920×1080
  -r, --resolution 尺寸  1080p 或 4k
  --sharpness 数值       字形锐度 0 到 2，1080p 默认 0，4K 默认 1
  --start 帧号           起始帧，包含，默认 -12
  --end 帧号             结束帧，不包含，默认 300
  --frame 帧号           单帧透明 PNG，范围 -12 到 299
  -o, --output 路径      透明 MOV、深蓝底 MP4（需 FFmpeg 的 libx264）或单帧 PNG
  -h, --help             显示帮助

默认写入 output/，4K 写入 output/4K/。视频名为 Custom.mov，单帧按原片绝对帧号命名。

  metatron --title "寒霜之主" --subtitle "永恒的守望者" -o output/Title.mov
  metatron --4k --frame 135 -o output/4K/Still.png
  metatron --start 40 --end 46 -o output/Preview.mp4"#;

type Result<T> = std::result::Result<T, Box<dyn std::error::Error>>;

#[derive(PartialEq)]
enum Format {
    Mov,
    Png,
    Mp4,
}

struct Job {
    options: Options,
    title: String,
    subtitle: String,
    layer: Layer,
    start: i32,
    end: i32,
    output: PathBuf,
    format: Format,
}

fn parse(args: impl IntoIterator<Item = String>) -> Result<Option<Job>> {
    let mut options = Options::default();
    let mut title = TITLE.to_owned();
    let mut subtitle = SUBTITLE.to_owned();
    let mut hide_subtitle = false;
    let mut layer = Layer::Title;
    let (mut start, mut end, mut frame) = (None, None, None);
    let (mut output, mut sharpness) = (None, None);
    let mut args = args.into_iter();
    while let Some(arg) = args.next() {
        let (name, mut inline) = arg
            .split_once('=')
            .map_or((arg.as_str(), None), |(k, v)| (k, Some(v)));
        let mut value = || {
            inline
                .take()
                .map(str::to_owned)
                .or_else(|| {
                    args.next()
                        .filter(|s| !s.starts_with("--") && s != "-o" && s != "-r" && s != "-h")
                })
                .ok_or_else(|| format!("{name} 缺少参数"))
        };
        let number = |s: String| s.parse::<i32>().map_err(|_| format!("{name} 需要整数帧号"));
        match name {
            "-h" | "--help" => return Ok(None),
            "--title" => title = value()?,
            "--subtitle" => subtitle = value()?,
            "--no-subtitle" => hide_subtitle = true,
            "--no-lights" => options.lights = false,
            "--no-line" => options.line = false,
            "--no-burst" => options.burst = false,
            "--layer" => {
                layer = match value()?.as_str() {
                    "title" => Layer::Title,
                    "caption" => Layer::Caption,
                    "shade" => Layer::Shade,
                    "both" => Layer::Both,
                    "all" => Layer::All,
                    _ => return Err("--layer 可选 title、caption、shade、both 或 all".into()),
                }
            }
            "--4k" => options.width = 3840,
            "-r" | "--resolution" => {
                options.width = match value()?.to_ascii_lowercase().as_str() {
                    "4k" => 3840,
                    "1080p" => 1920,
                    _ => return Err("--resolution 可选 1080p 或 4k".into()),
                }
            }
            "--sharpness" => {
                sharpness = Some(
                    value()?
                        .parse::<f32>()
                        .map_err(|_| "--sharpness 需要数值")?,
                )
            }
            "--start" => start = Some(number(value()?)?),
            "--end" => end = Some(number(value()?)?),
            "--frame" => frame = Some(number(value()?)?),
            "-o" | "--output" => output = Some(PathBuf::from(value()?)),
            _ => return Err(format!("未知选项 {arg}，请用 --help 查看用法").into()),
        }
        if inline.is_some() {
            return Err(format!("{name} 不接受参数").into());
        }
    }
    let uhd = options.width == 3840;
    options.sharpness = sharpness.unwrap_or(if uhd { 1. } else { 0. });
    if !(0.0..=2.0).contains(&options.sharpness) {
        return Err("--sharpness 须在 0 到 2 之间".into());
    }
    if hide_subtitle {
        subtitle.clear();
    }
    let (start, end) = match frame {
        Some(_) if start.is_some() || end.is_some() => {
            return Err("--frame 不能与 --start 或 --end 同用".into())
        }
        Some(n) if (START..END).contains(&n) => (n, n + 1),
        Some(_) => return Err(format!("有效帧号为 {START} 到 {}", END - 1).into()),
        None => (start.unwrap_or(START), end.unwrap_or(END)),
    };
    if start < START || start >= end || end > END {
        return Err(format!("有效范围为 {START} ≤ --start < --end ≤ {END}").into());
    }
    let output = output.unwrap_or_else(|| {
        let dir = Path::new(if uhd { "output/4K" } else { "output" });
        match frame {
            Some(n) => dir.join(format!("Frame-{:05}.png", 6600 + n)),
            None => dir.join("Custom.mov"),
        }
    });
    let suffix = output
        .extension()
        .and_then(|s| s.to_str())
        .unwrap_or("")
        .to_ascii_lowercase();
    let format = match (frame.is_some(), suffix.as_str()) {
        (true, "png") => Format::Png,
        (true, _) => return Err("--frame 需要 .png 输出路径".into()),
        (false, "mov") => Format::Mov,
        (false, "mp4") => Format::Mp4,
        _ => return Err("视频须为 .mov 或 .mp4，导出单帧 PNG 请指定 --frame".into()),
    };
    Ok(Some(Job {
        options,
        title,
        subtitle,
        layer,
        start,
        end,
        output,
        format,
    }))
}

// Stage in the destination directory so the final rename stays on one volume.
// create_new prevents a stale or concurrent render from being truncated.
fn save(path: &Path, write: impl FnOnce(&Path, File) -> Result<()>) -> Result<()> {
    let target = std::path::absolute(path)?;
    let dir = target.parent().ok_or("请指定输出文件")?;
    fs::create_dir_all(dir)?;
    if target.is_dir() {
        return Err(format!("输出路径是目录 {}", target.display()).into());
    }
    let stamp = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)?
        .as_nanos();
    let temp = dir.join(format!(".metatron-{}-{stamp}.tmp", std::process::id()));
    let file = File::create_new(&temp)?;
    let result = write(&temp, file).and_then(|()| Ok(fs::rename(&temp, target)?));
    if result.is_err() {
        let _ = fs::remove_file(temp);
    }
    result
}

impl Job {
    fn frames(
        &self,
        engine: &mut Engine,
        mut submit: impl FnMut(&[u8]) -> Result<()>,
    ) -> Result<()> {
        let start = Instant::now();
        let count = self.end - self.start;
        for n in self.start..self.end {
            submit(engine.render(n, self.format == Format::Mp4))?;
            let done = n + 1 - self.start;
            if done % 15 == 0 || done == count {
                eprintln!(
                    "F{n:03}  {done}/{count}  {:.1}s",
                    start.elapsed().as_secs_f32()
                );
            }
        }
        Ok(())
    }

    fn render(&self) -> Result<()> {
        let mut engine = Engine::new(&self.title, &self.subtitle, self.options, self.layer)?;
        let width = self.options.width;
        let height = width * 9 / 16;
        eprintln!("{width}×{height}  60 fps  {} 帧", self.end - self.start);
        save(&self.output, |temp, mut file| {
            match self.format {
                #[cfg(target_arch = "wasm32")]
                Format::Png => return Err("PNG 文件输出仅用于本机命令行".into()),
                #[cfg(not(target_arch = "wasm32"))]
                Format::Png => {
                    let mut encoder = png::Encoder::new(&mut file, width as u32, height as u32);
                    encoder.set_color(png::ColorType::Rgba);
                    encoder.set_depth(png::BitDepth::Eight);
                    let mut image = encoder.write_header()?;
                    image.write_image_data(engine.render(self.start, false))?;
                    image.finish()?;
                }
                Format::Mov => {
                    let mut movie = Movie::new(width, height);
                    file.write_all(&movie.header())?;
                    self.frames(&mut engine, |rgba| {
                        file.write_all(&movie.frame(rgba))?;
                        Ok(())
                    })?;
                    file.write_all(&movie.finish())?;
                    file.rewind()?;
                    file.write_all(&movie.header())?;
                }
                Format::Mp4 => {
                    drop(file);
                    return self.mp4(&mut engine, temp, width, height);
                }
            }
            file.sync_all()?;
            Ok(())
        })?;
        println!("{}", self.output.display());
        Ok(())
    }

    fn mp4(&self, engine: &mut Engine, path: &Path, width: usize, height: usize) -> Result<()> {
        let mut child = Command::new("ffmpeg")
            .args(["-v", "error", "-nostdin", "-xerror", "-y", "-f", "rawvideo"])
            .args(["-video_size", &format!("{width}x{height}")])
            .args(["-framerate", "60", "-pixel_format", "rgba"])
            .args(["-i", "pipe:0", "-an"])
            .args([
                "-vf",
                "scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p",
            ])
            .args([
                "-c:v", "libx264", "-threads", "5", "-preset", "fast", "-crf", "14",
            ])
            .args(["-keyint_min", "12", "-sc_threshold", "0"])
            .args(["-g", "12", "-bf", "0"])
            .args(["-colorspace", "bt709", "-color_primaries", "bt709"])
            .args(["-color_trc", "bt709", "-movflags", "+faststart"])
            .args(["-video_track_timescale", "60000", "-f", "mp4"])
            .arg(path)
            .stdin(Stdio::piped())
            .spawn()
            .map_err(|e| format!("MP4 导出无法启动 FFmpeg，请检查 PATH。{e}"))?;
        let mut stdin = child.stdin.take().unwrap();
        let result = self.frames(engine, |rgba| {
            stdin.write_all(rgba)?;
            Ok(())
        });
        drop(stdin);
        let status = child.wait()?;
        if !status.success() || path.metadata()?.len() == 0 {
            return Err(format!("FFmpeg 编码失败（{status}）").into());
        }
        result
    }
}

fn run() -> Result<()> {
    let args = std::env::args_os()
        .skip(1)
        .map(|s| s.into_string().map_err(|_| "参数包含无效的 Unicode 字符"))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    match parse(args)? {
        Some(job) => job.render(),
        None => {
            println!("{HELP}");
            Ok(())
        }
    }
}

fn main() -> ExitCode {
    match run() {
        Ok(()) => ExitCode::SUCCESS,
        Err(error) => {
            eprintln!("metatron  {error}");
            ExitCode::FAILURE
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn job(args: &str) -> Result<Job> {
        parse(args.split_whitespace().map(str::to_owned))?.ok_or_else(|| "unexpected help".into())
    }

    #[test]
    fn cli_defaults_and_overrides() {
        let default = job("").unwrap();
        assert_eq!((default.start, default.end), (-12, 300));
        assert!(default.format == Format::Mov && default.layer == Layer::Title);
        assert_eq!(default.options.sharpness, 0.);
        let still =
            job("--4k --frame=-12 --no-subtitle --subtitle A --no-lights --no-burst --no-line")
                .unwrap();
        assert_eq!(still.output, Path::new("output/4K/Frame-06588.png"));
        assert_eq!(still.options.width, 3840);
        assert_eq!(still.options.sharpness, 1.);
        assert!(still.subtitle.is_empty());
        assert!(!still.options.lights && !still.options.burst && !still.options.line);
        let preview = job("--start 41 --end 46 --title 寒霜之主 --layer all -o x.MP4").unwrap();
        assert!(preview.layer == Layer::All && preview.format == Format::Mp4);
        assert_eq!(preview.title, "寒霜之主");
    }

    #[test]
    fn reject_invalid_jobs() {
        for args in [
            "--start -13",
            "--end 301",
            "--start 46 --end 46",
            "--frame 2147483647",
            "--frame 0 -o x.mov",
            "-o x.png",
            "--frame 0 --start 0",
            "--layer other",
            "--sharpness NaN",
            "--sharpness -0.1",
            "--sharpness 2.1",
            "--title --no-burst",
            "--no-lights=false",
            "--title",
            "--unknown",
        ] {
            assert!(job(args).is_err(), "accepted {args}");
        }
    }

    #[test]
    fn failed_write_preserves_destination() {
        let dir = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join(format!("../.work/cli-save-test-{}", std::process::id()));
        fs::create_dir_all(&dir).unwrap();
        let path = dir.join("already.mov");
        fs::write(&path, b"previous").unwrap();
        let result = save(&path, |_, mut file| {
            file.write_all(b"incomplete")?;
            Err("simulated write failure".into())
        });
        assert!(result.is_err());
        assert_eq!(fs::read(&path).unwrap(), b"previous");
        assert_eq!(fs::read_dir(&dir).unwrap().count(), 1);
        fs::remove_file(&path).unwrap();
        fs::remove_dir(dir).unwrap();
    }
}
