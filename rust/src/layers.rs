//! Composition in straight RGBA. Compute the static fields once per export.
use crate::Mask;
use libm::{expf, powf};

pub fn caption(out: &mut [u8], mask: &Mask, k: f32, s: usize) {
    let x = 960 * s - mask.width / 2;
    let y = 1008 * s - mask.height / 2;
    for (j, row) in mask.data.chunks_exact(mask.width).enumerate() {
        let offset = ((y + j) * 1920 * s + x) * 4;
        for (p, &v) in out[offset..].as_chunks_mut::<4>().0.iter_mut().zip(row) {
            let a = (v as f32 * k + 0.5) as u8;
            if a > 0 {
                p.copy_from_slice(&[255, 255, 255, a]);
            }
        }
    }
}

fn coord(i: usize, s: usize) -> f32 {
    (i as f32 + 0.5) / s as f32
}
fn ease(x: f32) -> f32 {
    let t = x.clamp(0., 1.);
    t * t * (3. - 2. * t)
}
pub struct Veil {
    rgb: Vec<[u8; 3]>,
    alpha: Vec<f32>,
}
impl Veil {
    pub fn new(s: usize) -> Self {
        let size = 1920 * 640 * s * s;
        let mut rgb = Vec::with_capacity(size);
        let mut alpha = Vec::with_capacity(size);
        let xs: Vec<_> = (0..1920 * s)
            .map(|x| {
                let d = coord(x, s) - 960.;
                (
                    d * d / 921600.,
                    0.415 + 0.341 * expf(-d * d / (757. * 757.)),
                )
            })
            .collect();
        for j in 320 * s..960 * s {
            let y = coord(j, s);
            let v = ((y - 708.) / 168.).abs();
            let p = powf(v, 1.5);
            let fade =
                255. * expf(-powf(v, 3.03)) * ease((960. - y) / 75.) * ease((y - 320.) / 75.);
            for &(q, a) in &xs {
                rgb.push([
                    (64.5 - 39. * q + 6. * p) as u8,
                    (62.5 - 31. * q + 18. * p) as u8,
                    (135.5 - 57. * q + 14. * p) as u8,
                ]);
                alpha.push(fade * a)
            }
        }
        Self { rgb, alpha }
    }
    // Quantize opacity on the same CPU path as apply(). The GPU can then
    // composite both layers with integer arithmetic, without float fusion.
    #[cfg(target_arch = "wasm32")]
    pub fn pack(&self, out: &mut Vec<u8>, k: f32) {
        out.resize(self.rgb.len() * 4, 0);
        for ((p, c), v) in out
            .as_chunks_mut::<4>()
            .0
            .iter_mut()
            .zip(&self.rgb)
            .zip(&self.alpha)
        {
            *p = [c[0], c[1], c[2], (v * k + 0.5) as u8];
        }
    }
    pub fn apply(&self, out: &mut [u8], k: f32, s: usize) {
        let offset = 320 * 1920 * s * s * 4;
        for ((p, c), v) in out[offset..]
            .as_chunks_mut::<4>()
            .0
            .iter_mut()
            .zip(&self.rgb)
            .zip(&self.alpha)
        {
            let a = p[3] as u32 * 255;
            let b = ((v * k + 0.5) as u32) * (255 - p[3] as u32);
            if b > 0 {
                for i in 0..3 {
                    p[i] = ((a * p[i] as u32 + b * c[i] as u32 + (a + b) / 2) / (a + b)) as u8
                }
                p[3] = ((a + b + 127) / 255) as u8;
            }
        }
    }
}
pub fn neutral(s: usize) -> Vec<u8> {
    let xs: Vec<_> = (0..1920 * s)
        .map(|x| {
            let u = (coord(x, s) - 960.5) / 1090.;
            expf(-u * u)
        })
        .collect();
    let mut pixels = Vec::with_capacity(1920 * 1080 * s * s * 3);
    for j in 0..1080 * s {
        let y = (coord(j, s) - 612.5) / 392.;
        let t = expf(-y * y);
        for v in &xs {
            let m = v * t;
            pixels.extend_from_slice(&[
                (10. + 27. * m) as u8,
                (15. + 40. * m) as u8,
                (23. + 77. * m) as u8,
            ]);
        }
    }
    pixels
}
pub fn flatten(out: &mut [u8], bg: &[u8]) {
    for (p, c) in out
        .as_chunks_mut::<4>()
        .0
        .iter_mut()
        .zip(bg.as_chunks::<3>().0)
    {
        let a = p[3] as u16;
        for i in 0..3 {
            p[i] = ((a * p[i] as u16 + (255 - a) * c[i] as u16 + 127) / 255) as u8
        }
        p[3] = 255;
    }
}
