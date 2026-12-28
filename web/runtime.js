// Loaded only by the original-renderer worker. The generated ESM bootstrap
// contains the small package index and integrity hashes for the local parts.
export async function loadOriginalRuntime(progress = () => {}) {
  if (typeof DecompressionStream === 'undefined' || !globalThis.WebAssembly?.instantiateStreaming)
    throw new Error('请使用支持 WebAssembly 和 gzip 解压的新版浏览器')
  const base = new URL('.', import.meta.url)
  progress('正在加载 Python 运行环境')
  const runtime = await import(new URL('pyodide.js', base).href)
  const total = Object.values(runtime.assets).flat().length
  let done = 0
  async function download({name, integrity}) {
    let data
    try {
      const response = await fetch(new URL(name, base), {integrity})
      if (!response.ok) throw new Error(`HTTP ${response.status}`)
      data = await response.blob()
    } catch (cause) {
      throw new Error(`运行环境文件 ${name} 下载或校验失败，请刷新后重试`, {cause})
    }
    progress(`正在加载 Python 运行环境 · ${++done}/${total}`)
    return data
  }

  const files = new Map()
  await Promise.all(Object.entries(runtime.assets).map(async ([name, parts]) => {
    const data = new Blob(await Promise.all(parts.map(download)))
    files.set(new URL(name, base).href, data)
  }))

  // Pyodide requests its normal filenames. Supply the verified local bytes,
  // including the correct type for WebAssembly.instantiateStreaming.
  runtime.useAssetFetch(async url => {
    const data = files.get(String(url))
    if (!data) throw new Error(`找不到运行环境文件 ${url}`)
    if (String(url).endsWith('.wasm')) {
      return new Response(data.stream().pipeThrough(new DecompressionStream('gzip')), {
        headers: {'Content-Type': 'application/wasm'}
      })
    }
    return new Response(data)
  })
  try {
    progress('正在启动 Python')
    const py = await runtime.loadPyodide({
      indexURL: base.href, packageBaseUrl: base.href, lockFileContents: runtime.lock
    })
    progress('正在安装图像和字体处理库')
    const errors = []
    await py.loadPackage(Object.keys(runtime.lock.packages), {
      messageCallback: () => {}, errorCallback: error => errors.push(error)
    })
    if (errors.length) throw new Error(errors.join('\n'))
    return py
  } finally {
    files.clear()
  }
}
