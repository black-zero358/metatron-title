// After pnpm build: CHROME_PATH=/path/to/chrome node web/test-gpu.mjs [--swiftshader]
// Optional test. Exercise the GPU pass directly so a WASM fallback cannot mask a failure.
import assert from 'node:assert/strict'
import {existsSync} from 'node:fs'
import {createServer} from 'node:http'
import {basename} from 'node:path'
import {build} from 'esbuild'
import {chromium} from 'playwright-core'

// Served as a module worker on a loopback-only origin, like the export worker.
// Read back VideoFrames only in the test, before H.264 can alter the pixels.
async function compare({resolution,layer,frames}) {
  const {compositor}=await import('./gpu.js')
  const {createRenderer}=await import('./wasm.js')
  const renderer=await createRenderer({
    resolution,layer,format:'mp4',title:'璀璨苍穹',subtitle:'永恒的守望者',
    lights:true,line:true,burst:true
  })
  const {width,height}=renderer
  let reused=0
  const gpu=await compositor({...renderer,veil(n) {
    if (layer!=='all') throw Error('Unexpected veil on '+layer)
    const strip=renderer.veil(n)
    if (strip.key>0 && !strip.rgba) reused++
    return strip
  }})
  const bytes=new Uint8Array(width*height*4)
  try {
    for (const n of frames) {
      const frame=await gpu.frame(n,{timestamp:Math.round((n+12)*1e6/60)})
      try {await frame.copyTo(bytes,{format:'RGBA'})} finally {frame.close()}
      const ref=renderer.rgba(n,true)
      for (let i=0;i<bytes.length;i++) {
        if (bytes[i]!==ref[i]) throw Error(`${resolution} ${layer} F${n} RGBA byte ${i}: GPU ${bytes[i]}, WASM ${ref[i]}`)
      }
    }
  } finally {
    gpu.close()
  }
  return {reused,compared:frames.length*bytes.length}
}

const bundle=await build({
  entryPoints:['web/gpu.js','web/wasm.js'],loader:{'.wasm':'file','.bin':'file'},
  format:'esm',bundle:true,write:false,outdir:'.work/gpu-test'
})
const files=new Map(bundle.outputFiles.map(f=>['/'+basename(f.path),f.contents]))
files.set('/check.js',`self.onmessage=({data})=>(${compare})(data).then(
  result=>postMessage({result}),error=>postMessage({error:error.message})
)`)
files.set('/','<!doctype html><title>WebGPU regression</title>')
const server=createServer((req,res)=>{
  if (!files.has(req.url)) return res.writeHead(404).end()
  const type=req.url==='/' ? 'text/html' : req.url.endsWith('.js') ? 'text/javascript' :
    req.url.endsWith('.wasm') ? 'application/wasm' : 'application/octet-stream'
  res.writeHead(200,{'Content-Type':type}).end(files.get(req.url))
})
const executablePath=[process.env.CHROME_PATH,'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe','/usr/bin/chromium',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'].find(p=>p&&existsSync(p))
const args=process.argv.includes('--swiftshader') ?
  ['--use-angle=swiftshader','--enable-unsafe-webgpu','--enable-features=Vulkan','--use-vulkan=swiftshader','--ignore-gpu-blocklist'] : []
const browser=await chromium.launch({executablePath,headless:true,args})
try {
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve))
  const page=await browser.newPage()
  await page.goto('http://127.0.0.1:'+server.address().port)
  // Includes zero, varying and repeated nonzero veil strength, plus a return to zero.
  const frames=[-12,17,41,45,135,136,257,299]
  for (const resolution of ['1080p','4k']) for (const layer of ['both','all']) {
    const {reused,compared}=await page.evaluate(spec=>new Promise((resolve,reject)=>{
      const worker=new Worker('/check.js',{type:'module'})
      worker.onmessage=({data})=>{
        worker.terminate()
        if (data.error) reject(Error(data.error))
        else resolve(data.result)
      }
      worker.onerror=e=>{worker.terminate();reject(Error(e.message))}
      worker.postMessage(spec)
    }),{resolution,layer,frames})
    assert.equal(reused>0,layer==='all','Expected cached veil at F136 for all layers')
    console.log(resolution,layer,frames.length,'frames,',compared,'identical RGBA bytes')
  }
} finally {
  await browser.close()
  server.close()
}
