// Small independent SIMD module. Reuse each layer's weights across row batches.
export async function loadMatmul() {
  const response = await fetch(new URL('matmul.wasm', import.meta.url))
  if (!response.ok) throw new Error('无法加载矩阵运算模块')
  const {instance} = await WebAssembly.instantiate(await response.arrayBuffer())
  const {memory, scratch, width, rows, multiply} = instance.exports
  const limit = width(), batch = rows()
  const heap = new Float32Array(memory.buffer, scratch())
  return (a, b, out, m, k, n) => {
    if (!Number.isInteger(m) || !Number.isInteger(k) || !Number.isInteger(n) ||
        m < 0 || k < 1 || n < 1 || k > limit || n > limit ||
        a.length !== m * k || b.length !== k * n || out.length !== m * n)
      throw new RangeError('矩阵尺寸不匹配')
    heap.set(b)
    for (let start = 0; start < m; start += batch) {
      const count = Math.min(m - start, batch)
      const offset = k * n + count * k
      heap.set(a.subarray(start * k, (start + count) * k), k * n)
      multiply(count, k, n)
      out.set(heap.subarray(offset, offset + count * n), start * n)
    }
  }
}
