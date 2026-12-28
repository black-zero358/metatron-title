// Test the actual static site, without the Python renderer or any loopback API.
import assert from 'node:assert/strict'
import {execFileSync} from 'node:child_process'
import {createHash} from 'node:crypto'
import {createReadStream,existsSync} from 'node:fs'
import {readFile,mkdir,writeFile} from 'node:fs/promises'
import {createServer} from 'node:http'
import {unzipSync} from 'fflate'
import {chromium} from 'playwright-core'

const full=process.argv.includes('--full')
const out='.work/web/'+(process.env.WEB_URL?'online':'local')+'-wasm'
await mkdir(out,{recursive:true})
const files=JSON.parse(await readFile('.work/web/public.json','utf8'))
const types={css:'text/css',js:'text/javascript',html:'text/html',woff2:'font/woff2',svg:'image/svg+xml',wasm:'application/wasm'}
const server=createServer(async(req,res)=>{
  const name=req.url.slice(1)||'index.html'
  if (!files.includes(name)) return res.writeHead(404).end()
  res.setHeader('Content-Type',types[name.split('.').pop()]||'text/plain')
  res.end(await readFile('.work/web/dist/'+name))
})
const cli='rust/target/release/metatron'+(process.platform==='win32'?'.exe':'')
execFileSync('cargo',['build','--manifest-path','rust/Cargo.toml','--locked','--release','--target-dir','rust/target'],{stdio:'inherit'})
const render=(file,...args)=>execFileSync(cli,[...args,'-o',out+'/'+file],{stdio:'inherit'})
async function digest(file) {
  const hash=createHash('sha256')
  for await (const chunk of createReadStream(out+'/'+file)) hash.update(chunk)
  return hash.digest('hex')
}
function probe(file,width,count,codec) {
  const {streams,frames}=JSON.parse(execFileSync('ffprobe',['-v','error','-show_entries',
    'stream=width,height,codec_name,pix_fmt,avg_frame_rate:frame=pts_time','-of','json',out+'/'+file]))
  assert.equal(streams.length,1)
  const s=streams[0]
  assert.deepEqual([s.width,s.height,s.codec_name],[width,width*9/16,codec])
  if (codec==='qtrle') assert.equal(s.pix_fmt,'argb')
  assert.equal(frames.length,count)
  for (const [i,f] of frames.entries()) assert.ok(Math.abs(+f.pts_time-i/60)<0.00001,'timestamp '+i)
}
function pixels(name) {
  return execFileSync('ffmpeg',['-v','error','-xerror','-i',out+'/'+name,'-pix_fmt','rgba','-f','rawvideo','-'],
    {maxBuffer:40*1024*1024})
}
const chrome=[process.env.CHROME_PATH,'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe','/usr/bin/chromium',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'].find(p=>p&&existsSync(p))
const browser=await chromium.launch({executablePath:chrome,headless:true})
try {
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve))
  const site=new URL(process.env.WEB_URL || 'http://127.0.0.1:'+server.address().port)
  const page=await browser.newPage({acceptDownloads:true,viewport:{width:1366,height:768}})
  const errors=[],requests=[]
  page.on('pageerror',e=>errors.push(e.message))
  page.context().on('request',req=>{
    const url=new URL(req.url())
    if (!url.protocol.startsWith('http')) return
    if (url.origin!==site.origin || url.pathname.startsWith('/api/')) errors.push(url.origin+url.pathname)
    requests.push(url.pathname)
  })
  page.setDefaultTimeout(60000)
  const el=id=>page.locator('#'+id)
  const fill=(id,v)=>el('native'+id).fill(String(v))
  const select=(id,v)=>el('native'+id).selectOption(v)
  const range=async(a,b)=>{await fill('Start',a);await fill('End',b)}
  async function download(file,preview=false) {
    await select('Format',file.split('.').pop())
    const started=Date.now()
    const received=new Promise(resolve=>page.once('download',resolve))
    await el(preview?'nativePreview':'nativeSubmit').click()
    await page.locator('#nativeSubmit:enabled').waitFor({timeout:1800000})
    assert.ok(await el('nativeDownload').isVisible(),await el('nativeMessage').textContent())
    if (preview) {
      await el('nativeImage').waitFor({state:'visible'})
      await el('nativeDownload').click()
    }
    let timer
    try {
      const d=await Promise.race([received,new Promise((_,reject)=>{
        timer=setTimeout(()=>reject(Error('Missing download '+file)),30000)
      })])
      await d.saveAs(out+'/'+file)
    } finally {clearTimeout(timer)}
    console.log(file,Date.now()-started,'ms',await digest(file))
  }
  await page.goto(site.href,{waitUntil:'networkidle'})
  await el('export').click()
  assert.equal(await el('wasmMode').getAttribute('aria-pressed'),'true')
  assert.equal(requests.some(p=>p.endsWith('.wasm')),false,'WASM should load on demand')
  await page.screenshot({path:out+'/panel.png'})
  // This suite checks the optional Rust engine. test-release exercises the default.
  await el('browserEngine').selectOption('rust')
  await el('nativeSubmit').click()
  await el('nativeCancel').click()
  await page.locator('#nativeSubmit:enabled').waitFor()
  assert.match(await el('nativeMessage').textContent(),/取消/)
  await fill('Title','寒霜之主')
  await fill('Subtitle','永恒的守望者')
  const words=['--title','寒霜之主','--subtitle','永恒的守望者']
  await select('Resolution','4k')
  await select('Layer','all')
  await fill('Sharpness',1.5)
  await fill('Frame',135)
  await download('zh.png',true)
  render('ref.png',...words,'--4k','--frame','135','--layer','all','--sharpness','1.5')
  const rgba=pixels('zh.png')
  assert.equal(rgba.length,3840*2160*4)
  assert.ok(rgba.equals(pixels('ref.png')),'4K RGBA mismatch')
  await select('Layer','title')
  await select('Resolution','1080p')
  await fill('Sharpness','')
  await select('Format','mov')
  await range(39,46)
  await download('zh.mov')
  render('ref.mov',...words,'--start','39','--end','46')
  assert.equal(await digest('zh.mov'),await digest('ref.mov'),'Chinese MOV differs')
  probe('zh.mov',1920,7,'qtrle')
  await range(257,259)
  await download('exit.zip')
  const frames=unzipSync(await readFile(out+'/exit.zip'))
  assert.deepEqual(Object.keys(frames),['06857.png','06858.png'])
  await writeFile(out+'/exit.png',frames['06857.png'])
  render('exit-ref.png',...words,'--frame','257')
  assert.ok(pixels('exit.png').equals(pixels('exit-ref.png')),'Wipe mismatch')
  if (await page.evaluate(async()=>globalThis.VideoEncoder && (await VideoEncoder.isConfigSupported({
    codec:'avc1.64002a',width:1920,height:1080,framerate:60,bitrate:18000000})).supported)) {
    await range(134,137)
    await download('zh.mp4')
    probe('zh.mp4',1920,3,'h264')
  } else console.log('H.264 not available in this browser')
  assert.ok(requests.some(p=>p.endsWith('/worker.js')))
  assert.ok(requests.some(p=>p.endsWith('.wasm')))
  if (full) {
    // Include a different title and a non-keyframe starting point at UHD.
    await select('Resolution','4k')
    await range(16,19)
    await download('zh-4k.mov')
    render('zh-4k-ref.mov',...words,'--4k','--start','16','--end','19')
    probe('zh-4k.mov',3840,3,'qtrle')
    assert.equal(await digest('zh-4k.mov'),await digest('zh-4k-ref.mov'),'UHD MOV differs')
    await select('Resolution','1080p')
    for (const [name,title,subtitle] of [
      ['matrix'], ['custom','永恒超验统辖矩阵','全域监护者']
    ]) {
      await el('nativeOriginal').click()
      if (title) {
        await fill('Title',title)
        await fill('Subtitle',subtitle)
      }
      await range(-12,300)
      const file=name+'.mov', reference=name+'-ref.mov'
      await download(file)
      render(reference,...(title ? ['--title',title,'--subtitle',subtitle] : []))
      probe(file,1920,312,'qtrle')
      assert.equal(await digest(file),await digest(reference),name+' MOV differs')
    }
  }
  assert.deepEqual(errors,[])
  console.log('Browser/CLI parity passed, no renderer API calls',site.origin)
} finally {
  await browser.close()
  server.close()
}
