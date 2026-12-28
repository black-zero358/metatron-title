import { chromium } from 'playwright-core'
import { readFile, mkdir } from 'node:fs/promises'
import { existsSync } from 'node:fs'
import { createServer } from 'node:http'
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'

const types = {wasm:'application/wasm',html:'text/html',css:'text/css',js:'text/javascript',svg:'image/svg+xml',woff2:'font/woff2'}
const files = JSON.parse(await readFile('.work/web/public.json','utf8'))
const server = createServer(async (req,res)=>{
  const file = req.url.slice(1)||'index.html'
  if (!files.includes(file)) return res.writeHead(404).end()
  res.setHeader('Content-Type',types[file.split('.').at(-1)] || 'text/plain')
  res.end(await readFile('.work/web/dist/'+file))
})
await new Promise(done=>server.listen(0,'127.0.0.1',done))
const site = process.env.WEB_URL || 'http://127.0.0.1:'+server.address().port
const out = '.work/web/'+(process.env.WEB_URL?'remote':'tests')
await mkdir(out,{recursive:true})
const executablePath=[process.env.CHROME_PATH,'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe','/usr/bin/chromium',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'].find(p=>p&&existsSync(p))
const browser=await chromium.launch({executablePath,headless:true})
try {
  const p=await browser.newPage({viewport:{width:1440,height:900},acceptDownloads:true})
  const errors=[]
  p.on('pageerror',err=>{console.error(err);errors.push(err)})
  p.on('download',d=>console.log(d.suggestedFilename()))
  p.on('console',m=>{if (m.type()==='error') console.error(m.text())})
  p.setDefaultTimeout(8000)
  const click=selector=>p.locator(selector).click()
  const input=key=>p.locator('[data-key="'+key+'"]').first()
  const wait=()=>p.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve(true)))))
  const shot=async name=>{await wait();await p.screenshot({path:out+'/'+name+'.png',fullPage:true})}
  const toFrame=async n=>{
    await p.locator('#scrub').focus()
    await p.keyboard.press('Home')
    const delta=n+12
    for (let i=0;i<Math.floor(delta/10);i++) await p.keyboard.press('Shift+ArrowRight')
    for (let i=0;i<delta%10;i++) await p.keyboard.press('ArrowRight')
    await wait()
  }
  await p.goto(site,{waitUntil:'networkidle'})
  await p.evaluate(()=>document.fonts.ready)
  await shot('desktop')
  assert.equal(await p.locator('#frame').textContent(),'F135')
  await p.setViewportSize({width:1366,height:768})
  await shot('laptop')
  await p.setViewportSize({width:390,height:844})
  await shot('mobile')
  assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),390)
  await p.setViewportSize({width:1440,height:900})
  if (process.argv.includes('--shots')) process.exitCode=0
  else {
    await click('#background')
    await click('[data-bg="transparent"]')
    const pixels=async()=> {
      await wait()
      return p.locator('canvas').evaluate(el=>{
        const a=el.getContext('2d').getImageData(0,0,1920,1080).data
        let count=0,total=0
        for(let i=3;i<a.length;i+=4) {if(a[i]) count++; total+=a[i]}
        return {count,total}
      })
    }
    for(const k of ['sub','points','line','cross','main']) {
      const before=await pixels()
      await input(k).click()
      assert.notEqual((await pixels()).total,before.total,k)
    }
    await click('[data-tab="effects"]')
    await input('lights').click()
    assert.equal((await pixels()).count,0)
    await shot('effects')
    await click('#reset')
    await click('[data-tab="type"]')
    const fontLoaded=p.waitForResponse(r=>r.url().endsWith('/cjk.woff2'),{timeout:30000})
    await input('title').fill('璀璨苍穹')
    assert.ok((await fontLoaded).ok())
    await p.waitForFunction(()=>Array.from(document.fonts).some(f=>f.family==='SongFull'&&f.status==='loaded'),{},{timeout:30000})
    await input('title').fill('寒霜之主')
    await input('subtitle').fill('永恒的守望者')
    await click('[data-style="dot"]')
    await shot('edit')
    await click('#undo')
    await click('#redo')
    assert.equal(await p.getAttribute('[data-style="dot"]','aria-pressed'),'true')
    await p.reload({waitUntil:'networkidle'})
    assert.equal(await input('title').inputValue(),'寒霜之主')
    await click('#presets')
    await click('[data-preset="original"]')
    await shot('original')
    await click('#reset')
    await click('#play')
    await p.waitForTimeout(190)
    await click('#play')
    assert.notEqual(await p.locator('#frame').textContent(),'F135')
    await click('#background')
    await click('[data-bg="transparent"]')
    for(const n of [-12,6,17,27,33,40,41,44,45,65,135,255,267,285,299]) {
      await toFrame(n)
      const data=await pixels()
      console.log(n, data)
      assert.equal(data.count>0,n>=4&&n<292)
      await p.locator('canvas').screenshot({path:out+'/f'+n+'.png'})
    }
    await click('#reset')
    await click('#export')
    await shot('export')
    await click('#output .dhead button')
    async function save(kind,width) {
      await click('#export')
      await click('#quickMode')
      await p.selectOption('#format',kind)
      await p.selectOption('#resolution',String(width))
      const downloaded=p.waitForEvent('download',{timeout:180000})
      await click('#output [type="submit"]')
      await p.waitForFunction(()=>!document.querySelector('#output').open ||
        /^(?!正在).+/.test(document.querySelector('#message').textContent),{},{timeout:180000})
      assert.equal(await p.locator('#output').isVisible(), false, await p.locator('#message').textContent())
      if (!await Promise.race([downloaded,p.waitForTimeout(1500)])) await click('#toast a')
      const file=await downloaded
      const path=out+'/test.'+kind
      await file.saveAs(path)
      if(kind==='zip') return
      const probe=JSON.parse(execFileSync('ffprobe',['-v','error','-show_streams','-of','json',path]))
      const info=probe.streams[0]
      console.log(info.codec_name,info.pix_fmt,info.width,info.height,info.nb_frames,info.r_frame_rate)
      assert.equal(info.width,width)
      assert.equal(info.height,width*9/16)
      if(kind!=='png') {
        assert.equal(info.nb_frames,'312')
        assert.equal(info.r_frame_rate,'60/1')
      }
      if(kind!=='mp4') assert.equal(info.pix_fmt,'rgba')
    }
    await save('png',3840)
    if(process.argv.includes('--full')) {
      await save('mp4',1920)
      await save('mov',1920)
      await save('zip',1280)
    }
  }
  assert.deepEqual(errors,[])
  console.log(site,'passed')
} finally {
  await browser.close()
  server.close()
}
