// Select the source once per job. Never replace a modified title or a
// non-default render option with a published asset.
import sheet from '../.work/web/sheet.json' with {type:'json'}
import {release} from './release-files.js'
export const demo=['永恒超验统辖矩阵','全域监护者']
export const reference=[sheet.title,sheet.subtitle]

export function source(spec) {
  if (spec.engine==='rust') return {kind:'rust'}
  const original={kind:'original'}
  if (spec.engine==='original') return original
  const {title,subtitle,layer,format,resolution,sharpness}=spec
  const full=spec.start===sheet.start && spec.end===sheet.end
  const uhd=resolution==='4k'
  const prefix=uhd?'4K-':'1080p-'
  const direct=name=>({kind:'file',name,size:release(name).size})
  const fromMovie=name=>({kind:'movie',name,end:spec.end})
  const same=title===reference[0] && subtitle===reference[1] && !spec.noSubtitle
  const standard=sharpness==null || sharpness===(uhd?1:0)
  if (layer==='shade' || (layer==='caption' && same && standard)) {
    const file=prefix+(layer==='shade'?'Shade':'Caption')+'.mov'
    if (format==='mp4') return original
    return format==='mov' && full ? direct(file) : fromMovie(file)
  }
  if (layer!=='title' || !standard || !spec.lights || !spec.line || !spec.burst || spec.noSubtitle)
    return original
  if (format==='mp4' && full && !uhd && title===demo[0] && subtitle===demo[1])
    return direct('zh-Demo.mp4')
  if (!same) return original
  if (format==='mp4') return full ? direct(prefix+'Isolated.mp4') : original
  if (format==='mov' && full) return direct(prefix+'BossTitle.mov')
  if (format==='mov' && spec.end-spec.start>24) return fromMovie(prefix+'BossTitle.mov')
  if (format==='png' && spec.frame===135) return direct(prefix+'Title.png')
  if (format==='zip' && full) return direct(prefix+'BossTitle-frames.zip')
  return {kind:'frames',name:prefix+'BossTitle-frames.zip',end:format==='png'?spec.frame+1:spec.end}
}
