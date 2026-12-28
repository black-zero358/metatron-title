// Compare the shipped UI against samples-v1, never the Rust CLI.
// WEB_URL can point to a Pages preview or the production site.
import assert from 'node:assert/strict'
import {execFileSync} from 'node:child_process'
import {createHash} from 'node:crypto'
import {createReadStream,existsSync} from 'node:fs'
import {readFile,mkdir} from 'node:fs/promises'
import {createServer} from 'node:http'
import {chromium} from 'playwright-core'
import {release} from './release-files.js'
import {reference,source} from './source.js'

const preset={
  engine:'auto',resolution:'1080p',format:'mov',title:reference[0],subtitle:reference[1],
  noSubtitle:false,lights:true,line:true,burst:true,layer:'title',start:-12,end:300,sharpness:null
}
for (const edit of [{title:'Matrix'},{subtitle:'edited'},{noSubtitle:true},{lights:false},
  {line:false},{burst:false},{layer:'all'},{sharpness:0.5},{engine:'original'}]) {
  assert.equal(source({...preset,...edit}).kind,'original',JSON.stringify(edit))
}
assert.equal(source(preset).name,'1080p-BossTitle.mov')
assert.equal(source({...preset,start:0}).kind,'movie')
assert.equal(source({...preset,resolution:'4k',sharpness:0}).kind,'original')
assert.equal(source({...preset,layer:'caption'}).name,'1080p-Caption.mov')
assert.equal(source({...preset,layer:'shade'}).name,'1080p-Shade.mov')

const out='.work/web/release-test'
await mkdir(out,{recursive:true})
const files=JSON.parse(await readFile('.work/web/public.json','utf8'))
const server=createServer(async(req,res)=>{
  const name=req.url.slice(1)||'index.html'
  if (!files.includes(name) || name.startsWith('_')) return res.writeHead(404).end()
  const types={css:'text/css',js:'text/javascript',html:'text/html',woff2:'font/woff2',svg:'image/svg+xml',wasm:'application/wasm'}
  res.setHeader('Content-Type',types[name.split('.').pop()]||'application/octet-stream')
  res.end(await readFile('.work/web/dist/'+name))
})
const executablePath=[process.env.CHROME_PATH,'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe','/usr/bin/chromium',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'].find(p=>p&&existsSync(p))
const browser=await chromium.launch({executablePath,headless:true})
try {
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve))
  const site=new URL(process.env.WEB_URL || 'http://127.0.0.1:'+server.address().port)
  const page=await browser.newPage({acceptDownloads:true,viewport:{width:1366,height:768}})
  const errors=[],requests=[]
  page.on('pageerror',e=>errors.push(e.message))
  page.context().on('request',req=>{
    const url=new URL(req.url())
    if (!url.protocol.startsWith('http')) return
    if (url.origin!==site.origin && !(url.origin==='https://metatron-title.pages.dev' && url.pathname.startsWith('/samples-v1/'))) errors.push(url.origin)
    if (url.pathname.startsWith('/api/')) errors.push(url.pathname)
    requests.push(url.pathname)
  })
  page.setDefaultTimeout(90000)
  const el=id=>page.locator('#'+id)
  async function digest(file) {
    const hash=createHash('sha256')
    for await (const part of createReadStream(out+'/'+file)) hash.update(part)
    return hash.digest('hex')
  }
  async function sameAsLocal(file,...args) {
    const local='local-'+file
    execFileSync(process.execPath,['tools/render_wasm.mjs',...args,'-o',out+'/'+local],
      {stdio:'inherit'})
    assert.equal(await digest(file),await digest(local),file+' differs from offline worker')
    console.log(file,'identical to local WASM')
  }
  async function save(file,{preview=false,asset=false}={}) {
    await el('nativeFormat').selectOption(file.split('.').pop())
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
        timer=setTimeout(()=>reject(Error('Missing download '+file)),60000)
      })])
      if (asset) assert.equal(d.suggestedFilename(),file)
      await d.saveAs(out+'/'+file)
      await d.delete()
    } finally {clearTimeout(timer)}
    const sha=await digest(file)
    if (asset) assert.equal(sha,release(file).sha256)
    console.log(file,sha,await el('nativeMessage').textContent())
  }
  function rgba(file) {
    const output=execFileSync('ffmpeg',['-v','error','-i',out+'/'+file,'-pix_fmt','rgba',
      '-f','framehash','-hash','sha256','-'],{encoding:'utf8'})
    return output.trim().split('\n').filter(s=>!s.startsWith('#')).map(l=>l.split(',').pop().trim())
  }
  await page.goto(site.href,{waitUntil:'networkidle'})
  await el('viewSamples').click()
  await page.locator('[data-sample="zh-Demo.mp4"]').click()
  await el('sampleVideo').waitFor({state:'visible'})
  assert.match(await el('sampleMessage').textContent(),/校验通过/)
  if (await el('sampleVideo').evaluate(v=>v.canPlayType('video/mp4; codecs="avc1.64002A"'))) {
    await page.waitForFunction(()=>document.getElementById('sampleVideo').readyState>=2)
    await el('sampleVideo').evaluate(v=>v.play())
    assert.ok(await el('sampleVideo').evaluate(v=>v.currentTime<1))
  }
  await page.keyboard.press('Escape')
  await page.locator('#wasmMode[aria-pressed="true"]').waitFor({state:'attached'})
  await el('export').click()
  assert.equal(await el('browserEngine').inputValue(),'auto')
  await el('nativeDemo').click()
  await save('zh-Demo.mp4',{asset:true})
  assert.match(await el('releaseSha').textContent(),new RegExp(release('zh-Demo.mp4').sha256))
  await el('nativeOriginal').click()
  assert.ok(await el('nativeDownload').isHidden())
  assert.ok(await el('fileProof').isHidden())
  await save('1080p-Isolated.mp4',{asset:true})
  await el('nativeFrame').fill('135')
  await save('1080p-Title.png',{preview:true,asset:true})
  // Independent FFmpeg RGBA hashes from the corresponding MOV exposures.
  await el('nativeFrame').fill('41')
  await save('reverse.png',{preview:true})
  assert.deepEqual(rgba('reverse.png'),['995ffac95160a7f81e291b6098fdba33f8784b8e51bd8490604322cc1c941179'])
  await el('nativeFormat').selectOption('mov')
  await el('nativeStart').fill('15')
  await el('nativeEnd').fill('18')
  await save('facets.mov')
  assert.deepEqual(rgba('facets.mov'),[
    'c1dcefb038982db4e312d9bcee0cfb712babeb8a4becf1bdb9178d9ca6b1a133',
    '126ce98a0cbc29a34fbeff583c4968f3030c2a22ea2c70064cb758bb5ba1d78f',
    'd93bb4ae1482722ec24474db8460b8912314ecf3ed174990ea603cfd36a422ae'
  ])
  await el('nativeStart').fill('-12')
  await el('nativeEnd').fill('300')
  if (process.argv.includes('--full')) await save('1080p-BossTitle.mov',{asset:true})
  if (process.argv.includes('--uhd')) {
    await el('nativeResolution').selectOption('4k')
    await save('4K-BossTitle.mov',{asset:true})
    await el('nativeResolution').selectOption('1080p')
  }
  assert.ok(requests.some(p=>p.includes('/samples-v1/')))
  assert.ok(!requests.includes('/pyodide.js'))
  const start=requests.length
  const custom=['--title','寒霜之主','--subtitle','永恒的守望者']
  await el('nativeTitle').fill(custom[1])
  await el('nativeSubtitle').fill(custom[3])
  await el('nativeStart').fill('134')
  await el('nativeEnd').fill('137')
  assert.equal(await el('sourceNote').getAttribute('data-source'),'original')
  await save('custom.mov')
  assert.ok(requests.includes('/pyodide.js'))
  await el('nativeFrame').fill('135')
  await save('custom.png',{preview:true})
  const frames=rgba('custom.mov')
  assert.equal(frames.length,3)
  assert.equal(frames[1],rgba('custom.png')[0])
  assert.notEqual(frames[1],rgba('1080p-Title.png')[0])
  if (process.argv.includes('--custom-full')) {
    await el('nativeFormat').selectOption('mov')
    await el('nativeStart').fill('-12')
    await el('nativeEnd').fill('300')
    await save('custom-full.mov')
    assert.equal(rgba('custom-full.mov').length,312)
    await sameAsLocal('custom-full.mov',...custom)
  }
  if (process.argv.includes('--render')) {
    await sameAsLocal('custom.mov',...custom,'--start','134','--end','137')
    await el('nativeOriginal').click()
    await el('browserEngine').selectOption('original')
    await save('computed.png',{preview:true})
    await sameAsLocal('computed.png','--frame','135')
    const pixels=file=>execFileSync('ffmpeg',['-v','error','-i',out+'/'+file,'-pix_fmt','rgba',
      '-f','rawvideo','-'],{maxBuffer:10*1024*1024})
    const ref=pixels('1080p-Title.png'),test=pixels('computed.png')
    assert.equal(test.length,ref.length)
    let changed=0,maxAlpha=0
    for (let p=3;p<ref.length;p+=4) {
      if (!ref.subarray(p-3,p+1).equals(test.subarray(p-3,p+1))) changed++
      maxAlpha=Math.max(maxAlpha,Math.abs(test[p]-ref[p]))
    }
    console.log('Recomputed F135 vs Release: changed RGBA pixels',changed,'max alpha error',maxAlpha)
    assert.ok(maxAlpha<=4)
  }
  assert.ok(!requests.slice(start).some(p=>p.includes('/samples-v1/')))
  assert.deepEqual(errors,[])
  console.log('Release and custom render checks passed',site.origin)
} finally {
  await browser.close()
  server.close()
}
