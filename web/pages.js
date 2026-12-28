// Only handle fixed-size blocks of the public, pinned samples-v1 assets.
// No request headers, query strings, credentials or user titles go upstream.
import {root,release,blockSize} from './release-files.js'

export default {
  async fetch(request,env) {
    const url=new URL(request.url)
    if (!url.pathname.startsWith('/samples-v1/')) return env.ASSETS.fetch(request)
    if (request.method!=='GET') return new Response(null,{status:405})
    const match=/^\/samples-v1\/([\w.-]+)\/(0|[1-9]\d{0,3})$/.exec(url.pathname)
    if (!match || url.search) return new Response(null,{status:404})
    const [,name,index]=match
    let asset
    try {asset=release(name)} catch {return new Response(null,{status:404})}
    const size=blockSize(name), start=Number(index)*size
    if (start>=asset.size) return new Response(null,{status:416})
    const end=Math.min(start+size,asset.size)-1
    const headers={'Accept-Encoding':'identity','User-Agent':'metatron-title-pages'}
    const complete=start===0 && end===asset.size-1
    if (!complete) headers.Range='bytes='+start+'-'+end
    try {
      const res=await fetch(root+name,{headers,redirect:'follow'})
      if (res.status!==(complete?200:206) ||
          (!complete && res.headers.get('content-range')!=='bytes '+start+'-'+end+'/'+asset.size)) {
        await res.body?.cancel()
        return new Response('Release asset unavailable ('+res.status+')',{status:502})
      }
      return new Response(res.body,{headers:{
        'Content-Type':'application/octet-stream',
        'Cache-Control':'public, max-age=86400, s-maxage=604800, no-transform',
        'X-Content-Type-Options':'nosniff',
        'Access-Control-Allow-Origin':'*',
        'Cross-Origin-Resource-Policy':'cross-origin'
      }})
    } catch {return new Response('Release connection failed',{status:502})}
  }
}
