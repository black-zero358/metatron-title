// One module instance per worker. No DOM, fonts, local services or third-party requests.
import fontPath from '../.work/rust/serif.bin'
import modulePath from '../rust/target/wasm32-unknown-unknown/release/metatron.wasm'

async function load() {
  const res=await fetch(new URL(modulePath,import.meta.url))
  if (!res.ok) throw Error('无法下载渲染器，请刷新后重试。')
  const binary=res.headers.get('content-type')?.split(';')[0]==='application/wasm'
    ? WebAssembly.instantiateStreaming(res) : WebAssembly.instantiate(await res.arrayBuffer())
  try { return (await binary).instance.exports }
  catch (e) {
    if (e instanceof WebAssembly.CompileError)
      throw Error('加载渲染器失败，请使用支持 WebAssembly SIMD 的新版浏览器。')
    throw e
  }
}

export async function createRenderer(spec) {
  const wasm=await load()
  const enc=new TextEncoder()
  const a=enc.encode(spec.title), b=enc.encode(spec.noSubtitle?'':spec.subtitle)
  if (a.length>256 || b.length>256) throw Error('请将主副标题分别限制在 64 字内。')
  if (a.some(x=>x>=128) || b.some(x=>x>=128)) {
    const res=await fetch(new URL(fontPath,import.meta.url))
    if (!res.ok) throw Error('无法下载中文字库，请刷新后重试。')
    const data=new Uint8Array(await res.arrayBuffer())
    if (!data.length || data.length>4194304) throw Error('中文字库大小异常')
    const ptr=wasm.font_data(data.length)
    new Uint8Array(wasm.memory.buffer,ptr,data.length).set(data)
  }
  const width=spec.resolution==='4k' ? 3840 : 1920
  const height=width*9/16
  const layer=['title','caption','shade','both','all'].indexOf(spec.layer)
  const flags=Number(spec.lights) | Number(spec.line)<<1 | Number(spec.burst)<<2
  // A render may grow linear memory, invalidating all earlier views.
  const view=(ptr,size)=>new Uint8Array(wasm.memory.buffer,ptr,size)
  const output=size=>view(wasm.output(),size)
  const buffer=view(wasm.input(),512)
  buffer.set(a)
  buffer.set(b,a.length)
  const error=wasm.initialize(a.length,b.length,width,spec.sharpness ?? (width/1920-1),flags,layer)
  if (error) throw Error(new TextDecoder().decode(output(error)))
  const hasVeil=spec.layer==='shade' || spec.layer==='all'
  let lastVeil
  return {
    width,height,hasVeil,
    rgba:(n,opaque=false)=>view(wasm.frame(n,opaque),width*height*4),
    foreground:n=>view(wasm.foreground(n),width*height*4),
    veil(n) {
      if (!hasVeil) return null
      const key=wasm.veil_strength(n)
      if (key===lastVeil) return {key,rgba:null}
      lastVeil=key
      return {key,rgba:output(wasm.veil(key))}
    },
    background:()=>output(wasm.background()),
    qtrle:n=>output(wasm.qtrle(n)),
    finishMov:()=>({
      header:output(wasm.movie_part(true)).slice(),
      moov:output(wasm.movie_part(false)).slice()
    })
  }
}

// Encode without initializing the Rust preview renderer or loading its fonts.
export async function createMovie(width) {
  const wasm=await load()
  const input=wasm.start_movie(width)
  const output=size=>new Uint8Array(wasm.memory.buffer,wasm.output(),size)
  return {
    encode(rgba) {
      const buf=new Uint8Array(wasm.memory.buffer,input,width*(width*9/16)*4)
      if (buf.length!==rgba.length) throw Error('输入帧尺寸与 MOV 不匹配')
      buf.set(rgba)
      return output(wasm.encode_rgba())
    },
    finish:()=>({
      header:output(wasm.movie_part(true)).slice(),
      moov:output(wasm.movie_part(false)).slice()
    })
  }
}
