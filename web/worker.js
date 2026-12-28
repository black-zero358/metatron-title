import {createRenderer,createMovie} from './wasm.js'
import {source} from './source.js'
import {video} from './mp4.js'
import {pngEncoder} from './png.js'
import {Zip,ZipPassThrough} from 'fflate'

function sequence(origin) {
  const parts=[]
  let size=0
  const zip=new Zip((error,chunk)=>{
    if (error) throw error
    size+=chunk.length
    if (size>=2**32) throw Error('ZIP 超过 4 GiB，请分段导出。')
    parts.push(new Blob([chunk]))
  })
  return {
    add(n,png) {
      const image=new ZipPassThrough(String(origin+n).padStart(5,'0')+'.png')
      zip.add(image)
      image.push(png,true)
    },
    finish() {
      zip.end()
      return new Blob(parts,{type:'application/zip'})
    }
  }
}

// Each job has its own worker. Termination cancels even a synchronous WASM call.
// Snapshot borrowed views before rendering another frame or growing WASM memory.
async function render({spec,fps,origin,webgpu}) {
  const {format,start,end}=spec
  const plan=source(spec)
  const progress=(status,completed,total)=>postMessage({status,completed,total})
  let renderer
  if (plan.kind==='rust') renderer=await createRenderer(spec)
  else if (plan.kind==='original') {
    const {createOriginal}=await import('./original.js')
    renderer=await createOriginal(spec,progress)
  } else {
    const {openSource}=await import('./release.js')
    renderer=await openSource(plan,progress)
    if (renderer.file) return renderer.file()
  }
  const toPng=['png','zip'].includes(format) && !renderer.png ? pngEncoder(renderer) : null
  const png=async n=>renderer.png ? renderer.png(n) : toPng(await renderer.rgba(n))
  if (format==='png') {
    try {return new Blob([await png(spec.frame)],{type:'image/png'})}
    finally {renderer.close?.()}
  }
  const mov=format==='mov' && !renderer.qtrle ? await createMovie(renderer.width) : null
  const mp4=format==='mp4' ? await video(renderer,fps) : null
  const archive=format==='zip' ? sequence(origin) : null
  const packets=[]
  let gpu
  const layers=renderer.hasVeil ? '暗底和背景' : '背景'
  function fallback() {
    gpu?.close()
    gpu=null
    postMessage({compositor:'WebGPU 不可用，已改用 WASM 合成'+layers})
  }
  async function composite(n,time) {
    if (gpu) {
      try {return await gpu.frame(n,time)}
      catch {fallback()}
    }
    return renderer.rgba(n,true)
  }
  try {
    if (mp4 && webgpu && plan.kind==='rust') {
      try {
        const {compositor}=await import('./gpu.js')
        gpu=await compositor(renderer)
        postMessage({compositor:'WebGPU 合成'+layers})
      } catch {fallback()}
    }
    for (let n=start;n<end;n++) {
      if (mp4) await mp4.add(time=>composite(n,time))
      else if (archive) archive.add(n,await png(n))
      else if (format==='mov') {
        const packet=mov ? mov.encode(await renderer.rgba(n)) : renderer.qtrle(n)
        packets.push(new Blob([packet]))
      }
      else throw Error('不支持的导出格式。')
      postMessage({completed:n-start+1,total:end-start})
    }
    if (mp4) return await mp4.finish()
    if (archive) return archive.finish()
    const {header,moov}=mov ? mov.finish() : renderer.finishMov()
    return new Blob([header,...packets,moov],{type:'video/quicktime'})
  } finally {
    gpu?.close()
    mp4?.close()
    renderer.close?.()
  }
}

self.onmessage=async ({data})=>{
  try {
    const blob=await render(data)
    if (!blob.size) throw Error('导出文件为空。')
    postMessage({blob})
  } catch (error) {
    const hint=data.spec.format==='mp4' ? '请检查浏览器的 H.264 编码支持，或选择 MOV。' :
      '请尝试缩短导出范围或降低分辨率。'
    postMessage({error:error instanceof WebAssembly.RuntimeError || error instanceof RangeError ?
      '浏览器渲染资源不足或运行出错。'+hint : error.message || '浏览器导出失败。'+hint})
  }
}
