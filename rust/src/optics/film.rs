//! The edge-normal × distance × exposure table is shared with bossfx.profile.
use super::*;

pub(super) struct Film {
    profiles: Vec<Pixel>,
    shoulders: Vec<f32>,
}

fn distance(ink: &[f32], g: Grid) -> (Vec<f32>, Vec<f32>) {
    // Signed chamfer distance. Opposite-polarity neighbours are at zero
    // distance, so the inside and outside passes can share a single grid.
    let w = g.w;
    let mut d = vec![64.0f32; ink.len()];
    for reverse in [false, true] {
        for k in 0..ink.len() {
            let i = if reverse { ink.len() - 1 - k } else { k };
            let x = k % w;
            let inside = ink[i] >= 0.5;
            let step = |delta: usize| {
                let j = if reverse { i + delta } else { i - delta };
                if (ink[j] >= 0.5) == inside {
                    d[j]
                } else {
                    0.
                }
            };
            let mut a = d[i];
            if x > 0 {
                a = a.min(step(1) + 1.);
            }
            if k >= w {
                a = a.min(step(w) + 1.);
                if x > 0 {
                    a = a.min(step(w + 1) + 1.4);
                }
                if x + 1 < w {
                    a = a.min(step(w - 1) + 1.4);
                }
                if x > 1 {
                    a = a.min(step(w + 2) + 2.1969);
                }
                if x + 2 < w {
                    a = a.min(step(w - 2) + 2.1969);
                }
            }
            if k >= 2 * w {
                if x > 0 {
                    a = a.min(step(2 * w + 1) + 2.1969);
                }
                if x + 1 < w {
                    a = a.min(step(2 * w - 1) + 2.1969);
                }
            }
            d[i] = a;
        }
    }
    let mut gx = ink.to_vec();
    gaussian(&mut gx, w, 1, 0.82);
    for ((v, &coverage), &edge) in d.iter_mut().zip(ink).zip(&gx) {
        *v = if *v <= 1. {
            (0.5 - edge) * 2.57
        } else if coverage >= 0.5 {
            0.5 - *v
        } else {
            *v - 0.5
        };
    }
    gx.fill(0.);
    for j in 1..g.h - 1 {
        for i in j * w + 1..(j + 1) * w - 1 {
            gx[i] = ((d[i + 1] - d[i - 1]) * 2.
                + (d[i + 1 - w] - d[i - 1 - w])
                + (d[i + 1 + w] - d[i - 1 + w]))
                * 0.125;
        }
    }
    gaussian(&mut gx, w, 1, 1.5 * g.s);
    for v in &mut d {
        *v /= g.s;
    }
    (d, gx)
}

fn jitter(n: i32, g: Grid, image: &mut [Pixel], ink: &[f32]) {
    // Two incommensurate waves plus a small deterministic interpolated
    // displacement field. Seeded by exposure, independent of render order.
    let mut state = (n + 5678) as u32;
    let mut noise = || {
        state ^= state << 13;
        state ^= state >> 17;
        state ^= state << 5;
        (state as f32 * (2. / u32::MAX as f32) - 1.) * 1.73
    };
    let sx = 7 * g.s as usize;
    let sy = 5 * g.s as usize;
    let stride = g.w / sx + 2;
    let field: Vec<_> = (0..(g.h / sy + 2) * stride)
        .map(|_| [noise(), noise()])
        .collect();
    let amplitude = g.s
        * match n {
            ..=38 => 0.32,
            39..=64 => 0.65,
            65..=94 => 0.34,
            _ => 0.165,
        };
    let mut dst = vec![CLEAR; image.len()];
    let trig = |x: f32| [sinf(x), cosf(x)];
    let wave = |[s, c]: [f32; 2], [t, d]: [f32; 2]| s * d + c * t;
    let cols: Vec<_> = (0..g.w)
        .map(|i| {
            let x = g.x(i) - 0.5;
            [
                trig(x * 0.149),
                trig(x * 0.31),
                trig(x * 0.45),
                trig(x * 1.5),
            ]
        })
        .collect();
    let phase = n as f32;
    for j in 0..g.h {
        let y = g.y(j) - 320.5;
        let row = [
            trig(y * 0.41 + phase * 0.34),
            trig(y * 1.55 + phase * 0.85 + std::f32::consts::FRAC_PI_2),
            trig(-y * 0.16 - phase * 0.23),
            trig(-y * 0.45),
        ];
        let b = ease((j % sy) as f32 / sy as f32);
        for (i, col) in cols.iter().enumerate() {
            let a = ease((i % sx) as f32 / sx as f32);
            let q = (j / sy) * stride + i / sx;
            let drift = |k: usize| {
                let p = field[q][k] * (1. - a) + field[q + 1][k] * a;
                let r = field[q + stride][k] * (1. - a) + field[q + stride + 1][k] * a;
                p * (1. - b) + r * b
            };
            let dx = wave(col[0], row[0]) + 0.48 * wave(col[1], row[1]) + drift(0) * 1.41;
            let dy = wave(col[2], row[2]) + 0.44 * wave(col[3], row[3]) + drift(1) * 1.23;
            let u = (i as f32 + amplitude * 0.71 * dx).clamp(0., (g.w - 2) as f32);
            let v = (j as f32 + amplitude * 0.74 * dy).clamp(0., (g.h - 2) as f32);
            let base = v as usize * g.w + u as usize;
            let x = u - u.floor();
            let y = v - v.floor();
            let p = mix(image[base], image[base + 1], x);
            let r = mix(image[base + g.w], image[base + g.w + 1], x);
            let out = &mut dst[j * g.w + i];
            *out = mix(p, r, y);
            if n > 75 {
                screen(out, [ink[j * g.w + i] * 0.53; 4]);
            }
        }
    }
    image.copy_from_slice(&dst);
    gaussian(image.as_flattened_mut(), g.w, 4, 0.55 * g.s);
}

impl Film {
    pub(super) fn new() -> Self {
        let table = include_bytes!("../../../.work/optics/profiles.bin");
        Self {
            profiles: floats(table).as_chunks::<4>().0.to_vec(),
            shoulders: floats(include_bytes!("../../../.work/optics/shoulder.bin")),
        }
    }

    pub(super) fn coat(&self, dst: &mut [Pixel], ink: &[f32], g: Grid, n: i32, shine: f32) {
        let (d, normal) = distance(ink, g);
        let table = &self.profiles[(n - 31) as usize * 76..][..76];
        let t = sat((73 - n) as f32 / 10.);
        for ((out, &dist), &gx) in dst.iter_mut().zip(&d).zip(&normal) {
            if dist >= 29. {
                continue;
            }
            let x = (dist + 8.).clamp(0., 28.99999);
            let y = sat((gx + 1.) * 0.5);
            let i = x as usize;
            let k = x - i as f32;
            let row0 = mix(table[i], table[i + 1], k);
            let row1 = mix(table[i + 38], table[i + 39], k);
            *out = mix(row0, row1, y);
            if n <= 38 {
                let k = 0.54 + 0.46 * out[3];
                *out = out.map(|v| v * k);
            } else if n <= 72 {
                let [b, g, r, a] = *out;
                let k = sat(0.15 * b + 0.49 * g + 0.31 * r + 0.1 * a);
                let edge = k * (1. - k);
                *out = mix(
                    *out,
                    [
                        k,
                        k - edge * 0.23,
                        k - edge * (0.18 + 0.18 * gx.clamp(-1., 1.)),
                        k,
                    ],
                    t,
                );
            }
        }
        drop(normal);
        if (44..=72).contains(&n) {
            gaussian(dst.as_flattened_mut(), g.w, 4, (0.48 + t * 1.25) * g.s);
        }
        if (44..75).contains(&n) {
            let t = sat((75 - n) as f32 / 14.);
            let split = g.s * t * if n < 52 { 5.95 } else { 4.3 };
            let glare: Vec<_> = dst
                .iter()
                .map(|p| 1. - powf(1. - sat(p[3]), 1.38))
                .collect();
            for (i, out) in dst.iter_mut().enumerate() {
                let x = (i % g.w) as f32;
                let y = (i / g.w) as f32;
                let r = glare[i] * 0.19 + sample(&glare, g.w, x + split, y - split * 0.43) * 0.81;
                let b = glare[i] * 0.17 + sample(&glare, g.w, x - split, y - split * 0.55) * 0.83;
                let a = r.max(b).max(glare[i]);
                let green = sat(glare[i] - 0.29 * (a - glare[i]));
                *out = mix(*out, [b.max(0.79 * r), green, r, a], t * 0.83);
            }
        }
        let power = ramp(
            n,
            &[
                (31, 0.4),
                (35, 0.21),
                (38, 0.087),
                (44, 0.91),
                (53, 0.87),
                (62, 0.74),
                (70, 0.54),
                (79, 0.47),
                (95, 0.31),
                (130, 0.18),
                (209, 0.144),
                (242, 0.061),
            ],
        );
        let shift = g.s
            * ramp(
                n,
                &[
                    (31, 6.),
                    (38, 3.),
                    (44, 13.2),
                    (54, 12.5),
                    (66, 9.8),
                    (86, 7.),
                    (130, 5.9),
                    (242, 4.1),
                ],
            );
        let tint = blur(ink, g, if n >= 44 { 3.8 } else { 2.7 });
        let lateral: Vec<_> = (0..g.w)
            .map(|i| power * (0.36 + 0.64 * expf(-sq((g.x(i) - 960.5) / 264.))))
            .collect();
        for (j, row) in dst.chunks_exact_mut(g.w).enumerate() {
            for (i, p) in row.iter_mut().enumerate() {
                if d[j * g.w + i] > 38. {
                    continue;
                }
                let warm =
                    sample(&tint, g.w, i as f32 + shift, j as f32 - shift * 0.12) * lateral[i];
                let cold =
                    sample(&tint, g.w, i as f32 - shift, j as f32 - shift * 0.27) * lateral[i];
                let mut back = [
                    (0.77 * warm).max(cold),
                    0.29 * warm + 0.67 * cold,
                    warm.max(0.27 * cold),
                    warm.max(cold),
                ];
                over(&mut back, *p);
                *p = back;
            }
        }
        drop(tint);
        jitter(n, g, dst, ink);
        let t = ramp(n, &[(58, 0.), (71, 0.58), (83, 0.91), (104, 1.), (245, 1.)]);
        if t > 0. {
            let step = 2 / g.s as usize;
            for (i, p) in dst.iter_mut().enumerate() {
                let a = sat(p[3]);
                if a <= 0. || a >= 1. {
                    continue;
                }
                let col = (i % g.w) * step * 3;
                let [inner, edge, outer]: [f32; 3] =
                    self.shoulders[col..col + 3].try_into().unwrap();
                let power = inner
                    + (edge - inner) * sat((d[i] - 0.7) * 0.45)
                    + (outer - edge) * sat((d[i] - 3.) * 0.265);
                let change = 1. - powf(1. - a, 1. + (power - 1.) * t) - a;
                let extra = change / (1. - a).max(0.0002);
                *p = p.map(|c| sat(c + (1. - c) * extra));
            }
        }
        if (44..89).contains(&n) {
            let wide = blur(ink, g, 31.);
            let boost = 1. + 0.045 * sat(shine);
            for (out, v) in dst.iter_mut().zip(wide) {
                let mut back = CLEAR;
                pigment(&mut back, [1., 0.796, 0.878], sat(v * shine * 1.02));
                for k in 0..3 {
                    out[k] = (out[k] * boost).min(out[3]);
                }
                over(&mut back, *out);
                *out = back;
            }
        }
    }
}

pub(super) fn reverse(dst: &mut [Pixel], ink: &[f32], g: Grid, n: i32, sharpness: f32) {
    let profile = blur(ink, g, 1.1 / (1. + 1.12 * sharpness));
    let near = blur(ink, g, 4.8);
    let wide = blur(ink, g, 16.);
    let gray = [0.69, 0.032, 0.027, 0.026, 0.39][(n - 39) as usize];
    let gain = match n {
        39 => 0.19,
        43 => 0.25,
        _ => 0.174,
    };
    let falloff: Vec<_> = (0..g.w)
        .map(|i| gain * expf(-sq((g.x(i) - 960.) / 540.)))
        .collect();
    for (j, row) in dst.chunks_exact_mut(g.w).enumerate() {
        let vy = expf(-sq((g.y(j) - 660.) / 144.));
        for (i, p) in row.iter_mut().enumerate() {
            let k = j * g.w + i;
            pigment(p, [1., 0.985, 1.], sat(near[k] * 1.76 + wide[k] * 0.34));
            let tone = gray + falloff[i] * vy;
            pigment(p, [tone * 1.015, tone, tone], sat(profile[k] * 1.02));
        }
    }
}

pub(super) fn resolve(dst: &mut [Pixel], ink: &[f32], g: Grid, f: &Frame, sharpness: f32) {
    let n = f.n;
    if n < 31 || (39..=55).contains(&n) {
        return;
    }
    let strength = (1. - expf(-1.05 * sharpness))
        * ramp(
            n,
            &[
                (31, 0.07),
                (35, 0.73),
                (38, 0.55),
                (39, 0.),
                (55, 0.),
                (74, 0.48),
                (94, 1.),
                (263, 1.),
                (279, 0.35),
                (284, 0.),
            ],
        );
    // Cool glints at the moving cut follow the derivative of the
    // logistic mask. The radius itself remains on the exposure sheet.
    let rim = ramp(
        n,
        &[
            (248, 0.),
            (251, 0.4),
            (257, 0.86),
            (265, 0.77),
            (276, 0.68),
            (281, 0.),
        ],
    );
    let period = ramp(
        n,
        &[
            (242, 181.),
            (250, 186.),
            (254, 185.),
            (263, 187.),
            (273, 188.5),
            (277, 189.),
            (280, 185.),
        ],
    );
    let x: Vec<_> = (0..g.w)
        .map(|i| ((g.x(i) + 1.) % 160. - 80.).abs())
        .collect();
    for (j, row) in dst.chunks_exact_mut(g.w).enumerate() {
        let y = g.y(j);
        let dy = ((y - 540. - f.y + period * 0.5).rem_euclid(period) - period * 0.5).abs() * 160.
            / period;
        for (i, p) in row.iter_mut().enumerate() {
            if p[3] == 0. {
                continue;
            }
            let mut wipe = 1.;
            if n >= 242 {
                let d = x[i] + dy;
                wipe =
                    1. / (1. + expf(((d.min(160. - d) - f.radius) / f.softness).clamp(-30., 30.)));
                let fringe = p[3] * rim * wipe * (1. - wipe);
                *p = p.map(|v| v * wipe);
                p[0] += fringe;
                p[1] += fringe * 0.51;
                p[2] += fringe * 0.55;
                p[3] += fringe;
            }
            if strength > 0. && (n < 39 || (510.0..810.).contains(&y)) {
                let coverage = ink[j * g.w + i] * wipe;
                let gain = 1. - 0.70 * strength * (1. - coverage) * p[3] * wipe;
                *p = p.map(|v| v * gain);
                screen(p, [coverage * strength * 0.92; 4]);
            }
        }
    }
}
