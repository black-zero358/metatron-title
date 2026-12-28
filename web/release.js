import blocks from './release-blocks.json' with {type:'json'}
import {blockSize,release} from './release-files.js'

// Each digest covers one exact interval from a separately verified Release
// asset. Do not assemble a result if a CDN returned a stale or partial block.
export function reader(name) {
  const {size}=release(name)
  const stride=blockSize(name)
  const cache=new Map()
  async function fetchBlock(i) {
    const path='/samples-v1/'+name+'/'+i
    const url=new URL(path,import.meta.url)
    if (['127.0.0.1','localhost','[::1]'].includes(url.hostname))
      url.href='https://metatron-title.pages.dev'+path
    let error
    for (let attempt=0;attempt<3;attempt++) {
      try {
        const res=await fetch(url,{credentials:'omit',redirect:'error',cache:attempt?'reload':'default',
          integrity:'sha256-'+blocks[name][i],signal:AbortSignal.timeout(120000)})
        if (!res.ok) throw Error('HTTP '+res.status)
        const data=new Uint8Array(await res.arrayBuffer())
        if (data.length!==Math.min(stride,size-i*stride)) throw Error('文件不完整')
        return data
      } catch (e) {
        error=e
        if (attempt<2) await new Promise(resolve=>setTimeout(resolve,500*2**attempt))
      }
    }
    throw Error('无法下载或校验 '+name+' 的第 '+(i+1)+' 块。请重试，或选择原版算法重新渲染。'+error.message)
  }
  function block(i) {
    if (!cache.has(i)) {
      if (cache.size>=4) cache.delete(cache.keys().next().value)
      cache.set(i,fetchBlock(i))
    }
    return cache.get(i)
  }
  async function read(offset,length) {
    if (!Number.isSafeInteger(offset) || !Number.isSafeInteger(length) ||
        offset<0 || length<0 || offset+length>size) throw Error('超出母版范围')
    if (!length) return new Uint8Array()
    const first=Math.floor(offset/stride), last=Math.floor((offset+length-1)/stride)
    if (first===last) return (await block(first)).subarray(offset%stride,offset%stride+length)
    const out=new Uint8Array(length)
    for (let i=first;i<=last;i++) {
      const from=Math.max(offset,i*stride)
      out.set((await block(i)).subarray(from-i*stride,offset+length-i*stride),from-offset)
    }
    return out
  }
  async function file(progress) {
    const parts=new Array(blocks[name].length)
    let next=0,bytes=0
    async function stream() {
      while (next<parts.length) {
        const i=next++
        const data=await fetchBlock(i)
        parts[i]=new Blob([data])
        bytes+=data.length
        progress('正在校验母版 '+Math.floor(bytes*100/size)+'%',bytes,size)
      }
    }
    await Promise.all(Array.from({length:Math.min(4,parts.length)},stream))
    if (bytes!==size) throw Error('母版不完整')
    const types={mov:'video/quicktime',mp4:'video/mp4',zip:'application/zip',png:'image/png'}
    return new Blob(parts,{type:types[name.split('.').pop()]})
  }
  return {read,file,size}
}

export async function openSource(plan,progress) {
  const {read,file,size}=reader(plan.name)
  progress('正在读取并校验 '+plan.name)
  if (plan.kind==='file') return {file:()=>file(progress)}
  const {openFrames,openMaster}=await import('./master.js')
  return plan.kind==='frames'?openFrames(plan.name,read,size,plan.end):openMaster(plan.name,read,plan.end)
}
