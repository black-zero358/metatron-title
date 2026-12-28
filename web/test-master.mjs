// node web/test-master.mjs [directory containing the samples-v1 MOV and ZIP files]
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {createHash} from 'node:crypto'
import {once} from 'node:events'
import {createReadStream} from 'node:fs'
import {open} from 'node:fs/promises'
import {join} from 'node:path'
import {openFrames,openMaster} from './master.js'
import {release} from './release-files.js'

const dir=process.argv[2] || '.work/release-audit'
const seeks=[135,40,41,45,48,49,257,299,-12,4,135]
const hash=data=>createHash('sha256').update(data).digest('hex')

async function source(name) {
  const path=join(dir,name)
  const sum=createHash('sha256')
  for await (const bytes of createReadStream(path)) sum.update(bytes)
  assert.equal(sum.digest('hex'),release(name).sha256,name)
  const file=await open(path)
  let reads=0, total=0
  const reader=name.endsWith('.zip') ? openFrames : openMaster
  const media=await reader(name,async (position,length)=>{
    assert.ok(length>0 && length<=16*1024**2 && position>=0 && position+length<=release(name).size)
    const bytes=Buffer.allocUnsafe(length)
    const {bytesRead}=await file.read(bytes,0,length,position)
    assert.equal(bytesRead,length)
    reads++
    total+=length
    return bytes
  })
  return {name,path,...media,close:()=>file.close(),stats:()=>({reads,total})}
}

async function verify(name) {
  const movie=await source(name)
  const archive=name.endsWith('-BossTitle.mov') ?
    await source(name.replace('.mov','-frames.zip')) : null
  const inputs=archive ? [movie,archive] : [movie]
  const expected=new Map()
  const ff=spawn('ffmpeg',['-v','error','-xerror','-threads','2','-filter_threads','2',
    '-i',movie.path,'-pix_fmt','rgba','-f','rawvideo','-'],{stdio:['ignore','pipe','inherit']})
  const exit=once(ff,'close')
  try {
    let n=-12, offset=0, rgba
    for await (const chunk of ff.stdout) {
      let start=0
      while (start<chunk.length) {
        if (!offset) {
          rgba=await movie.rgba(n)
          assert.equal(rgba.length,movie.width*movie.height*4)
          if (seeks.includes(n)) expected.set(n,hash(rgba))
          if (archive) {
            const png=await archive.rgba(n)
            assert.equal(Buffer.compare(png,rgba),0,name+' ZIP F'+n)
          }
        }
        const length=Math.min(chunk.length-start,rgba.length-offset)
        assert.equal(chunk.compare(rgba,offset,offset+length,start,start+length),0,name+' FFmpeg F'+n)
        offset+=length
        start+=length
        if (offset===rgba.length) {offset=0;n++}
      }
    }
    assert.deepEqual(await exit,[0,null])
    assert.deepEqual([n,offset],[300,0])
    for (const input of inputs) {
      const {reads,total}=input.stats()
      assert.ok(reads<100 && total<=release(input.name).size+4096)
      await assert.rejects(input.rgba(-13))
      await assert.rejects(input.rgba(300))
      await assert.rejects(input.rgba(1.5))
      for (const frame of seeks) {
        const pixels=await input.rgba(frame)
        assert.equal(hash(pixels),expected.get(frame),input.path+' seek F'+frame)
      }
      console.log(input.path, '312/312 RGBA + seeks OK, sequential reads:',reads)
    }
  } finally {
    ff.kill()
    await Promise.all(inputs.map(input=>input.close()))
  }
}

for (const resolution of ['1080p','4K']) {
  for (const layer of ['BossTitle','Caption','Shade']) await verify(resolution+'-'+layer+'.mov')
}
