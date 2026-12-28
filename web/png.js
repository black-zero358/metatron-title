import {Zlib} from 'fflate'

const crcTable=Uint32Array.from({length:256},(_,n)=>{
  for (let i=0;i<8;i++) n=(n>>>1) ^ (n&1 ? 0xedb88320 : 0)
  return n
})

function chunk(type,data) {
  const bytes=new Uint8Array(12+data.length)
  const view=new DataView(bytes.buffer)
  view.setUint32(0,data.length)
  bytes.set(type,4)
  bytes.set(data,8)
  let crc=-1
  for (let i=4;i<bytes.length-4;i++) crc=crcTable[(crc^bytes[i])&255] ^ (crc>>>8)
  view.setUint32(bytes.length-4,~crc)
  return bytes
}

const signature=Uint8Array.of(137,80,78,71,13,10,26,10)
const ascii=name=>new TextEncoder().encode(name)
const idat=ascii('IDAT')
const end=chunk(ascii('IEND'),new Uint8Array())

// Keep straight RGBA, including RGB under alpha=0. Canvas readback would be lossy.
// Compress strips so a 4K frame needs no second full-size uncompressed buffer.
export function pngEncoder({width,height}) {
  const header=new Uint8Array(13)
  const view=new DataView(header.buffer)
  view.setUint32(0,width)
  view.setUint32(4,height)
  header.set([8,6],8)
  const ihdr=chunk(ascii('IHDR'),header)
  const stride=width*4, rows=64
  const strip=new Uint8Array((stride+1)*rows)
  return rgba=>{
    if (rgba.length!==stride*height) throw Error('渲染帧尺寸与 PNG 设置不一致。')
    const parts=[signature,ihdr]
    const stream=new Zlib({level:1},data=>parts.push(chunk(idat,data)))
    for (let y=0;y<height;y+=rows) {
      const n=Math.min(height-y,rows)
      for (let i=0;i<n;i++) {
        const offset=(y+i)*stride
        // The first byte of each scanline stays zero (PNG filter None).
        strip.set(rgba.subarray(offset,offset+stride),i*(stride+1)+1)
      }
      stream.push(strip.subarray(0,n*(stride+1)),y+n===height)
    }
    parts.push(end)
    const bytes=new Uint8Array(parts.reduce((size,p)=>size+p.length,0))
    let offset=0
    for (const part of parts) {
      bytes.set(part,offset)
      offset+=part.length
    }
    return bytes
  }
}
