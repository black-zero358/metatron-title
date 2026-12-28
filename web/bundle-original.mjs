import {mkdir,readFile,writeFile} from 'node:fs/promises'
import {createHash} from 'node:crypto'

// Split the model pack into content-addressed pieces for Pages Direct Upload.
// The index is bundled into the worker, so a stale cache cannot mix revisions.
export async function bundleOriginal(dist) {
  const bytes=await readFile('.work/original/engine.zip')
  const chunks=[],stride=2*1024*1024
  await mkdir(dist,{recursive:true})
  for (let i=0;i<bytes.length;i+=stride) {
    const data=bytes.subarray(i,i+stride)
    const digest=createHash('sha256').update(data).digest()
    const name='engine-'+digest.toString('hex').slice(0,16)+'.bin'
    chunks.push({name,integrity:'sha256-'+digest.toString('base64')})
    await writeFile(dist+'/'+name,data)
  }
  await writeFile('.work/original/chunks.json',JSON.stringify(chunks))
  return chunks.map(c=>c.name)
}
