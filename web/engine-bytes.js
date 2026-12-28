import chunks from '../.work/original/chunks.json' with {type:'json'}

export async function engineBytes() {
  const parts=await Promise.all(chunks.map(async ({name,integrity})=>{
    const r=await fetch(new URL(name,import.meta.url),{integrity})
    if (!r.ok) throw Error('原版渲染器下载失败，请重试。')
    return r.blob()
  }))
  return new Uint8Array(await new Blob(parts).arrayBuffer())
}
