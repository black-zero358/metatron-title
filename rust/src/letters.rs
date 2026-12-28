//! Rasterize the same font bytes on every platform; never sample a browser canvas.
use crate::{Mask, SUBTITLE, TITLE};
use ab_glyph_rasterizer::{point, Point, Rasterizer};
use ttf_parser::{Face, OutlineBuilder};

fn unpack(data: &[u8]) -> Vec<u8> {
    miniz_oxide::inflate::decompress_to_vec_zlib(data).expect("built-in font data")
}

fn original(data: &[u8]) -> Mask {
    let dim = |i| u32::from_le_bytes(data[i..i + 4].try_into().unwrap()) as usize;
    Mask {
        width: dim(0),
        height: dim(4),
        data: unpack(&data[8..]),
    }
}

struct Path<'a> {
    raster: &'a mut Rasterizer,
    origin: Point,
    scale: Point,
    last: Point,
    start: Point,
}
impl Path<'_> {
    fn map(&self, x: f32, y: f32) -> Point {
        point(
            self.origin.x + x * self.scale.x,
            self.origin.y - y * self.scale.y,
        )
    }
}
impl OutlineBuilder for Path<'_> {
    fn move_to(&mut self, x: f32, y: f32) {
        self.start = self.map(x, y);
        self.last = self.start;
    }
    fn line_to(&mut self, x: f32, y: f32) {
        let p = self.map(x, y);
        self.raster.draw_line(self.last, p);
        self.last = p;
    }
    fn quad_to(&mut self, x1: f32, y1: f32, x: f32, y: f32) {
        let p = self.map(x, y);
        self.raster.draw_quad(self.last, self.map(x1, y1), p);
        self.last = p;
    }
    fn curve_to(&mut self, x1: f32, y1: f32, x2: f32, y2: f32, x: f32, y: f32) {
        let p = self.map(x, y);
        self.raster
            .draw_cubic(self.last, self.map(x1, y1), self.map(x2, y2), p);
        self.last = p;
    }
    fn close(&mut self) {
        self.raster.draw_line(self.last, self.start);
        self.last = self.start;
    }
}

fn typeset(
    faces: &[Face],
    text: &str,
    height: usize,
    limit: usize,
    stretch: f32,
) -> Result<Mask, String> {
    let (mut left, mut top, mut right, mut bottom) = (f32::MAX, f32::MIN, f32::MIN, f32::MAX);
    let mut x = 0.;
    let mut glyphs = vec![];
    for ch in text.chars() {
        let (face, id) = faces
            .iter()
            .find_map(|face| face.glyph_index(ch).map(|id| (face, id)))
            .ok_or_else(|| format!("内置字库缺少「{ch}」，请换字或选用网页快速模式。"))?;
        let em = face.units_per_em() as f32;
        if let Some(b) = face.glyph_bounding_box(id) {
            left = left.min(x + b.x_min as f32 / em);
            right = right.max(x + b.x_max as f32 / em);
            top = top.max(b.y_max as f32 / em);
            bottom = bottom.min(b.y_min as f32 / em);
            glyphs.push((face, id, x, em));
        }
        x += face.glyph_hor_advance(id).unwrap_or_default() as f32 / em;
    }
    if glyphs.is_empty() {
        return Ok(Mask::default());
    }
    let sy = (height - 1) as f32 / (top - bottom);
    let sx = (sy * stretch).min((limit - 1) as f32 / (right - left));
    let width = (((right - left) * sx).ceil() as usize + 1).min(limit);
    let mut raster = Rasterizer::new(width, height);
    for (face, id, pos, em) in glyphs {
        let mut path = Path {
            raster: &mut raster,
            origin: point(0.5 + (pos - left) * sx, 0.5 + top * sy),
            scale: point(sx / em, sy / em),
            last: point(0., 0.),
            start: point(0., 0.),
        };
        face.outline_glyph(id, &mut path);
    }
    let mut data = vec![0; width * height];
    raster.for_each_pixel(|i, a| data[i] = (a * 255. + 0.5) as u8);
    Ok(Mask {
        width,
        height,
        data,
    })
}

fn paste(dst: &mut Mask, mask: Mask, y: usize) {
    let x = (dst.width - mask.width) / 2;
    for row in 0..mask.height {
        let i = (row + y) * dst.width + x;
        dst.data[i..i + mask.width]
            .copy_from_slice(&mask.data[row * mask.width..(row + 1) * mask.width]);
    }
}

// Optional CJK data is a separate, content-addressed asset in the browser.
#[cfg(target_arch = "wasm32")]
thread_local! {
    static CJK: std::cell::RefCell<Vec<u8>> = const { std::cell::RefCell::new(Vec::new()) };
}

#[cfg(target_arch = "wasm32")]
#[no_mangle]
pub extern "C" fn font_data(length: usize) -> *mut u8 {
    assert!(length <= 4 * 1024 * 1024);
    CJK.with_borrow_mut(|data| {
        data.resize(length, 0);
        data.as_mut_ptr()
    })
}

#[cfg(target_arch = "wasm32")]
fn chinese() -> Result<Vec<u8>, String> {
    CJK.with_borrow(|buf| {
        miniz_oxide::inflate::decompress_to_vec_zlib_with_limit(buf, 16 * 1024 * 1024)
            .map_err(|_| "中文字库加载失败，请重新加载页面。".to_owned())
    })
}

#[cfg(not(target_arch = "wasm32"))]
fn chinese() -> Result<Vec<u8>, String> {
    Ok(unpack(include_bytes!("../../.work/rust/serif.bin")))
}

pub fn masks(
    title: &str,
    sub: &str,
    s: usize,
    show_title: bool,
    caption: bool,
) -> Result<(Mask, Mask, Mask), String> {
    let mut bytes = Vec::new();
    if title != TITLE || (!sub.is_empty() && sub != SUBTITLE) || (caption && sub != SUBTITLE) {
        bytes.push(unpack(include_bytes!("../../.work/rust/latin.z")));
        if !title.is_ascii() || !sub.is_ascii() {
            bytes.push(chinese()?);
        }
    }
    let faces: Vec<_> = bytes
        .iter()
        .map(|data| Face::parse(data, 0).map_err(|_| "内置字库无法解析，请重新加载。"))
        .collect::<Result<_, _>>()?;
    let main = if !show_title {
        Mask::default()
    } else if title == TITLE {
        original(if s == 1 {
            include_bytes!("../../.work/rust/main1.z")
        } else {
            include_bytes!("../../.work/rust/main2.z")
        })
    } else {
        let sample = 2 * s;
        let mut plane = Mask::new(1920 * sample, 240 * sample);
        let stretch = if title.chars().any(|ch| ch as u32 > 255) {
            0.96
        } else {
            0.66
        };
        paste(
            &mut plane,
            typeset(&faces, title, 150 * sample, 1842 * sample, stretch)?,
            31 * sample,
        );
        plane
    };
    let sub_mask = if !show_title || sub.trim().is_empty() {
        Mask::default()
    } else if sub == SUBTITLE {
        original(if s == 1 {
            include_bytes!("../../.work/rust/subtitle1.z")
        } else {
            include_bytes!("../../.work/rust/subtitle2.z")
        })
    } else {
        typeset(&faces, sub, 39 * s, 1480 * s, 1.)?
    };
    let low = if !caption {
        Mask::default()
    } else if title == TITLE && sub == SUBTITLE {
        original(if s == 1 {
            include_bytes!("../../.work/rust/caption1.z")
        } else {
            include_bytes!("../../.work/rust/caption2.z")
        })
    } else {
        let mut mask = Mask::new(1500 * s, 68 * s);
        for (text, h, y) in [(title, 35 * s, 39 * s), (sub, 16 * s, 11 * s)] {
            paste(
                &mut mask,
                typeset(&faces, text, h, 1460 * s, 1.)?,
                y - h / 2,
            );
        }
        mask
    };
    Ok((main, sub_mask, low))
}
