import {Renderer, start, frameEnd, fps, origin} from './scene.js'

// A single QuickTime video track containing independent lossless RGBA PNG samples.
// One chunk holds all frames, so stco is constant even for variable frame sizes.
const u16 = n => [n>>>8 & 255, n & 255]
const u32 = n => [...u16(n>>>16),...u16(n)]
const zeros = n => Array(n).fill(0)
const ascii = s => Array.from(s,x=>x.charCodeAt(0))
function atom(name,...data) {
  const body = data.flat()
  return [...u32(8+body.length),...ascii(name),...body]
}
function mov(pngs,w,h) {
  const count=pngs.length
  const ftyp=atom('ftyp',ascii('qt  '),u32(0),ascii('qt  '))
  const times=[...zeros(12),...u32(fps),...u32(count)]
  const matrix=[65536,0,0,0,65536,0,0,0,1073741824].flatMap(u32)
  const mvhd=atom('mvhd',times,u32(65536),u16(256),zeros(10),matrix,zeros(24),u32(2))
  const tkhd=atom('tkhd',u32(7),zeros(8),u32(1),u32(0),u32(count),zeros(16),matrix,u32(w*65536),u32(h*65536))
  const mdhd=atom('mdhd',times,zeros(4))
  const hdlr=atom('hdlr',u32(0),ascii('mhlrvide'),zeros(12),[0])
  const vmhd=atom('vmhd',u32(1),zeros(8))
  const dinf=atom('dinf',atom('dref',u32(0),u32(1),atom('url ',u32(1))))
  const codec=atom('png ',zeros(6),u16(1),zeros(16),u16(w),u16(h),u32(72*65536),
    u32(72*65536),u32(0),u16(1),[3],ascii('PNG'),zeros(28),u16(32),u16(65535))
  const stbl=atom('stbl',atom('stsd',u32(0),u32(1),codec),
    atom('stts',u32(0),u32(1),u32(count),u32(1)),
    atom('stsc',u32(0),u32(1),u32(1),u32(count),u32(1)),
    atom('stsz',zeros(8),u32(count),pngs.flatMap(image=>u32(image.size))),
    atom('stco',u32(0),u32(1),u32(ftyp.length+8)))
  const moov=atom('moov',mvhd,atom('trak',tkhd,atom('mdia',mdhd,hdlr,atom('minf',vmhd,dinf,stbl))))
  const length=pngs.reduce((size,b)=>size+b.size,8)
  if (length>=2**32) throw Error('视频超过 4 GB，请降低分辨率或缩短定格时间')
  return new Blob([new Uint8Array([...ftyp,...u32(length),...ascii('mdat')]),...pngs,new Uint8Array(moov)],{type:'video/quicktime'})
}

const png = canvas => new Promise((resolve,reject)=>canvas.toBlob(blob=>
  blob ? resolve(blob) : reject(Error('PNG 编码失败，请降低分辨率')),'image/png'))

async function video(canvas, signal) {
  const {Muxer,ArrayBufferTarget}=await import('mp4-muxer')
  const {width,height}=canvas
  const config = {
    codec:width===3840?'avc1.640034':'avc1.64002a',width,height,
    bitrate:width===3840 ? 64000000 : 18000000,
    framerate:fps,avc:{format:'avc'}
  }
  if (!window.VideoEncoder || !(await VideoEncoder.isConfigSupported(config)).supported)
    throw Error('当前浏览器不支持该分辨率的 H.264 编码，请尝试降低分辨率或选择 MOV。')
  const target=new ArrayBufferTarget()
  const muxer=new Muxer({target,video:{codec:'avc',width,height,frameRate:fps},fastStart:'in-memory'})
  let error
  const encoder=new VideoEncoder({
    output:(chunk,meta)=>muxer.addVideoChunk(chunk,meta),
    error:e=>error=e
  })
  encoder.configure(config)
  const stamp=i=>Math.round(i*1e6/fps)
  return {
    async add(i) {
      while (encoder.encodeQueueSize>=5 && !error) {
        signal.throwIfAborted()
        await new Promise(resolve=>setTimeout(resolve,6))
      }
      if (error) throw error
      const frame=new VideoFrame(canvas,{timestamp:stamp(i),duration:stamp(i+1)-stamp(i),alpha:'discard'})
      try {encoder.encode(frame,{keyFrame:i%fps===0})} finally {frame.close()}
    },
    async finish() {
      await encoder.flush()
      if (error) throw error
      muxer.finalize()
      return new Blob([target.buffer],{type:'video/mp4'})
    },
    close() { if (encoder.state!=='closed') encoder.close() }
  }
}

export async function encode(s,n,width,kind,signal,progress) {
  const canvas=document.createElement('canvas')
  const renderer=new Renderer(canvas,width)
  const bg=kind==='mp4' && s.bg==='transparent' ? 'black' : s.bg
  if (kind==='png' || kind==='still') {
    renderer.render(s,n,kind==='png'?'transparent':bg)
    return png(canvas)
  }
  const samples=[]
  let archive, ZipFile
  if (kind==='zip') {
    const {Zip,ZipPassThrough}=await import('fflate')
    ZipFile=ZipPassThrough
    archive=new Zip((error,chunk)=>{
      if (error) throw error
      samples.push(new Blob([chunk]))
    })
  }
  const mp4=kind==='mp4' ? await video(canvas,signal) : null
  try {
    for (let f=start;f<frameEnd(s);f++) {
      signal.throwIfAborted()
      renderer.render(s,f,mp4?bg:'transparent')
      if (mp4) await mp4.add(f-start)
      else {
        const image=await png(canvas)
        if (archive) {
          const item=new ZipFile(String(f+origin).padStart(5,'0')+'.png')
          archive.add(item)
          item.push(new Uint8Array(await image.arrayBuffer()),true)
        } else samples.push(image)
      }
      progress(f-start+1,frameEnd(s)-start)
      if ((f-start)%5===0) await new Promise(resolve=>setTimeout(resolve,0))
    }
    if (mp4) return await mp4.finish()
    if (archive) {
      archive.end()
      return new Blob(samples,{type:'application/zip'})
    }
    return mov(samples,width,canvas.height)
  } finally {
    mp4?.close()
    canvas.width=0
  }
}
