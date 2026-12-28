// Run the built "original" worker offline. No web server or browser required.
import {createHash} from 'node:crypto'
import {createWriteStream} from 'node:fs'
import {access, mkdir, readFile} from 'node:fs/promises'
import {dirname, extname} from 'node:path'
import {pipeline} from 'node:stream/promises'
import {parseArgs} from 'node:util'
import {isMainThread, parentPort, Worker, workerData} from 'node:worker_threads'

const dist = new URL('../.work/web/dist/', import.meta.url)
const entry = new URL('worker.js', dist)

// The browser worker fetches only sibling files. Check the same SHA-256
// integrity attributes as the browser, and never fall back to a network URL.
async function localFetch(url, {integrity} = {}) {
  if (new URL('.', url).href !== dist.href || !/^[\w.-]+$/.test(url.pathname.split('/').pop()))
    throw Error(`不支持的资源路径 ${url}`)
  const bytes = await readFile(url)
  if (integrity && integrity !== 'sha256-' + createHash('sha256').update(bytes).digest('base64'))
    throw Error(`资源校验失败 ${url}`)
  return new Response(bytes)
}

async function runWorker() {
  // Keep Pyodide on its browser bootstrap so it uses the packaged wheels.
  // These globals exist only inside this disposable Node worker thread.
  globalThis.self = globalThis
  globalThis.WorkerGlobalScope = globalThis.constructor
  globalThis.location = entry
  globalThis.fetch = localFetch
  globalThis.postMessage = message => parentPort.postMessage(message)
  globalThis.process = undefined
  await import(entry.href)
  await self.onmessage({data: workerData})
}

async function render(job) {
  const worker = new Worker(new URL(import.meta.url), {workerData: job})
  try {
    return await new Promise((resolve, reject) => {
      worker.once('error', reject)
      worker.once('exit', code => reject(Error(`渲染线程提前退出（${code}）`)))
      worker.on('message', ({blob, error, status, completed, total}) => {
        if (error) reject(Error(error))
        else if (blob) resolve(blob)
        else console.error(status || `${completed}/${total}`)
      })
    })
  } finally {
    await worker.terminate()
  }
}

async function main() {
  const args = process.argv.slice(2)
  // parseArgs normally treats a negative positional value as another option.
  for (let i = 0; i + 1 < args.length; i++) {
    if (/^--(start|end|frame)$/.test(args[i]) && /^-\d+$/.test(args[i + 1]))
      args.splice(i, 2, args[i] + '=' + args[i + 1])
  }
  const string = {type: 'string'}, flag = {type: 'boolean'}
  const {values: v} = parseArgs({args, options: {
    help: {...flag, short: 'h'}, output: {...string, short: 'o'},
    title: string, subtitle: string, layer: string, sharpness: string,
    start: string, end: string, frame: string, '4k': flag, 'no-subtitle': flag,
    'no-line': flag, 'no-lights': flag, 'no-burst': flag
  }})
  if (v.help) {
    console.log(`Node.js 22+，先运行 pnpm build。使用网页「原版算法」在本机离线重算。
  node tools/render_wasm.mjs --start 134 --end 137 -o output/title.mov
  node tools/render_wasm.mjs --frame 17 --4k -o output/title.png
  --title 主标题  --subtitle 副标题  --layer title|caption|shade|both|all
  --sharpness 0..2  --no-subtitle  --no-line  --no-lights  --no-burst
帧范围为 [-12, 300)，结束帧不包含在内。默认输出 1080p 主效果层。`)
    return
  }
  if (Number(process.versions.node.split('.')[0]) < 22) throw Error('需要 Node.js 22 或更新版本')
  if (!v.output) throw Error('请用 -o 指定输出文件，使用 --help 查看示例')
  let sheet
  try {
    await access(entry)
    sheet = JSON.parse(await readFile(new URL('../sheet.json', dist), 'utf8'))
  } catch {
    throw Error('缺少网页构建文件，请先运行 pnpm build')
  }
  const frame = v.frame === undefined ? null : Number(v.frame)
  const format = frame === null ? 'mov' : 'png'
  if (extname(v.output).toLowerCase() !== '.' + format)
    throw Error('单帧请用 --frame 帧号 -o 文件.png，视频请用 -o 文件.mov')
  if (frame !== null && (v.start !== undefined || v.end !== undefined))
    throw Error('单帧 --frame 不能与 --start 或 --end 同时使用')
  const start = frame ?? Number(v.start ?? sheet.start)
  const end = frame === null ? Number(v.end ?? sheet.end) : frame + 1
  if (!Number.isInteger(start) || !Number.isInteger(end) ||
      start < sheet.start || start >= end || end > sheet.end)
    throw Error(`帧范围须满足 ${sheet.start} ≤ 开始帧 < 结束帧 ≤ ${sheet.end}`)
  const sharpness = v.sharpness === undefined ? null : Number(v.sharpness)
  if (sharpness !== null && !(sharpness >= 0 && sharpness <= 2))
    throw Error('--sharpness 必须在 0 到 2 之间')
  const layer = v.layer ?? 'title'
  if (!['title', 'caption', 'shade', 'both', 'all'].includes(layer)) throw Error('不支持的图层')
  const spec = {
    engine: 'original', format, start, end, frame, layer, sharpness,
    resolution: v['4k'] ? '4k' : '1080p',
    title: v.title ?? sheet.title, subtitle: v.subtitle ?? sheet.subtitle,
    noSubtitle: !!v['no-subtitle'], lights: !v['no-lights'], line: !v['no-line'], burst: !v['no-burst']
  }
  const blob = await render({spec, fps: sheet.fps, origin: sheet.origin})
  await mkdir(dirname(v.output), {recursive: true})
  await pipeline(blob.stream(), createWriteStream(v.output))
  console.log(v.output)
}

if (isMainThread) {
  main().catch(error => {
    console.error(error.message)
    process.exitCode = 1
  })
} else {
  await runWorker()
}
