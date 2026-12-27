// pnpm build && node web/test-native.mjs [--full]
// Compare the real browser downloads with a separate render.py CPU invocation.
import assert from 'node:assert/strict'
import { execFileSync, spawn, spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { once } from 'node:events'
import { createReadStream, existsSync } from 'node:fs'
import { mkdir, readFile } from 'node:fs/promises'
import { createInterface } from 'node:readline'
import { chromium } from 'playwright-core'

const out = '.work/native-test'
const uv = ['run', '--frozen', '--extra', 'web']
const python = execFileSync('uv', [...uv, 'python', '-c', 'import sys; print(sys.executable)'], {encoding:'utf8'}).trim()
const chrome = [process.env.CHROME_PATH, 'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', '/usr/bin/chromium',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'].find(p => p && existsSync(p))
const clipTimeout = 5 * 60 * 1000
const fullTimeout = 2 * 60 * 60 * 1000
const title = '寒霜之主', subtitle = '永恒的守望者'

async function within(task, ms, label) {
  let timer
  const expired = new Promise((_, reject) => {
    timer = setTimeout(() => reject(Error(label+' timed out')), ms)
  })
  try {
    return await Promise.race([task, expired])
  } finally {
    clearTimeout(timer)
  }
}

async function sha256(path) {
  const hash = createHash('sha256')
  for await (const chunk of createReadStream(path)) hash.update(chunk)
  return hash.digest('hex')
}

function render(...args) {
  execFileSync('uv', [...uv, 'render.py', '--device', 'cpu', ...args], {stdio:'inherit'})
}

function probe(path, count, width) {
  const fields = 'stream=codec_name,codec_type,pix_fmt,width,height,r_frame_rate,avg_frame_rate,' +
    'time_base,duration_ts,nb_frames,color_range,color_space,color_transfer,color_primaries:frame=pts'
  const {streams, frames} = JSON.parse(execFileSync('ffprobe',
    ['-v', 'error', '-show_entries', fields, '-of', 'json', path], {timeout:clipTimeout}))
  const kind = path.split('.').at(-1)
  const [codec, pixel] = {png:['png','rgba'], mov:['qtrle','argb'], mp4:['h264','yuv420p']}[kind]
  assert.equal(streams.length, 1, path)
  const s = streams[0]
  assert.deepEqual([s.codec_type, s.codec_name, s.pix_fmt, s.width, s.height],
    ['video', codec, pixel, width, width*9/16], path)
  assert.equal(frames.length, count, path)
  if (kind !== 'png') {
    assert.deepEqual([s.r_frame_rate, s.avg_frame_rate, s.time_base, s.duration_ts, +s.nb_frames],
      ['60/1', '60/1', '1/60000', 1000*count, count], path)
    frames.forEach(({pts}, i) => assert.equal(pts, i*1000, path+' PTS #'+i))
  }
  return s
}

// Reuse one buffer per decoder. Raw ARGB/RGBA comparison includes even fully transparent pixels.
// H.264 stays planar YUV420P, with no RGB conversion or chroma upsampling.
async function* rawFrames(stream, size) {
  const frame = Buffer.allocUnsafe(size)
  let used = 0
  for await (const chunk of stream) {
    for (let offset=0; offset<chunk.length;) {
      const copied = chunk.copy(frame, used, offset)
      offset += copied
      used += copied
      if (used === size) {
        yield frame
        used = 0
      }
    }
  }
  assert.equal(used, 0, 'Truncated raw frame')
}

async function compare(name, start, count, width=1920) {
  const paths = [out+'/cli'+name, out+'/web'+name]
  const [ref, file] = paths.map(path => probe(path, count, width))
  assert.deepEqual(file, ref, name)
  const size = width * file.height * (file.pix_fmt === 'yuv420p' ? 1.5 : 4)
  const decoders = paths.map(path => spawn('ffmpeg', ['-nostdin', '-v', 'error', '-xerror', '-i', path,
    '-map', '0:v:0', '-vsync', '0', '-pix_fmt', '+'+file.pix_fmt, '-threads', '1',
    '-c:v', 'rawvideo', '-f', 'rawvideo', 'pipe:1'], {stdio:['ignore','pipe','inherit'], timeout:clipTimeout}))
  const exits = decoders.map(proc => once(proc, 'close'))
  try {
    const readers = decoders.map(proc => rawFrames(proc.stdout, size))
    for (let i=0; i<=count; i++) {
      const [a,b] = await Promise.all(readers.map(r => r.next()))
      assert.equal(a.done, i === count, paths[0])
      assert.equal(b.done, i === count, paths[1])
      if (!a.done && !a.value.equals(b.value)) {
        const offset = a.value.findIndex((v,j) => v !== b.value[j])
        assert.fail(name+' F'+(start+i)+' '+file.pix_fmt+' byte '+offset+
          ': CLI '+a.value[offset]+', browser '+b.value[offset])
      }
    }
    for (const [code] of await Promise.all(exits)) assert.equal(code, 0, 'Decoder failed')
    console.log(paths[1], width+'×'+file.height, file.codec_name, file.pix_fmt,
      count+' frames, '+(size*count)+' decoded bytes identical'+(count>1?', 60 fps / PTS OK':''))
  } finally {
    decoders.forEach(proc => proc.kill())
  }
  // Report container equality separately. Some encoder builds embed variable metadata.
  const [cli, web] = await Promise.all(paths.map(sha256))
  console.log(paths[1], 'SHA-256', web, cli === web ? '(identical file)' : '(CLI '+cli+')')
}

async function download(page, name, {preview=false, timeout=clipTimeout}={}) {
  const kind = name.split('.').at(-1)
  await page.selectOption('#nativeFormat', kind)
  const received = new Promise(resolve => page.once('download', resolve))
  let image
  if (preview) page.on('response', res => {
    if (res.request().resourceType() === 'image' && res.url().includes('/api/files/')) image = res
  })
  await page.click(preview ? '#nativePreview' : '#nativeSubmit')
  await page.locator('#nativeSubmit:enabled').waitFor({timeout})
  assert.ok(await page.isVisible('#nativeDownload'), await page.textContent('#nativeMessage'))
  if (preview) {
    await page.waitForFunction(() => document.querySelector('#nativeImage').naturalWidth === 3840)
    await page.click('#nativeDownload')
  }
  const file = await within(received, 30000, 'Browser download')
  assert.ok(file.suggestedFilename().endsWith('.'+kind), file.suggestedFilename())
  const path = out+'/web'+name
  await within(file.saveAs(path), clipTimeout, 'Saving '+path)
  if (preview) assert.ok((await image.body()).equals(await readFile(path)), 'Preview differs from PNG')
  console.log('Downloaded', file.suggestedFilename())
}

function stopServer(server) {
  if (!server.pid || server.exitCode !== null || server.signalCode !== null) return
  // SIGTERM runs server_close() on POSIX. Windows needs the whole render/FFmpeg tree.
  if (process.platform === 'win32') {
    const result = spawnSync('taskkill', ['/PID', String(server.pid), '/T', '/F'],
      {stdio:'ignore', timeout:10000, windowsHide:true})
    if (result.status === 0) return
  }
  server.kill()
}

async function withEditor(browser, test) {
  const server = spawn(python, ['-m', 'tools.web_render', '--port', '0'], {stdio:['ignore','pipe','inherit']})
  const lines = createInterface({input:server.stdout})
  let page
  try {
    const closed = once(server, 'exit').then(([code]) => { throw Error('Server exited ('+code+')') })
    const [url] = await within(Promise.race([once(lines, 'line'), closed]), 30000, 'Starting renderer')
    assert.match(url, /^http:\/\/127\.0\.0\.1:\d+\/$/)
    page = await browser.newPage({viewport:{width:1440, height:900}, acceptDownloads:true})
    const errors = []
    page.on('pageerror', err => errors.push(err))
    await page.goto(url, {waitUntil:'networkidle'})
    await page.click('#export')
    await page.click('#nativeMode')
    await page.locator('#nativeSubmit:enabled').waitFor()
    await test(page)
    assert.deepEqual(errors, [])
  } finally {
    lines.close()
    stopServer(server)
    await page?.close()
  }
}

async function quick(page) {
  await page.fill('#nativeTitle', title)
  await page.fill('#nativeSubtitle', subtitle)
  await page.selectOption('#nativeResolution', '4k')
  await page.selectOption('#nativeLayer', 'both')
  await page.fill('#nativeSharpness', '1.5')
  await page.uncheck('#nativeLights')
  await page.uncheck('#nativeLine')
  await page.fill('#nativeFrame', '135')
  await download(page, '-zh.png', {preview:true})
  await compare('-zh.png', 135, 1, 3840)

  await page.click('#nativeOriginal')
  await page.selectOption('#nativeResolution', '1080p')
  await page.fill('#nativeTitle', title)
  await page.uncheck('#nativeSub')
  await page.uncheck('#nativeBurst')
  await page.selectOption('#nativeFormat', 'mov')
  await page.fill('#nativeStart', '39')
  await page.fill('#nativeEnd', '46')
  for (const kind of ['mov','mp4']) {
    await download(page, '-short.'+kind)
    await compare('-short.'+kind, 39, 7)
  }
}

async function full(browser, kind) {
  await withEditor(browser, async page => {
    await page.click('#nativeOriginal')
    await page.selectOption('#nativeResolution', '1080p')
    let previous
    page.on('response', async res => {
      if (!res.url().includes('/api/jobs/')) return
      const info = await res.json().catch(() => null)
      if (info && previous !== info.completed) {
        previous = info.completed
        console.log(kind, previous+'/'+info.total)
      }
    })
    await download(page, '.'+kind, {timeout:fullTimeout})
  })
  await compare('.'+kind, -12, 312)
}

await mkdir(out, {recursive:true})
render('--4k', '--title', title, '--subtitle', subtitle, '--no-lights', '--no-line', '--layer', 'both',
  '--sharpness', '1.5', '--frame', '135', '-o', out+'/cli-zh.png')
render('--title', title, '--no-subtitle', '--no-burst', '--start', '39', '--end', '46',
  '-o', out+'/cli-short.mov', '--preview', out+'/cli-short.mp4')
const browser = await chromium.launch({executablePath:chrome, headless:true})
try {
  await withEditor(browser, quick)
  if (process.argv.includes('--full')) {
    if (!process.argv.includes('--reuse-baseline')) {
      render('-o', out+'/cli.mov', '--preview', out+'/cli.mp4')
    }
    const results = await Promise.allSettled([full(browser, 'mov'), full(browser, 'mp4')])
    for (const result of results) if (result.status === 'rejected') throw result.reason
  }
} finally {
  await browser.close()
}
