//! Deterministic CPU renderer. The native binary and the Web Worker both call Engine::render.
mod layers;
mod letters;
pub mod mov;
mod optics;
#[cfg(target_arch = "wasm32")]
mod wasm;

pub const TITLE: &str = include_str!("../../.work/rust/title.txt");
pub const SUBTITLE: &str = include_str!("../../.work/rust/subtitle.txt");
pub const START: i32 = -12;
pub const END: i32 = 300;

#[derive(Default)]
pub struct Mask {
    pub width: usize,
    pub height: usize,
    pub data: Vec<u8>,
}
impl Mask {
    fn new(width: usize, height: usize) -> Self {
        Self {
            width,
            height,
            data: vec![0; width * height],
        }
    }
}

#[derive(Clone, Copy)]
pub struct Frame {
    pub n: i32,
    pub zoom: f32,
    pub split: f32,
    pub flare: f32,
    pub white: f32,
    pub shine: f32,
    pub line: f32,
    pub reach: f32,
    pub sub: f32,
    pub caption: f32,
    pub shade: f32,
    pub radius: f32,
    pub softness: f32,
    pub y: f32,
}
fn sample(n: i32) -> Frame {
    let table: &[u8; 312 * 13 * 4] = include_bytes!("../../.work/rust/frames.bin");
    let mut a = [0.; 13];
    for (i, value) in a.iter_mut().enumerate() {
        let off = ((n - START) as usize * 13 + i) * 4;
        *value = f32::from_le_bytes(table[off..off + 4].try_into().unwrap());
    }
    let [zoom, split, flare, white, shine, line, reach, sub, caption, shade, radius, softness, y] =
        a;
    Frame {
        n,
        zoom,
        split,
        flare,
        white,
        shine,
        line,
        reach,
        sub,
        caption,
        shade,
        radius,
        softness,
        y,
    }
}

#[derive(Clone, Copy)]
pub struct Options {
    pub width: usize,
    pub sharpness: f32,
    pub lights: bool,
    pub burst: bool,
    pub line: bool,
    pub reference: bool,
}
impl Default for Options {
    fn default() -> Self {
        Self {
            width: 1920,
            sharpness: 0.,
            lights: true,
            burst: true,
            line: true,
            reference: true,
        }
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Layer {
    Title,
    Caption,
    Shade,
    Both,
    All,
}
pub struct Engine {
    optics: Option<optics::Optics>,
    main: Mask,
    sub: Mask,
    low: Mask,
    rgba: Vec<u8>,
    width: usize,
    shade: Option<layers::Veil>,
    background: Vec<u8>,
}
impl Engine {
    pub fn new(
        title: &str,
        subtitle: &str,
        mut options: Options,
        layer: Layer,
    ) -> Result<Self, String> {
        let width = options.width;
        if !matches!(width, 1920 | 3840) || !(0.0..=2.0).contains(&options.sharpness) {
            return Err("分辨率或锐度超出范围".into());
        }
        if title.trim().is_empty()
            || [title, subtitle]
                .iter()
                .any(|t| t.chars().count() > 64 || t.chars().any(char::is_control))
        {
            return Err("请填写主标题，主副标题各限 64 个单行字符。".into());
        }
        let s = width / 1920;
        options.reference = title == TITLE;
        let show_title = matches!(layer, Layer::Title | Layer::Both | Layer::All);
        let caption = matches!(layer, Layer::Caption | Layer::Both | Layer::All);
        let (main, sub, low) = letters::masks(title, subtitle, s, show_title, caption)?;
        let optics = show_title.then(|| optics::Optics::new(&options, &main));
        let shade = matches!(layer, Layer::Shade | Layer::All).then(|| layers::Veil::new(s));
        Ok(Self {
            optics,
            main,
            sub,
            low,
            rgba: vec![0; width * 1080 * s * 4],
            width,
            shade,
            background: vec![],
        })
    }
    fn foreground(&mut self, f: &Frame) {
        let s = self.width / 1920;
        self.rgba.fill(0);
        if let Some(optics) = self.optics.as_mut() {
            optics.render(f, &self.main, &self.sub, &self.low, &mut self.rgba);
        } else if f.caption > 0. && self.low.width > 0 {
            layers::caption(&mut self.rgba, &self.low, f.caption, s);
        }
    }
    pub fn render(&mut self, n: i32, background: bool) -> &[u8] {
        assert!((START..END).contains(&n));
        let f = sample(n);
        self.foreground(&f);
        let s = self.width / 1920;
        if let Some(veil) = &self.shade {
            if f.shade > 0. {
                veil.apply(&mut self.rgba, f.shade, s)
            }
        }
        if background {
            if self.background.is_empty() {
                self.background = layers::neutral(s)
            }
            layers::flatten(&mut self.rgba, &self.background);
        }
        &self.rgba
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn seeking_across_the_hold_never_leaks_a_previous_frame() {
        let mut engine = Engine::new(TITLE, SUBTITLE, Options::default(), Layer::Title).unwrap();
        let held = engine.render(135, false).to_vec();
        assert!(held.as_chunks::<4>().0.iter().any(|p| p[3] > 220));
        for n in [17, 41, 45, 257] {
            let pixels = engine.render(n, false);
            assert!(pixels.as_chunks::<4>().0.iter().any(|p| p[3] > 0));
            assert!(pixels
                .as_chunks::<4>()
                .0
                .iter()
                .all(|p| p[3] > 0 || *p == [0; 4]));
            assert!(engine.render(135, false) == held);
        }
        assert!(engine
            .render(0, true)
            .as_chunks::<4>()
            .0
            .iter()
            .all(|p| p[3] == 255));
        for n in [START, 3, 292, END - 1] {
            assert!(engine.render(n, false).iter().all(|v| *v == 0))
        }
    }

    #[test]
    fn invalid_options_and_missing_glyphs_are_reported() {
        let make = |title, sharpness| {
            Engine::new(
                title,
                "",
                Options {
                    sharpness,
                    ..Options::default()
                },
                Layer::Title,
            )
        };
        assert!(make("", 0.).is_err());
        assert!(make("X", f32::NAN).is_err());
        assert!(make("🦕", 0.).is_err());
    }
}
