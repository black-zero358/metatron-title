// One-time maintenance command for a new release. Supply an independently
// downloaded directory. Verify the entire file before recording block hashes.
import {readFile,open,writeFile} from 'node:fs/promises'
import {join} from 'node:path'
import {createHash} from 'node:crypto'
import {blockSize} from '../web/release-files.js'

const dir=process.argv[2]
if (!dir) throw Error('Provide the samples-v1 download directory')
const entries=JSON.parse(await readFile('web/releases.json','utf8'))
const blocks={}
for (const [name,{size,sha256}] of Object.entries(entries)) {
  const f=await open(join(dir,name),'r')
  const digest=createHash('sha256')
  const parts=[]
  try {
    if ((await f.stat()).size!==size) throw Error('Invalid length: '+name)
    const block=blockSize(name)
    for (let offset=0; offset<size; offset+=block) {
      const part=Buffer.alloc(Math.min(block,size-offset))
      let pos=0
      while (pos<part.length) {
        const {bytesRead}=await f.read(part,pos,part.length-pos,offset+pos)
        if (!bytesRead) throw Error('Incomplete read: '+name)
        pos+=bytesRead
      }
      digest.update(part)
      parts.push(createHash('sha256').update(part).digest('base64'))
    }
  } finally {await f.close()}
  if (digest.digest('hex')!==sha256) throw Error('Invalid SHA-256: '+name)
  blocks[name]=parts
}
await writeFile('web/release-blocks.json',JSON.stringify(blocks,null,2)+'\n')
