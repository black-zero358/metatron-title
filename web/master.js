// Range readers for the pinned samples-v1 files. The transport authenticates
// each block. Keep one compressed batch and one straight RGBA frame per MOV.
import {release} from './release-files.js'
import {unzlibSync} from 'fflate'

const count=312
const view=bytes=>new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength)
const little=new Uint8Array(Uint32Array.of(1).buffer)[0]===1
function check(ok) {
  if (!ok) throw Error('发布素材的索引或帧数据不完整，请重试。')
}
function index(n) {
  if (!Number.isInteger(n) || n< -12 || n>299) throw Error('帧号应在 -12 到 299 之间。')
  return n+12
}
async function exact(read,start,length) {
  const data=await read(start,length)
  check(data.length===length)
  return data
}

// A single random access fetches only the required samples. Sequential reads
// coalesce adjacent packets without retaining an entire keyframe group.
function batches(read,offsets,limit) {
  let first=0,end=0,bytes
  return async (i,through)=>{
    if (i<first || i>=end) {
      let next=i+1
      while (next<=through && offsets[next+1]-offsets[i]<=limit) next++
      bytes=await exact(read,offsets[i],offsets[next]-offsets[i])
      first=i
      end=next
    }
    return bytes.subarray(offsets[i]-offsets[first],offsets[i+1]-offsets[first])
  }
}

function atom(parent,type) {
  for (let i=0;i+8<=parent.byteLength;) {
    const size=parent.getUint32(i)
    check(size>=8 && i+size<=parent.byteLength)
    const name=String.fromCharCode(...new Uint8Array(parent.buffer,parent.byteOffset+i+4,4))
    if (name===type) return new DataView(parent.buffer,parent.byteOffset+i+8,size-8)
    i+=size
  }
  throw Error('发布素材缺少 MOV 索引 '+type)
}

// FFmpeg muxed one video track, with faststart and contiguous samples.
// stss uses 1-based sample numbers. stsz gives the size of each packet.
function movieIndex(head,name) {
  const media=atom(atom(atom(head,'moov'),'trak'),'mdia')
  const table=atom(atom(media,'minf'),'stbl')
  const codec=atom(table,'stsd'), times=atom(table,'stts')
  const width=codec.getUint16(40), height=codec.getUint16(42)
  check(codec.getUint32(12)===0x726c6520 && codec.getUint16(90)===32) // 'rle ', ARGB
  check(width===(name.startsWith('4K-')?3840:1920) && height===width*9/16)
  check(times.getUint32(4)===1 && times.getUint32(8)===count &&
    times.getUint32(12)*60===atom(media,'mdhd').getUint32(12))
  const sizes=atom(table,'stsz'), sync=atom(table,'stss')
  const start=atom(table,'stco').getUint32(8)
  const size=release(name).size
  check(head.getUint32(start-4)===0x6d646174 && start-8+head.getUint32(start-8)===size)
  check(sizes.getUint32(4)===0 && sizes.getUint32(8)===count)
  const offsets=[start], keys=[]
  for (let i=0;i<count;i++) {
    const length=sizes.getUint32(12+i*4)
    check(length>=7 && length<=16*1024**2)
    offsets.push(offsets[i]+length)
  }
  for (let i=0;i<sync.getUint32(4);i++) {
    const key=sync.getUint32(8+i*4)-1
    check(key<count && (i===0 ? key===0 : key>keys[i-1]))
    keys.push(key)
  }
  check(offsets[count]===size && keys.length)
  return {width,height,keys,offsets}
}

// QuickTime Animation uses signed run lengths and 1-based skips. A skip
// preserves all four channels from the previous frame, even under alpha=0.
function decode(packet,pixels,width,height,key) {
  const data=view(packet), flags=data.getUint16(4)
  check(data.getUint32(0)===packet.length && (flags===0 || flags===8))
  if (packet.length===7) {
    check(!key && packet[6]===0)
    return
  }
  const top=flags ? data.getUint16(6) : 0
  const bottom=flags ? top+data.getUint16(10) : height
  check(bottom<=height && (!key || !flags))
  let p=flags ? 14 : 6
  // Rotate ARGB bytes into native words whose in-memory byte order is RGBA.
  function color() {
    const value=data.getUint32(p,little)
    p+=4
    return little ? (value>>>8 | value<<24) : (value<<8 | value>>>24)
  }
  for (let y=top;y<bottom;y++) {
    const skip=packet[p++], end=(y+1)*width
    check(skip && (!key || skip===1))
    let x=y*width+skip-1
    for (;;) {
      const run=data.getInt8(p++)
      if (run===-1) break
      if (run===0) {
        const advance=packet[p++]
        check(advance && !key)
        x+=advance-1
      } else if (run<0) {
        pixels.fill(color(),x,x-run)
        x-=run
      } else {
        for (let i=0;i<run;i++) pixels[x++]=color()
      }
    }
    check(x<=end && (!key || x===end))
  }
  check(p===packet.length-1 && packet[p]===0)
}

export async function openMaster(name,read,end=300) {
  const {width,height,keys,offsets}=movieIndex(view(await exact(read,0,4096)),name)
  const sample=batches(read,offsets,16*1024**2)
  const through=index(end-1)
  const pixels=new Uint32Array(width*height)
  const rgba=new Uint8Array(pixels.buffer)
  let current=-1
  return {
    width,height,
    // As with the WASM renderer, consume this borrowed view before the next call.
    async rgba(n) {
      const target=index(n)
      if (target===current) return rgba
      const key=keys.findLast(k=>k<=target)
      const sequential=current>=0 && target===current+1
      let i=current>=key && current<target ? current+1 : key
      current=-1 // A failed read must never leave a partially decoded reference.
      for (;i<=target;i++) {
        const packet=await sample(i,sequential ? through : target)
        decode(packet,pixels,width,height,i===key)
      }
      current=target
      return rgba
    }
  }
}

function paeth(a,b,c) {
  const da=Math.abs(b-c), db=Math.abs(a-c), dc=Math.abs(a+b-2*c)
  return da<=db && da<=dc ? a : db<=dc ? b : c
}

// The title PNGs are non-interlaced 8-bit RGBA. Decode their scanline
// filters directly. Canvas can round RGB or erase it entirely at low alpha.
function unpack(png,stride,height,raw) {
  const data=view(png), stream=new Uint8Array(png.length)
  let length=0
  for (let p=33;p+12<=png.length;) {
    const size=data.getUint32(p)
    check(p+12+size<=png.length)
    if (data.getUint32(p+4)===0x49444154) { // IDAT
      stream.set(png.subarray(p+8,p+8+size),length)
      length+=size
    }
    p+=12+size
  }
  check(unzlibSync(stream.subarray(0,length),{out:raw}).length===raw.length)
  // Collapse the filter bytes in place, always writing behind the read head.
  for (let y=0;y<height;y++) {
    const row=y*stride, src=row+y+1, filter=raw[src-1]
    check(filter<=4)
    if (filter===0) {
      raw.copyWithin(row,src,src+stride)
      continue
    }
    for (let i=0;i<stride;i++) {
      const left=i<4 ? 0 : raw[row+i-4]
      const up=y===0 ? 0 : raw[row+i-stride]
      const delta=filter===1 ? left : filter===2 ? up : filter===3 ? (left+up)>>>1 :
        paeth(left,up,i<4 || y===0 ? 0 : raw[row+i-stride-4])
      raw[row+i]=raw[src+i]+delta
    }
  }
  return raw.subarray(0,stride*height)
}

// Both published archives use ZIP_STORED, with no extra fields or comments.
// The fixed entry names let us read the entire central directory in one range.
export async function openFrames(name,read,size=release(name).size,end=300) {
  const filename=i=>'BossTitle/'+String(6588+i).padStart(5,'0')+'.png'
  const nameSize=filename(0).length, directory=count*(46+nameSize)
  const start=size-directory-22
  check(size===release(name).size && name.endsWith('-BossTitle-frames.zip'))
  const bytes=await exact(read,start,directory+22), data=view(bytes)
  const u16=p=>data.getUint16(p,true), u32=p=>data.getUint32(p,true)
  check(u32(directory)===0x06054b50 && u16(directory+10)===count &&
    u32(directory+12)===directory && u32(directory+16)===start)
  const offsets=[0], decoder=new TextDecoder()
  for (let i=0;i<count;i++) {
    const p=i*(46+nameSize)
    check(u32(p)===0x02014b50 && u16(p+10)===0 && u32(p+20)===u32(p+24) &&
      u16(p+28)===nameSize && u32(p+42)===offsets[i] &&
      decoder.decode(bytes.subarray(p+46,p+46+nameSize))===filename(i))
    offsets.push(offsets[i]+30+nameSize+u32(p+20))
  }
  check(offsets[count]===start)
  const entry=batches(read,offsets,8*1024**2)
  const through=index(end-1)
  const width=name.startsWith('4K-') ? 3840 : 1920, height=width*9/16
  let last=-1, raw
  async function png(n) {
    const i=index(n)
    const local=await entry(i,last>=0 && i===last+1 ? through : i)
    const image=local.subarray(30+nameSize), header=view(image)
    check(view(local).getUint32(0,true)===0x04034b50 &&
      decoder.decode(local.subarray(30,30+nameSize))===filename(i) &&
      header.getUint32(0)===0x89504e47 && header.getUint32(16)===width &&
      header.getUint32(20)===height && header.getUint16(24)===0x0806 && image[28]===0)
    last=i
    return image
  }
  return {
    width,height,png,
    async rgba(n) {
      raw??=new Uint8Array((width*4+1)*height)
      return unpack(await png(n),width*4,height,raw)
    }
  }
}
