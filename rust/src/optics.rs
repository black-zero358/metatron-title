//! Display-referred optics shared by the CLI and the browser.
//!
//! Pixel centres and all model coefficients are in the 1920×1080 design space.
//! Only the 320..960 optical band is worked on, in premultiplied BGRA. The
//! destination is **straight RGBA**. Transparent pixels always have zero RGB.
use crate::{Frame, Mask, Options};
use libm::{cosf, expf, powf, sinf};

mod burst;
mod film;
mod filters;
mod prism;
mod stars;

use filters::{blur, gaussian, sample};

type Pixel = [f32; 4];
const CLEAR: Pixel = [0.; 4];
const WHITE: [f32; 3] = [1.; 3];

#[inline]
fn sat(x: f32) -> f32 {
    x.clamp(0., 1.)
}

#[inline]
fn sq(x: f32) -> f32 {
    x * x
}

#[inline]
fn ease(x: f32) -> f32 {
    let s = sat(x);
    s * s * (3. - 2. * s)
}

fn ramp(n: i32, keys: &[(i32, f32)]) -> f32 {
    for w in keys.windows(2) {
        let [(a, lo), (b, hi)] = [w[0], w[1]];
        if n <= b {
            return lo + (hi - lo) * (n - a).max(0) as f32 / (b - a) as f32;
        }
    }
    keys.last().unwrap().1
}

fn floats(bytes: &[u8]) -> Vec<f32> {
    bytes
        .as_chunks::<4>()
        .0
        .iter()
        .map(|v| f32::from_le_bytes(*v))
        .collect()
}

#[inline]
fn mix(a: Pixel, b: Pixel, w: f32) -> Pixel {
    std::array::from_fn(|i| a[i] + (b[i] - a[i]) * w)
}

#[inline]
fn over(dst: &mut Pixel, src: Pixel) {
    let k = 1. - src[3];
    for i in 0..4 {
        dst[i] = src[i] + k * dst[i];
    }
}

#[inline]
fn pigment(dst: &mut Pixel, color: [f32; 3], alpha: f32) {
    over(
        dst,
        [color[0] * alpha, color[1] * alpha, color[2] * alpha, alpha],
    );
}

#[inline]
fn spectral(b: f32, g: f32, r: f32) -> Pixel {
    [b, g, r, b.max(g).max(r)]
}

#[inline]
fn screen(dst: &mut Pixel, src: Pixel) {
    for i in 0..4 {
        dst[i] += (1. - dst[i]) * src[i];
    }
}

#[derive(Clone, Copy)]
struct Grid {
    w: usize,
    h: usize,
    s: f32,
    // Absolute row of this cropped strip on the output grid.
    top: usize,
}

impl Grid {
    fn new(width: usize) -> Self {
        Self {
            w: width,
            h: width / 3,
            s: width as f32 / 1920.,
            top: width / 6,
        }
    }

    fn crop(self, y: usize, h: usize) -> Self {
        Self {
            top: self.top + y,
            h,
            ..self
        }
    }

    fn index(self, child: Grid) -> std::ops::Range<usize> {
        let start = (child.top - self.top) * self.w;
        start..start + child.w * child.h
    }

    #[inline]
    fn x(self, i: usize) -> f32 {
        (i as f32 + 0.5) / self.s
    }

    #[inline]
    fn y(self, j: usize) -> f32 {
        ((j + self.top) as f32 + 0.5) / self.s
    }

    fn row(self, y: f32) -> usize {
        ((y * self.s - self.top as f32) as usize).min(self.h)
    }
}

pub struct Optics {
    cfg: Options,
    width_ratio: f32,
    ink_bounds: Option<(usize, usize)>,
    band: Vec<Pixel>,
    held: Option<(i32, Grid, Vec<Pixel>)>,
    flare: burst::Flare,
    film: film::Film,
}

impl Optics {
    pub fn new(opt: &Options, main: &Mask) -> Self {
        let mut x0 = main.width;
        let mut x1 = 0;
        let mut y0 = main.height;
        let mut y1 = 0;
        if main.width > 0 {
            for (y, row) in main.data.chunks_exact(main.width).enumerate() {
                // Exclude antialiasing noise from the near-field lens width.
                if let Some(x) = row.iter().position(|&c| c > 38) {
                    x0 = x0.min(x);
                    x1 = x1.max(row.iter().rposition(|&c| c > 38).unwrap());
                    y0 = y0.min(y);
                    y1 = y;
                }
            }
        }
        let width_ratio = if opt.reference || main.width == 0 {
            1.
        } else {
            (x1.saturating_sub(x0) as f32 * 1920. / (1842. * main.width as f32)).clamp(0.18, 1.)
        };
        let g = Grid::new(opt.width);
        Self {
            cfg: *opt,
            width_ratio,
            ink_bounds: (y0 <= y1 && main.width > 0).then_some((y0, y1)),
            band: vec![CLEAR; g.w * g.h],
            held: None,
            flare: burst::Flare::default(),
            film: film::Film::new(),
        }
    }

    pub fn render(&mut self, f: &Frame, main: &Mask, sub: &Mask, low: &Mask, rgba: &mut [u8]) {
        let opt = self.cfg;
        let g = Grid::new(opt.width);
        if f.n >= 292 {
            return;
        }
        if (4..292).contains(&f.n) {
            self.band.fill(CLEAR);
            let reverse = (39..=43).contains(&f.n);
            if opt.burst && reverse {
                self.flare.draw(&mut self.band, g, f, self.width_ratio);
            }
            if let Some(bounds) = self.ink_bounds.filter(|_| f.zoom > 0.) {
                self.title(main, bounds, g, f);
            }
            if opt.burst && !reverse && (31..=85).contains(&f.n) {
                self.flare.draw(&mut self.band, g, f, self.width_ratio);
            }
            if opt.lights {
                stars::draw(&mut self.band, g, f.n);
            }
            if opt.line && f.line > 0. {
                burst::ruler(&mut self.band, g, f);
            }
            if sub.width > 0 && f.sub > 0. {
                stamp(&mut self.band, g, sub, f.sub);
            }
            let start = g.top * g.w * 4;
            straight(&self.band, &mut rgba[start..start + self.band.len() * 4]);
        }
        if low.width > 0 && f.caption > 0. {
            crate::layers::caption(rgba, low, f.caption, opt.width / 1920);
        }
    }

    fn title(&mut self, main: &Mask, bounds: (usize, usize), g: Grid, f: &Frame) {
        // Hold caches bare film only. Stars, ruler, subtitles, sharpness and
        // moving wipe remain independent. Seeking cannot change the result.
        let material = match f.n {
            122..=241 => 150,
            242..=284 => 242,
            _ => f.n,
        };
        let cache = f.n >= 122;
        let opt = self.cfg;
        let zoom = f.zoom;
        let k = zoom * g.w as f32 / main.width as f32;
        let cy = (main.height as f32 - 1.) * 0.5;
        let margin = if (39..=88).contains(&f.n) {
            112.
        } else if f.n <= 31 {
            75.
        } else {
            40.
        };
        let y_at = |y: usize| 660. + (y as f32 - cy) * k / g.s;
        let start = g.row(y_at(bounds.0) - margin);
        let end = g.row(y_at(bounds.1) + margin);
        if end <= start {
            return;
        }
        let roi = g.crop(start, end - start);
        let dst = &mut self.band[g.index(roi)];
        let cached = self.held.as_ref().is_some_and(|(n, _, _)| *n == material);
        if !cached && cache {
            self.held = None;
        }
        let base = if !cached || opt.sharpness > 0. {
            filters::project(main, roi, k)
        } else {
            Vec::new()
        };

        if cached {
            let (_, region, pixels) = self.held.as_ref().unwrap();
            debug_assert_eq!(region.h, roi.h);
            dst.copy_from_slice(pixels);
        } else {
            if (39..=43).contains(&material) {
                film::reverse(dst, &base, roi, material, opt.sharpness);
            } else if material >= 31 {
                self.film.coat(dst, &base, roi, material, f.shine);
            }
            if material <= 34 {
                prism::shattered(dst, &base, roi, f, opt.reference, opt.sharpness);
            }
            if cache {
                self.held = Some((material, roi, dst.to_vec()));
            }
        }
        if f.n >= 242 || opt.sharpness > 0. {
            film::resolve(dst, &base, roi, f, opt.sharpness);
        }
        if (13..=31).contains(&f.n) {
            prism::ridges(dst, &base, roi, f.n);
        }
    }
}

fn stamp(layer: &mut [Pixel], g: Grid, mask: &Mask, alpha: f32) {
    let x0 = ((g.w - mask.width) as f32 * 0.5).round_ties_even() as usize;
    let y0 = (828.5 * g.s - mask.height as f32 * 0.5).round_ties_even() as usize - g.top;
    for (j, row) in mask.data.chunks_exact(mask.width).enumerate() {
        for (dst, &v) in layer[(j + y0) * g.w + x0..].iter_mut().zip(row) {
            if v != 0 {
                pigment(dst, WHITE, v as f32 * (alpha / 255.));
            }
        }
    }
}

fn straight(layer: &[Pixel], out: &mut [u8]) {
    for (&[b, g, r, a], pixel) in layer.iter().zip(out.as_chunks_mut::<4>().0.iter_mut()) {
        if a < 0.5 / 255. {
            continue;
        }
        let k = 255. / a;
        pixel[0] = (r * k + 0.5) as u8;
        pixel[1] = (g * k + 0.5) as u8;
        pixel[2] = (b * k + 0.5) as u8;
        pixel[3] = (a * 255. + 0.5) as u8;
    }
}
