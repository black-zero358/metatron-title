//! F004–012 use two fitted six-channel ribbons for each reflection.
//! Later glints follow the same event list with analytic diffraction profiles.
use super::*;

const EVENTS: &[u8] = include_bytes!("../../../.work/optics/events.bin");
const STARS: &[u8] = include_bytes!("../../../.work/optics/stars.bin");
const EVENT_SIZE: usize = 11 + 78;

struct Star<'a> {
    x: f32,
    y: f32,
    rx: f32,
    ry: f32,
    mat: u8,
    seed: f32,
    ramp: &'a [u8],
    left: usize,
    top: usize,
    w: usize,
    h: usize,
}

impl Star<'_> {
    fn reflection(&self, dst: &mut [Pixel], g: Grid, keys: &[u8]) {
        let coeff = floats(keys);
        let knots: [f32; 31] = std::array::from_fn(|i| {
            let t = i as f32 / 15. - 1.;
            t.signum() * powf(t.abs(), 1.6) * 1.2
        });
        let ink = self.mat == b'k';
        let interp = |pos: f32, offset: usize| -> [f32; 6] {
            let i = knots.partition_point(|&p| p < pos).clamp(1, 30) - 1;
            let f = sat((pos - knots[i]) / (knots[i + 1] - knots[i]));
            std::array::from_fn(|j| {
                let k = offset + i * 6 + j;
                coeff[k] + (coeff[k + 6] - coeff[k]) * f
            })
        };
        let ribbon = |v: f32, [center, width, l, b, green, r]: [f32; 6]| {
            let d = (v - center).abs() / (width * if ink { 0.83 } else { 0.88 }).max(0.6);
            if d > 3.5 || l <= 0. {
                return CLEAR;
            }
            let a = sat(l
                * if ink { 1.16 } else { 1.12 }
                * expf(-0.49 * powf(d, if ink { 4.7 } else { 3.65 })));
            [a * b, a * green, a * r, a]
        };
        let horizontal: Vec<_> = (0..self.w)
            .map(|i| {
                let x = g.x(i + self.left) - self.x;
                (x, interp(x / self.rx, 0))
            })
            .collect();
        let mut layer = vec![CLEAR; self.w * self.h];
        for (j, row) in layer.chunks_exact_mut(self.w).enumerate() {
            let y = g.y(j + self.top) - self.y;
            let v = interp(y / self.ry, 31 * 6);
            for (p, &(x, h)) in row.iter_mut().zip(&horizontal) {
                let a = ribbon(y, h);
                let b = ribbon(x, v);
                *p = if a[3] >= b[3] { a } else { b };
            }
        }
        gaussian(layer.as_flattened_mut(), self.w, 4, 0.49 * g.s);
        for (j, row) in layer.chunks_exact(self.w).enumerate() {
            let fade = ease((960. - g.y(j + self.top) - 0.5 / g.s) / 23.);
            let start = (j + self.top) * g.w + self.left;
            for (dst, src) in dst[start..].iter_mut().zip(row) {
                if src[3] > 0. {
                    over(dst, src.map(|x| x * fade));
                }
            }
        }
    }

    fn glass(&self, u: f32, v: f32) -> [f32; 3] {
        const KNOTS: [f32; 13] = [
            -0.7, -0.44, -0.25, -0.15, -0.09, -0.04, 0., 0.04, 0.09, 0.15, 0.25, 0.44, 0.7,
        ];
        let reflect = |t: f32, start: usize| -> [f32; 3] {
            let k = KNOTS.partition_point(|&p| p < t).clamp(1, 12) - 1;
            let alpha = sat((t - KNOTS[k]) / (KNOTS[k + 1] - KNOTS[k]));
            std::array::from_fn(|i| {
                let j = start + k * 3 + i;
                (self.ramp[j] as f32 * (1. - alpha) + self.ramp[j + 3] as f32 * alpha) / 255.
            })
        };
        let x = u + v * 0.37 * sinf(self.seed * 1.42);
        let y = v + u * 0.52 * cosf(self.seed * 2.05);
        let a = reflect(x, 0);
        let b = reflect(y, 39);
        let f = (u * u + 0.0006) / (u * u + v * v + 0.0012);
        let c = 0.064 * sinf(x * 43. + y * 24. + 0.6 * self.seed);
        std::array::from_fn(|i| {
            sat((a[i] * f + b[i] * (1. - f) - 0.41) * 1.25 + 0.437 + [c, -0.3 * c, -c][i])
        })
    }

    fn draw(&self, dst: &mut [Pixel], g: Grid, op: f32) {
        let (rx, ry) = (self.rx, self.ry);
        let ink = self.mat == b'k';
        let glass = self.mat == b'i';
        let p = if ink && rx > 145. {
            0.004
        } else if rx.max(ry) / rx.min(ry) < 2.6 {
            0.011
        } else {
            0.014
        };
        let mut body = vec![];
        let mut glow = vec![];
        if ink || glass {
            body.resize(self.h * self.w, 0.);
            if glass {
                glow.resize(self.h * self.w, 0.);
            }
            for j in 0..self.h {
                let v = ((g.y(j + self.top) - self.y) / ry).abs();
                for i in 0..self.w {
                    let u = ((g.x(i + self.left) - self.x) / rx).abs();
                    let field = (u + 0.014) * (v + 0.014);
                    body[j * self.w + i] =
                        ease((p * 1.28 - field) / (p * 0.64)) * ease((1.09 - u.max(v)) / 0.42);
                }
            }
            gaussian(&mut body, self.w, 1, 0.62 * g.s);
        }
        for j in 0..self.h {
            let v = (g.y(j + self.top) - self.y) / ry;
            let s = v.abs();
            let fade = ease((960. - g.y(j + self.top) - 0.5 / g.s) / 22.);
            for i in 0..self.w {
                let u = (g.x(i + self.left) - self.x) / rx;
                let r = u.abs();
                let k = j * self.w + i;
                let dst = &mut dst[(j + self.top) * g.w + i + self.left];
                if ink {
                    let core = expf(-r * rx * 1.04 - s * 2.2) + expf(-s * ry * 1.04 - r * 2.2);
                    pigment(
                        dst,
                        [0.011, 0.004, 0.013],
                        sat(body[k] * 0.89 + core * 0.74) * op * fade,
                    );
                } else if glass {
                    let hot = expf(-s * ry * 0.92 - r * 3.4) + expf(-r * rx * 0.92 - s * 3.1);
                    let alpha = sat(body[k] + 0.55 * hot) * op * fade;
                    if alpha > 0.00001 {
                        pigment(dst, self.glass(u, v), alpha);
                    }
                    glow[k] = sat(hot * 1.4) * op;
                } else {
                    let q = r * r + s * s;
                    let rays = expf(-s * ry * 0.60 - r * 1.92) + expf(-r * rx * 0.67 - s * 1.83);
                    let drop = ease((1.09 - r.max(s)) / 0.5);
                    let a = sat((expf(-q * 6.75 * 6.75) * 0.55
                        + rays * 1.26
                        + expf(-q * 7.) * 0.093)
                        * drop);
                    pigment(dst, [1., 0.942, 1.], a * op * fade);
                }
            }
        }
        if glass {
            gaussian(&mut glow, self.w, 1, 3.05 * g.s);
            for (j, row) in glow.chunks_exact(self.w).enumerate() {
                let fade = ease((960. - g.y(j + self.top) - 0.5 / g.s) / 22.);
                for (p, &a) in dst[(j + self.top) * g.w + self.left..].iter_mut().zip(row) {
                    pigment(p, [1., 0.976, 1.], a * fade);
                }
            }
        }
    }
}

pub(super) fn draw(dst: &mut [Pixel], g: Grid, n: i32) {
    if !(4..231).contains(&n) {
        return;
    }
    for (index, e) in EVENTS.as_chunks::<EVENT_SIZE>().0.iter().enumerate() {
        let start = e[6] as i32;
        let stop = e[9] as i32;
        if n <= start || n >= stop {
            continue;
        }
        let x = u16::from_le_bytes([e[0], e[1]]) as f32;
        let y = u16::from_le_bytes([e[2], e[3]]) as f32;
        let mut rx = e[4] as f32;
        let mut ry = e[5] as f32;
        let mat = e[10];
        let t = sat((n - start) as f32 / (e[7] as i32 - start).max(1) as f32)
            .min((stop - n) as f32 / (stop - e[8] as i32).max(1) as f32);
        let mut op = if mat == b'k' || mat == b'i' {
            sat(t * 1.92)
        } else {
            t
        };
        let mut k = powf(t, 0.93);
        let (pad, factor) = if n <= 12 {
            k = 0.42 + 0.58 * t;
            (0., 1.23)
        } else {
            if mat == b'k' && (start > 25 || rx > 140.) {
                op *= 0.73;
                k *= 0.68;
            }
            if mat == b'k' && (44..58).contains(&n) {
                op *= 0.54;
                k *= 0.79;
            }
            if mat == b'i' && n >= 29 {
                op *= 0.66;
                k *= 0.84;
            }
            if mat == b'h' {
                op *= 0.63;
                k *= 0.86;
            }
            (4., 1.14)
        };
        rx *= k;
        ry *= k;
        if rx < 1. || ry < 1. || op <= 0.006 {
            continue;
        }
        let left = ((x - rx * factor - pad) * g.s) as usize;
        let right = (((x + rx * factor + pad + 1.) * g.s) as usize).min(g.w);
        let top = g.row(y - ry * factor - pad);
        let bottom = g.row(y + ry * factor + pad + 1.);
        if left >= right || top >= bottom {
            continue;
        }
        let star = Star {
            x,
            y,
            rx,
            ry,
            mat,
            seed: index as f32,
            ramp: &e[11..],
            left,
            top,
            w: right - left,
            h: bottom - top,
        };
        if n <= 12 {
            let data = STARS
                .as_chunks::<{ 2 + 31 * 2 * 6 * 4 }>()
                .0
                .iter()
                .find(|p| p[0] == n as u8 && p[1] == index as u8)
                .unwrap();
            star.reflection(dst, g, &data[2..]);
        } else {
            star.draw(dst, g, op);
        }
    }
}
