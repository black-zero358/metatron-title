// Row-major float32 matrix product for the browser's fitted material layers.
// Operate on a small copy so the Python and Rust heaps can grow independently.
#![no_std]

use core::arch::wasm32::*;

const WIDTH: usize = 224;
const ROWS: usize = 512;
// Two rows of 16 outputs leave eight SIMD accumulators live.
const R: usize = 2;
const V: usize = 4;
static mut SCRATCH: [f32; WIDTH * (WIDTH + 2 * ROWS)] = [0.0; WIDTH * (WIDTH + 2 * ROWS)];

#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! {
    unreachable()
}

#[no_mangle]
pub extern "C" fn scratch() -> *mut f32 {
    core::ptr::addr_of_mut!(SCRATCH).cast()
}

#[no_mangle]
pub extern "C" fn width() -> usize {
    WIDTH
}

#[no_mangle]
pub extern "C" fn rows() -> usize {
    ROWS
}

// Each SIMD lane accumulates one output column, in increasing depth order.
// No reassociation, approximate arithmetic or fused multiply-add.
#[inline(always)]
unsafe fn tile<const HEIGHT: usize>(
    a: *const f32,
    b: *const f32,
    out: *mut f32,
    k: usize,
    n: usize,
) {
    let zero = f32x4_splat(0.0);
    let mut sums = [[zero; V]; HEIGHT];
    for p in 0..k {
        let mut weights = [zero; V];
        for j in 0..V {
            weights[j] = v128_load(b.add(p * 4 * V + j * 4).cast());
        }
        for i in 0..HEIGHT {
            let value = f32x4_splat(*a.add(i * k + p));
            for j in 0..V {
                sums[i][j] = f32x4_add(sums[i][j], f32x4_mul(value, weights[j]));
            }
        }
    }
    for i in 0..HEIGHT {
        for j in 0..V {
            v128_store(out.add(i * n + j * 4).cast(), sums[i][j]);
        }
    }
}

// The worker writes B[k,n] and A[m,k] into the scratch area in that order.
// Dimension checks bound every raw pointer access, including the result C[m,n].
#[no_mangle]
pub unsafe extern "C" fn multiply(m: usize, k: usize, n: usize) {
    assert!(m <= ROWS && k <= WIDTH && n <= WIDTH && k > 0 && n > 0);
    let b = scratch();
    let a = b.add(k * n);
    let out = a.add(m * k);
    let mut col = 0;
    let mut panel = [f32x4_splat(0.0); WIDTH * V];
    while col + 4 * V <= n {
        // Pack each weight panel contiguously for reuse by every row.
        for p in 0..k {
            for j in 0..V {
                panel[p * V + j] = v128_load(b.add(p * n + col + j * 4).cast())
            }
        }
        let weights = panel.as_ptr().cast();
        let mut row = 0;
        while row + R <= m {
            tile::<R>(a.add(row * k), weights, out.add(row * n + col), k, n);
            row += R;
        }
        while row < m {
            tile::<1>(a.add(row * k), weights, out.add(row * n + col), k, n);
            row += 1;
        }
        col += 4 * V;
    }
    // Final RGB/RGBA layer and any leftover columns.
    for i in 0..m {
        for j in col..n {
            let mut sum = 0.0;
            for p in 0..k {
                sum += *a.add(i * k + p) * *b.add(p * n + j);
            }
            *out.add(i * n + j) = sum;
        }
    }
}
