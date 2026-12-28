//! Low-resolution exposure coefficients, radial diffraction and light ruler.
use super::*;
use libm::atan2f;

const LIGHT: &[u8] = include_bytes!("../../../.work/optics/lightfield.bin");
const AXIS: &[u8] = include_bytes!("../../../.work/optics/rays.bin");

#[derive(Default)]
pub(super) struct Flare {
    fan: Vec<f32>,
    sparks: Vec<f32>,
}

// OpenCV's cubic interpolation kernel, a = -0.75.
// Keep each column's indices independent. When inlined, the Rust 1.101
// vectorizer can reuse the first column's taps across a group of four.
#[inline(never)]
fn cubic(x: f32, limit: usize) -> [(usize, f32); 4] {
    let base = x.floor() as isize;
    let t = x - base as f32;
    let a = -0.75;
    let outer = |x: f32| a * x * sq(1. - x);
    let inner = |x: f32| ((a + 2.) * x - (a + 3.)) * x * x + 1.;
    let weights = [outer(t), inner(t), inner(1. - t), outer(1. - t)];
    std::array::from_fn(|i| {
        (
            (base + i as isize - 1).clamp(0, limit as isize - 1) as usize,
            weights[i],
        )
    })
}

fn field(n: i32, width: f32) -> Vec<f32> {
    let begin = (n - 31) as usize * 96 * 32 * 3;
    let tex = &LIGHT[begin..begin + 96 * 32 * 3];
    if width == 1. {
        return tex.iter().map(|&b| b as f32 / 255.).collect();
    }
    // Shrink only the near-field reflection when the title is shortened.
    let mut out = vec![0.; tex.len()];
    for i in 0..96 {
        let x = (i as f32 - 47.5) / (0.14 + 0.86 * width);
        let fade = ease((48. - x.abs()) / 5.8);
        let weights = cubic(x + 47.5, 96);
        for j in 0..32 {
            for k in 0..3 {
                let v = weights
                    .iter()
                    .map(|&(u, a)| tex[(j * 96 + u) * 3 + k] as f32 * a)
                    .sum::<f32>();
                out[(j * 96 + i) * 3 + k] = sat(v / 255.) * fade;
            }
        }
    }
    gaussian(&mut out, 96, 3, 1.75 * (1. - width));
    out
}

impl Flare {
    fn prepare(&mut self, g: Grid) {
        if !self.fan.is_empty() {
            return;
        }
        let shifts = floats(AXIS);
        self.fan = vec![0.; g.h * g.w];
        self.sparks = vec![0.; g.h * g.w];
        for j in 0..g.h {
            let y = g.y(j);
            let v = y - 660.;
            for i in 0..g.w {
                let x = g.x(i) - 960.;
                let theta = atan2f(v + 43., x);
                let streak = 0.15 * sinf(theta * 58.7)
                    + 0.18 * sinf(theta * 41.8)
                    + 0.06 * sinf(theta * 155.9);
                let rays = expf(-sq((v + 43.) / (154. + 120. * streak)) - sq(x / 595.));
                let air = expf(-sq((v + 43.) / 300.) - sq(x / 840.));
                let id = j * g.w + i;
                self.fan[id] = rays * 0.122 + air * 0.012;
                if v >= -3. {
                    continue;
                }
                let theta = atan2f(v + 14., x);
                let mut energy = 0.;
                for (k, p) in [12., 23., 38., 67., 99., 154., 255.].iter().zip(&shifts) {
                    energy += sinf(theta * k + p);
                }
                let env = expf(-sq((v + 101.) / 115.) - sq(sq(x / 619.)))
                    * ease((-v - 3.) / 81.)
                    * ease(x.abs() / 156.)
                    * ease((y - 320.) / 87.);
                self.sparks[id] = env * sq(sat((energy + 1.) * 0.24));
            }
        }
        gaussian(&mut self.sparks, g.w, 1, 1.82 * g.s);
    }

    pub(super) fn draw(&mut self, dst: &mut [Pixel], g: Grid, f: &Frame, width: f32) {
        let n = f.n;
        if n < 80 {
            self.prepare(g);
            let tex = field(n, width);
            let cols: Vec<_> = (0..g.w)
                .map(|i| {
                    let x = g.x(i) - 960.;
                    (
                        cubic(g.x(i) / 20. - 0.5, 96),
                        0.31 + 0.57 * expf(-sq(sq(x / 735.))),
                        expf(-sq(x / 32.)),
                    )
                })
                .collect();
            let weight = ramp(
                n,
                &[
                    (31, 1.07),
                    (37, 1.13),
                    (41, 0.975),
                    (53, 0.96),
                    (67, 0.91),
                    (79, 0.78),
                ],
            );
            let iris = ramp(
                n,
                &[
                    (38, 0.),
                    (42, 0.95),
                    (44, 1.),
                    (51, 0.84),
                    (57, 0.62),
                    (68, 0.),
                ],
            );
            let glare = ramp(
                n,
                &[
                    (31, 0.03),
                    (37, 0.083),
                    (40, 0.24),
                    (44, 0.54),
                    (48, 0.46),
                    (55, 0.22),
                    (64, 0.04),
                    (68, 0.),
                ],
            );
            let mut row = vec![[0.; 3]; g.w];
            let mut knots = [[0.; 3]; 96];
            let left = (6. * g.s) as usize;
            let right = (7. * g.s) as usize;
            for j in 0..g.h {
                let y = g.y(j);
                let v = y - 660.;
                let vertical = cubic((y - 320.) / 20. - 0.5, 32);
                for (i, out) in knots.iter_mut().enumerate() {
                    *out = std::array::from_fn(|k| {
                        vertical
                            .iter()
                            .map(|&(j, a)| tex[(j * 96 + i) * 3 + k] * a)
                            .sum()
                    });
                }
                for (out, &(horizontal, neutral, _)) in row.iter_mut().zip(&cols) {
                    let [b, green, r]: [f32; 3] = std::array::from_fn(|k| {
                        sat(horizontal.iter().map(|&(u, a)| knots[u][k] * a).sum())
                    });
                    let white = b.max(green).max(r);
                    *out = [
                        sat(b + (white - b) * neutral + 0.048 * white),
                        green + (white - green) * 0.82 * neutral,
                        r + (white - r) * 0.82 * neutral,
                    ];
                }
                let feather = ease((y - 320.) / 88.) * ease((960. - y) / 80.);
                let axis = iris * expf(-sq((v + 110.) / 81.));
                for i in 0..g.w {
                    let k = j * g.w + i;
                    let [b, green, r] = row[i];
                    let p = axis * cols[i].2;
                    let caustic = if p > 1e-7 {
                        p * (0.5
                            + 0.5 * cosf((g.x(i) - 960.) * 0.253 + v * 0.006 + n as f32 * 0.13))
                    } else {
                        0.
                    };
                    let w = weight * (1. - p * 0.31);
                    let g0 = self.fan[k] * f.flare;
                    let blue = if i < left { 0. } else { row[i - left][0] };
                    let red = if i + right >= g.w {
                        0.
                    } else {
                        row[i + right][2]
                    };
                    let rays = spectral(
                        sat((b * 0.71 + blue * 0.337) * w + 1.18 * g0 + p * 0.54) * feather,
                        sat((green * w + g0) * (1. - 0.52 * caustic)) * feather,
                        sat((r * 0.75 + red * 0.25) * w + 0.89 * g0 + (caustic - 0.32 * p) * 0.57)
                            * feather,
                    );
                    if (39..=43).contains(&n) {
                        over(&mut dst[k], rays);
                    } else {
                        screen(&mut dst[k], rays);
                    }
                    if glare > 0. && v < 10. {
                        let green = sample(&self.sparks, g.w, i as f32 + 1.4 * g.s, j as f32);
                        let r = sample(&self.sparks, g.w, i as f32 - 2.4 * g.s, j as f32);
                        screen(
                            &mut dst[k],
                            spectral(self.sparks[k] * glare, green * glare, r * glare),
                        );
                    }
                }
            }
        }
        if n < 40 {
            return;
        }
        let top = ramp(
            n,
            &[
                (42, 0.),
                (46, 0.3),
                (48, 0.92),
                (51, 0.90),
                (60, 0.68),
                (71, 0.47),
                (78, 0.28),
                (84, 0.),
            ],
        );
        let below = ramp(
            n,
            &[
                (43, 0.),
                (46, 0.47),
                (49, 0.88),
                (52, 1.),
                (64, 0.81),
                (77, 0.74),
                (85, 0.),
            ],
        );
        let fire = ramp(
            n,
            &[
                (41, 0.),
                (45, 0.6),
                (49, 1.),
                (55, 0.95),
                (65, 0.88),
                (74, 0.49),
                (82, 0.),
            ],
        );
        let length = ramp(
            n,
            &[(45, 580.), (48, 574.), (53, 416.), (60, 320.), (82, 285.)],
        );
        let pink = ramp(n, &[(40, 0.), (43, 0.73), (48, 0.36), (53, 0.)]);
        for [left, right, offset, slope, spread, opacity, feather] in [
            [-256., length, 193.3, 0.519, 2.12, top, 163.],
            [
                1920. - length * 1.36,
                2210.,
                941.,
                -0.263,
                5.25,
                top * 0.96,
                283.,
            ],
            [1920. - length * 1.15, 2160., 452., 0.249, 3.08, below, 219.],
            [-334., length * 1.12, 881., -0.265, 10.8, top * 0.5, 243.],
            [-120., 366., 965., -0.292, 2.8, pink, 137.],
            [-270., 403., 660., 0., 3.6, fire * 0.86, 373.],
            [1593., 2110., 662., -0.0017, 2.82, fire * 0.52, 299.],
        ] {
            if opacity <= 0. {
                continue;
            }
            for i in (left * g.s) as usize..((right * g.s) as usize).min(g.w) {
                let x = g.x(i);
                let level = offset + slope * x;
                let strength = opacity * ease((x - left) / feather) * ease((right - x) / feather);
                for j in g.row(level - 7. * spread)..g.row(level + 7. * spread) {
                    let y = g.y(j);
                    let w = strength * ease((y - 320.) / 47.) * ease((960. - y) / 37.);
                    let d = (y - level) / spread;
                    let band = |p: f32| {
                        sat(w * (expf(-0.5 * sq(d - p)) + 0.24 * expf(-0.125 * sq(d - 2. * p))))
                    };
                    screen(
                        &mut dst[j * g.w + i],
                        spectral(band(-0.45), band(-0.06), band(0.34)),
                    );
                }
            }
        }
    }
}

pub(super) fn ruler(dst: &mut [Pixel], g: Grid, f: &Frame) {
    let n = f.n;
    let span = ramp(
        n,
        &[
            (45, 0.53),
            (48, 0.86),
            (52, 1.11),
            (62, 1.13),
            (79, 1.),
            (248, 1.),
            (274, 0.88),
            (287, 0.52),
        ],
    );
    let peak = ramp(
        n,
        &[
            (44, 0.),
            (45, 0.81),
            (46, 0.96),
            (47, 1.),
            (264, 1.),
            (273, 0.97),
            (277, 0.8),
            (281, 0.44),
            (285, 0.158),
            (290, 0.023),
            (292, 0.),
        ],
    );
    let bloom = ramp(
        n,
        &[
            (44, 0.),
            (45, 0.15),
            (48, 0.47),
            (53, 0.78),
            (60, 0.93),
            (76, 1.),
            (248, 1.),
            (260, 0.83),
            (270, 0.46),
            (274, 0.14),
            (278, 0.),
        ],
    );
    let brightness = ramp(
        n,
        &[
            (44, 0.),
            (45, 0.31),
            (48, 0.65),
            (51, 0.89),
            (60, 1.),
            (243, 1.),
            (257, 0.96),
            (265, 0.78),
            (270, 0.52),
            (275, 0.31),
            (280, 0.13),
            (285, 0.02),
            (292, 0.),
        ],
    );
    let radius = 839. * f.reach;
    let cols: Vec<_> = (0..g.w)
        .map(|i| {
            let u = g.x(i);
            let x = (u - 960.).abs();
            let d = n as f32;
            let falloff = sat(1. - powf(x / radius, 2.35)) * ease((radius + 24. - x) / 69.);
            let filament = 1.
                + 0.089 * sinf(u * 0.071 + d * 0.1) * sinf(u * 0.034 - d * 0.01)
                + 0.041 * cosf(u * 0.39);
            [
                falloff,
                filament,
                expf(-x / (6. * span)),
                expf(-powf(x / (13. * span), 0.81)),
                expf(-sq(x / (115. * span))),
                expf(-0.5 * sq((x - 40.) / 9.4)),
                expf(-sq(x / 71.)),
            ]
        })
        .collect();
    for j in g.row(644.)..g.row(908.) {
        let y = (g.y(j) - 776.).abs();
        let fine = 0.735 * expf(-0.5 * sq(y / 1.56));
        let soft = 0.185 * expf(-0.5 * sq(y / 3.9));
        let fog_y = (0.155 * expf(-0.5 * sq(y / 8.6)) + 0.025 * expf(-0.5 * sq(y / 18.))) * f.line;
        let ray_y = 3.75 * expf(-y / (21.5 * span));
        let cross_y = 2.41 * expf(-powf(y / (9. * span), 1.04));
        let beam_y = expf(-powf(y / (6.4 * span), 1.76));
        let side_y = expf(-sq(y / 14.8));
        let glare_y = expf(-sq(y / 24.));
        // The central vertical spike remains visible far beyond the line.
        let edge = if y > 72. { (840. * g.s) as usize } else { 0 };
        for i in edge..g.w - edge {
            let [falloff, filament, ray, cross, beam, side, glare] = cols[i];
            let line = (fine * filament + soft) * falloff;
            let fog = fog_y * falloff;
            let beam = beam * beam_y;
            let sides = side * side_y;
            let glare = glare * glare_y;
            let core = sat(ray * ray_y + cross * cross_y + 0.68 * beam) * peak;
            let halo = sat(fog + (0.3 * glare + 0.28 * sides) * bloom);
            let pixel = &mut dst[j * g.w + i];
            pigment(pixel, [1., 0.715, 0.937], halo);
            let z = sat(brightness * line + core + 0.35 * sides * bloom + 0.12 * glare * bloom);
            over(
                pixel,
                spectral(
                    sat(z + fog * 0.34),
                    z,
                    sat(z * (0.921 + 0.112 * glare) + 0.048 * beam * bloom),
                ),
            );
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn shortened_title_resamples_each_column() {
        // A 97% width leaves the final Gaussian inactive. Compare adjacent
        // columns against scalar cubic interpolation of the F040 light map.
        let map = field(40, 0.97);
        for (x, expected) in [
            (58, 0.00085696),
            (59, 0.01782989),
            (61, 0.00370844),
            (62, 0.00204090),
            (63, 0.),
        ] {
            let actual = map[(6 * 96 + x) * 3];
            assert!((actual - expected).abs() < 1e-6, "x={x}, got {actual}");
        }
    }
}
