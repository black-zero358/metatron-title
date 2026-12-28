use super::*;

#[inline]
pub(super) fn sample(src: &[f32], w: usize, x: f32, y: f32) -> f32 {
    if x < 0. || y < 0. {
        return 0.;
    }
    let i = x as usize;
    let j = y as usize;
    if i >= w || j >= src.len() / w {
        return 0.;
    }
    let k = j * w + i;
    let a = x - i as f32;
    let b = y - j as f32;
    let dx = usize::from(i + 1 < w);
    let dy = if k + w < src.len() { w } else { 0 };
    let p = src[k] + a * (src[k + dx] - src[k]);
    let q = src[k + dy] + a * (src[k + dy + dx] - src[k + dy]);
    p + b * (q - p)
}

// Sample the supersampled raster directly at the moving pixel footprint.
// At UHD, four subpixel samples filter diagonals before decimation.
pub(super) fn project(ink: &Mask, g: Grid, zoom: f32) -> Vec<f32> {
    let w = ink.width;
    let cx = (w - 1) as f32 * 0.5;
    let cy = (ink.height - 1) as f32 * 0.5;
    let mut plane = vec![0.; g.w * g.h];
    let hd = g.s > 1. && zoom < 0.8;
    let tap = if hd { 0.24 / zoom } else { 0. };
    let columns: Vec<_> = (0..g.w)
        .map(|i| {
            let x = (i as f32 + 0.5 - g.w as f32 * 0.5) / zoom + cx;
            [x - tap, x + tap].map(|u| {
                let u = u.clamp(0., (w - 1) as f32);
                let i = u as usize;
                (i, (i + 1).min(w - 1), u - i as f32)
            })
        })
        .collect();
    let taps = if hd { 2 } else { 1 };
    let weight = 1. / (255. * (taps * taps) as f32);
    for (j, row) in plane.chunks_exact_mut(g.w).enumerate() {
        let y = ((j + g.top) as f32 + 0.5 - 660. * g.s) / zoom + cy;
        for &v in &[y - tap, y + tap][..taps] {
            if v < 0. || v >= (ink.height - 1) as f32 {
                continue;
            }
            let k = v as usize * w;
            let b = v - v.floor();
            let top = &ink.data[k..k + w];
            let bottom = &ink.data[k + w..k + 2 * w];
            for (out, pair) in row.iter_mut().zip(&columns) {
                for &(i, l, a) in &pair[..taps] {
                    let p = top[i] as f32 * (1. - a) + top[l] as f32 * a;
                    let q = bottom[i] as f32 * (1. - a) + bottom[l] as f32 * a;
                    *out += weight * (p + b * (q - p));
                }
            }
        }
    }
    plane
}

// Same sum, multiply, add order on both targets. The horizontal kernel runs
// on overlapping (read only) windows, the vertical one on adjacent rows.
#[inline]
fn add_pair(out: &mut [f32], a: &[f32], b: &[f32], weight: f32) {
    assert_eq!(out.len(), a.len());
    assert_eq!(a.len(), b.len());
    #[cfg(all(target_arch = "wasm32", target_feature = "simd128"))]
    let start = {
        use core::arch::wasm32::*;
        let stop = out.len() & !3;
        let gain = f32x4_splat(weight);
        for i in (0..stop).step_by(4) {
            // SAFETY: equal-length slices, i+4 <= stop. v128 loads and
            // stores allow unaligned addresses. out cannot alias a or b.
            unsafe {
                let x = v128_load(a.as_ptr().add(i).cast());
                let y = v128_load(b.as_ptr().add(i).cast());
                let ptr = out.as_mut_ptr().add(i).cast();
                let z = f32x4_mul(f32x4_add(x, y), gain);
                v128_store(ptr, f32x4_add(v128_load(ptr), z));
            }
        }
        stop
    };
    #[cfg(not(all(target_arch = "wasm32", target_feature = "simd128")))]
    let start = 0;
    for ((d, x), y) in out[start..].iter_mut().zip(&a[start..]).zip(&b[start..]) {
        *d += (x + y) * weight;
    }
}

// Interleaved scalar or multichannel separable Gaussian. The blur radius in
// this function is already in output pixels. Clamp the very ends of each row.
pub(super) fn gaussian(image: &mut [f32], w: usize, c: usize, sigma: f32) {
    if sigma <= 0.18 || image.is_empty() {
        return;
    }
    let stride = w * c;
    let h = image.len() / stride;
    let radius = ((sigma * 3.6).ceil() as usize).min((w - 1) / 2).min(h - 1);
    let mut weights: Vec<_> = (0..=radius)
        .map(|i| expf(-0.5 * sq(i as f32 / sigma)))
        .collect();
    let norm = 1. + 2. * weights[1..].iter().sum::<f32>();
    for x in &mut weights {
        *x /= norm;
    }

    let mut tmp = vec![0.; image.len()];
    for (src, dst) in image.chunks_exact(stride).zip(tmp.chunks_exact_mut(stride)) {
        for (d, x) in dst.iter_mut().zip(src) {
            *d = x * weights[0];
        }
        for (k, &weight) in weights.iter().enumerate().skip(1) {
            let off = k * c;
            add_pair(
                &mut dst[off..stride - off],
                &src[..stride - 2 * off],
                &src[2 * off..],
                weight,
            );
            for i in 0..off {
                dst[i] += (src[i % c] + src[i + off]) * weight;
                let j = stride - off + i;
                dst[j] += (src[j - off] + src[stride - c + i % c]) * weight;
            }
        }
    }
    for (j, dst) in image.chunks_exact_mut(stride).enumerate() {
        for (d, x) in dst.iter_mut().zip(&tmp[j * stride..]) {
            *d = x * weights[0];
        }
        for (k, &weight) in weights.iter().enumerate().skip(1) {
            let a = j.saturating_sub(k) * stride;
            let b = (j + k).min(h - 1) * stride;
            add_pair(dst, &tmp[a..a + stride], &tmp[b..b + stride], weight);
        }
    }
}

// Wide bloom is evaluated on area-averaged samples, then reconstructed in
// output space. Ink and the close optical response never leave that grid.
pub(super) fn blur(image: &[f32], g: Grid, sigma: f32) -> Vec<f32> {
    let sigma = sigma * g.s;
    let step = ((sigma / 2.) as usize).clamp(1, 16);
    if sigma < 4.6 || step < 2 {
        let mut out = image.to_vec();
        gaussian(&mut out, g.w, 1, sigma);
        return out;
    }
    let w = g.w.div_ceil(step);
    let h = g.h.div_ceil(step);
    let mut small = vec![0.; w * h];
    for (j, row) in image.chunks_exact(g.w).enumerate() {
        for (sum, block) in small[(j / step) * w..].iter_mut().zip(row.chunks(step)) {
            *sum += block.iter().sum::<f32>() / block.len() as f32;
        }
    }
    for (j, row) in small.chunks_exact_mut(w).enumerate() {
        for x in row {
            *x /= (g.h - j * step).min(step) as f32;
        }
    }
    gaussian(&mut small, w, 1, sigma / step as f32);
    let mut out = vec![0.; g.w * g.h];
    for (j, row) in out.chunks_exact_mut(g.w).enumerate() {
        let y = ((j as f32 + 0.5) / step as f32 - 0.5).max(0.);
        for (i, dst) in row.iter_mut().enumerate() {
            let x = ((i as f32 + 0.5) / step as f32 - 0.5).max(0.);
            *dst = sample(&small, w, x, y);
        }
    }
    out
}

// Separable van Herk max filter. Prefix/suffix blocks keep the cost per
// pixel independent of the width of the facet support.
pub(super) fn dilate(src: &[f32], g: Grid, rx: usize, ry: usize) -> Vec<f32> {
    let mut tmp = vec![0.; src.len()];
    let mut out = vec![0.; src.len()];
    let mut prefix = vec![0.; g.w.max(g.h)];
    let mut suffix = prefix.clone();
    let mut pass = |a: &[f32], b: &mut [f32], width: usize, radius: usize| {
        let size = 2 * radius + 1;
        let h = a.len() / width;
        for (j, row) in a.chunks_exact(width).enumerate() {
            for i in 0..width {
                prefix[i] = if i % size == 0 {
                    row[i]
                } else {
                    row[i].max(prefix[i - 1])
                };
                let l = width - 1 - i;
                suffix[l] = if i == 0 || (l + 1).is_multiple_of(size) {
                    row[l]
                } else {
                    row[l].max(suffix[l + 1])
                };
            }
            for i in 0..width {
                let left = i.saturating_sub(radius);
                let right = (i + radius).min(width - 1);
                b[i * h + j] = if i < radius {
                    prefix[right]
                } else if i + radius >= width {
                    suffix[left]
                } else {
                    suffix[left].max(prefix[right])
                };
            }
        }
    };
    pass(src, &mut tmp, g.w, rx);
    pass(&tmp, &mut out, g.h, ry);
    out
}
