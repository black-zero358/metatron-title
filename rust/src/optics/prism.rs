//! Analytic refraction. Every exposure samples the current glyphs; the
//! measured needle-thin facets can only appear in their neighbourhood.
use super::*;
use filters::dilate;

pub(super) fn shattered(
    dst: &mut [Pixel],
    ink: &[f32],
    g: Grid,
    f: &Frame,
    reference: bool,
    sharpness: f32,
) {
    let n = f.n;
    // Measured pitch and phase of the opening lattice. The second
    // exposure is offset by half a cell. By F016 the pitch has settled.
    let (px, py, origin, top) = match n {
        13 => (282., 330., 1., 530.),
        14 => (219., 256., 110.5, 530.),
        15 => (177., 199., 1., 538.),
        27..=30 => (
            160.,
            187.2,
            1.,
            ramp(n, &[(27, 558.), (28, 550.), (29, 546.)]),
        ),
        _ => (
            160.,
            176.,
            1.,
            ramp(
                n,
                &[(16, 590.), (18, 590.), (22, 582.), (27, 570.), (31, 562.)],
            ),
        ),
    };
    let cut = ramp(
        n,
        &[
            (13, 112.),
            (14, 57.),
            (15, 46.),
            (16, 35.),
            (17, 35.),
            (18, 34.),
            (19, 34.),
            (22, 33.),
            (24, 32.),
            (26, 28.),
            (27, 27.),
            (28, 18.),
            (29, 16.),
            (30, 3.),
            (31, -12.),
        ],
    );
    let strength = ramp(
        n,
        &[
            (13, 30.),
            (14, 25.),
            (17, 17.),
            (19, 12.),
            (22, 7.),
            (25, 4.),
            (27, 1.7),
            (29, 0.),
        ],
    );
    // Each spectral lobe has a separate reflected colour. The green
    // and magenta exposures cross at F023 and separate again at F027.
    let silver = ramp(
        n,
        &[
            (13, 0.),
            (18, 0.02),
            (19, 0.16),
            (20, 0.39),
            (22, 0.62),
            (25, 0.66),
            (27, 0.78),
            (29, 0.86),
            (30, 0.94),
            (31, 1.),
        ],
    );
    let strength = if n < 20 {
        strength * 0.75
    } else {
        strength * 0.5
    };
    let fringe = matches!(n, 23..=26);
    let opacity = ramp(
        n,
        &[
            (13, 0.77),
            (16, 0.9),
            (20, 0.95),
            (22, 0.92),
            (24, 0.99),
            (26, 0.92),
            (27, 0.87),
            (29, 0.99),
            (30, 1.),
        ],
    );
    let aberration = ramp(
        n,
        &[
            (13, 0.44),
            (19, 0.51),
            (24, 0.42),
            (28, 0.31),
            (31, 0.17),
            (34, 0.07),
        ],
    );
    let h = ramp(
        n,
        &[(13, 0.99), (21, 0.85), (25, 0.57), (27, 0.32), (30, 0.)],
    );
    let s = g.s as usize;
    let support = dilate(ink, g, ((strength + f.split + 14.) * g.s) as usize, 21 * s);
    let mut field = vec![CLEAR; ink.len()];
    let mut accents = vec![[0., 0.]; ink.len()];
    let split = if fringe { -f.split * 1.2 } else { f.split } * g.s;
    let xs: Vec<_> = (0..g.w)
        .map(|i| {
            let x = g.x(i) + origin;
            let tx = (x + px * 0.25) % (px * 0.5) / (px * 0.5) - 0.5;
            let dx = x % px - px * 0.5;
            (
                dx.abs(),
                strength * (0.75 + tx * 0.5) * dx.signum() * g.s,
                expf(-sq((g.x(i) - 960.) / 282.)),
                sinf(x * 0.194),
                cosf(x * 0.194),
                sinf(x * 0.57),
            )
        })
        .collect();
    for j in 0..g.h {
        let y = g.y(j) - top;
        let dy = (y + py * 0.5).rem_euclid(py) - py * 0.5;
        let ty = (y + py * 0.25).rem_euclid(py * 0.5) / (py * 0.5) - 0.5;
        let v = j as f32 + g.s * strength * ty * 0.25;
        let sy = sinf(y * 0.17);
        let cy = cosf(y * 0.17);
        let stripe = cosf(y * 0.54);
        for (i, &(dx, disp, axis, sx, cx, glitter)) in xs.iter().enumerate() {
            let l = j * g.w + i;
            if support[l] == 0. {
                continue;
            }
            let d = dx + dy.abs() * (px / py);
            let d = d.min(px - d);
            let visible = ease((d - cut + 5.5) / 11.);
            let wave = sx * cy + cx * sy;
            let glint = 0.5 + 0.5 * (wave * 0.77 + glitter * stripe * 0.23);
            let refraction = axis * aberration;
            // The optical centre scatters both sides of the same seam.
            // Its slope reverses on the neighbouring face.
            let side = (disp * dy).signum();
            let facet = (dx - dy.abs() * (px / py)) / (px * 0.5);
            let scatter = refraction * (side * (18. * facet + 9.) + 4. * wave) * g.s;
            let u = i as f32 - dy.signum() * disp + scatter;
            let v = v + scatter * 0.42;
            let core = sample(ink, g.w, u, v);
            let colors = [
                sample(ink, g.w, u - split, v),
                core,
                sample(ink, g.w, u + split, v),
            ];
            let width = colors[0].max(core).max(colors[2]);
            let [cold, _, warm] = colors;
            let ink_tone = (1. - silver) * core;
            let rim = ease((d - cut) / 11.);
            let edge = (warm - cold).abs();
            let exposed = (0.76 + 0.24 * rim) * silver;
            let reflect = 0.14 + 0.86 * glint;
            // A sliver of mirror-like ink between the two bent exposures.
            // Resolve a white core before the final RGB lobes converge.
            let mirror = ((1. - core) * 0.42 + 0.04) * reflect * (1. - silver);
            let mut channels = if fringe {
                let magenta = (cold * 0.48 + warm * 0.52).min(1.);
                [
                    magenta * 0.86 + cold * 0.26 + core * 0.24,
                    core * 0.91 + (cold + warm) * 0.07,
                    magenta * 0.94 + warm * 0.25 + core * 0.18,
                ]
            } else {
                let tint = 0.32 + 0.2 * silver;
                let reflection = (1. - ink_tone) * (1. - silver);
                [
                    cold * 0.85 + core * tint + warm * 0.22,
                    core * 0.87 + cold * 0.26 + warm * 0.13,
                    warm * 0.89 + core * tint + cold * 0.14,
                ]
                .map(|c| c * exposed + reflection * mirror)
            };
            if !fringe {
                let margin = (1. - core) * (1. - silver);
                channels[0] += margin * (cold * 0.85 + warm * 0.43);
                channels[1] += margin * (cold * 0.64 + warm * 0.25);
                channels[2] += margin * (warm * 0.86 + cold * 0.21);
            }
            let glass = refraction * (0.16 + glint * 1.2);
            let seam = 1. - ease(((d - cut - 5.).abs() - 1.) / 6.);
            let dark = 1. - seam * (0.39 + 0.55 * silver);
            let ink_gain = if n < 20 { 0.76 + 0.18 * glint } else { 1. };
            let refraction_loss = if n < 20 {
                0.
            } else {
                (1. - ease((facet.abs() - 0.035) / 0.10)) * 0.76 * (1. - silver * silver * 0.8)
            };
            let density = opacity * (1. - refraction * 0.58 + 0.25 * wave * aberration);
            let alpha = width * visible * density;
            let [b, green, r] = channels.map(|c| {
                sat(c + glass + (0.04 + 0.16 * silver) * edge + 0.015)
                    * alpha
                    * dark
                    * ink_gain
                    * (1. - refraction_loss)
            });
            field[l] = [b, green, r, alpha];
            if h > 0. {
                let z = expf(-(d - cut - 1.5).abs() * 0.9) * h * width * 0.62;
                let q =
                    (g.x(i) - 959. + ty.signum() * 0.22 * y + 0.4 * n as f32).rem_euclid(px * 0.5);
                let k = expf(-q.min(px * 0.5 - q) * 0.72)
                    * (1. - ty.abs() * 2.).max(0.)
                    * h
                    * support[l];
                accents[l] = [z + k * if u > i as f32 { 1. } else { 0.15 }, z + k];
            }
        }
    }
    drop(support);
    let mut alpha: Vec<_> = field.iter().map(|p| p[3]).collect();
    let sharp = 1. + 0.25 * sharpness;
    gaussian(&mut alpha, g.w, 1, 1.95 * g.s / sharp);
    gaussian(field.as_flattened_mut(), g.w, 4, 1.8 * g.s / sharp);
    let weight = if n < 31 {
        1.
    } else {
        [0.47, 0.39, 0.3, 0.2][(n - 31) as usize] * if reference { 1. } else { 0.48 }
    };
    for (i, out) in dst.iter_mut().enumerate() {
        let a = sat(alpha[i] + accents[i][1]);
        let mut p = field[i].map(|x| (x + accents[i][0]).min(a));
        p[3] = a;
        *out = mix(*out, p, weight);
    }
}

pub(super) fn ridges(dst: &mut [Pixel], ink: &[f32], g: Grid, n: i32) {
    const LINES: &[u8] = include_bytes!("../../../.work/optics/ridges.bin");
    let s = g.s as usize;
    let support = dilate(ink, g, 59 * s, 69 * s);
    for line in LINES
        .as_chunks::<13>()
        .0
        .iter()
        .filter(|line| line[0] as i32 == n)
    {
        let coord = |j: usize| i16::from_le_bytes([line[j], line[j + 1]]) as f32 * 0.1;
        let x = coord(1) + 0.5;
        let y = coord(3) + 0.5;
        let dx = coord(5) + 0.5 - x;
        let dy = coord(7) + 0.5 - y;
        let length = (sq(dx) + sq(dy)).sqrt().max(1.);
        let taper = 0.47 + (length * 0.009).min(0.75);
        let color = [line[9], line[10], line[11]].map(|v| v as f32 / 255.);
        let alpha = line[12] as f32 / 255.;
        let (x0, x1) = (x - 0.1 * dx, x + 1.15 * dx);
        let (y0, y1) = (y - 0.1 * dy, y + 1.15 * dy);
        let left = ((x0.min(x1) - 3.) * g.s) as usize;
        let right = (((x0.max(x1) + 3.) * g.s) as usize).min(g.w);
        for j in g.row(y0.min(y1) - 3.)..g.row(y0.max(y1) + 3.) {
            let v = g.y(j) - y;
            for i in left..right {
                let k = j * g.w + i;
                if support[k] == 0. {
                    continue;
                }
                let u = g.x(i) - x;
                let along = (u * dx + v * dy) / (length * length) - 0.5;
                let across = (u * dy - v * dx).abs() / length;
                let half = taper * (1. - along.abs() / if along < 0. { 0.6 } else { 0.65 });
                if half <= 0. {
                    continue;
                }
                let aa = sat((half - across) * g.s + 0.78);
                pigment(&mut dst[k], color, aa * alpha * support[k]);
            }
        }
    }
}
