import {
  createIcons,createElement,Undo2,Redo2,RotateCcw,PanelsTopLeft,ChevronDown,Download,FileDown,FileUp,
  MonitorPlay,ScanLine,Maximize,SkipBack,StepBack,StepForward,SkipForward,Repeat2,Keyboard,
  Play,Pause,Type,Sparkles,SlidersHorizontal,X,Upload,Eye,EyeOff,Minus,CaseSensitive
} from 'lucide'
import {Renderer,start,frameEnd,fps,sampleGlyphs} from './scene.js'
import {defaults,presets,buildPanel,sanitized,syncPanel} from './panel.js'
import {setupExportModes} from './native.js'

const $ = sel => document.querySelector(sel)
const $$ = sel => document.querySelectorAll(sel)
const icon = kind => createElement(kind,{'aria-hidden':true})
const key = 'metatron.settings.v1'
const undo=[],redo=[]
let state = defaults, grouped = '', lastChange = 0, notice, uploadedFont
let n=135, playing=false, from=0, began=0, fresh=true, loop=true, animation
let preview, redrawId, cancel, ready, fullFont

function toast(message) {
  clearTimeout(notice)
  $('#toast').textContent = message
  $('#toast').hidden = false
  notice = setTimeout(()=>$('#toast').hidden=true,2800)
}
function download(blob,name) {
  const url=URL.createObjectURL(blob)
  const a=document.createElement('a')
  a.href=url
  a.download=name
  a.textContent='下载文件'
  toast('文件已生成')
  clearTimeout(notice)
  $('#toast').append(a)
  notice=setTimeout(()=>$('#toast').hidden=true,20000)
  a.click()
  setTimeout(()=>URL.revokeObjectURL(url),60000)
}
function fontsReady() {
  preview.sprites.clear()
  redraw()
}
function loadChinese() {
  const content=(state.font==='serif'?state.title:'')+(state.subFont==='serif'?state.subtitle:'')
  if (!fullFont && Array.from(content).some(c=>c.codePointAt(0)>255 && !sampleGlyphs.includes(c))) {
    const font=new FontFace('SongFull','url(./cjk.woff2)',{weight:'200 900'})
    fullFont=font.load().then(()=>{
      document.fonts.add(font)
      fontsReady()
    }).catch(()=>toast('中文字库加载失败，已使用系统字体'))
  }
}
function refresh(skip) {
  loadChinese()
  syncPanel(state,skip)
  $('#undo').disabled = !undo.length
  $('#redo').disabled = !redo.length
  try { localStorage.setItem(key,JSON.stringify(state)) } catch {}
  n = Math.min(n,frameEnd(state)-1)
  drawTracks()
  mark()
  redraw()
}
function edit(changes, group='',skip) {
  const next = sanitized({...state,...changes})
  if (JSON.stringify(next)===JSON.stringify(state)) return
  if (!group || grouped!==group || performance.now()-lastChange>800) undo.push(state)
  if (undo.length>80) undo.shift()
  redo.length=0
  grouped=group
  lastChange=performance.now()
  if (next.extra!==state.extra) pause()
  state = next
  refresh(skip)
}
function historyStep(src,dest) {
  if (!src.length) return
  grouped=''
  dest.push(state)
  state=src.pop()
  refresh()
}
function restore(s) {
  const next = sanitized(s)
  if (!uploadedFont) {
    for (const k of ['font','subFont']) if (next[k]==='custom') next[k]='serif'
  }
  pause()
  n=135
  fresh=true
  edit(next)
  refresh()
}
function redraw() {
  if (!redrawId) redrawId=requestAnimationFrame(()=>{
    redrawId=0
    preview.render(state,n)
  })
}
function time(frames) {
  return '00:'+Math.floor(frames/fps).toString().padStart(2,'0')+'.'+
    Math.floor((frames%fps)*1000/fps).toString().padStart(3,'0')
}
const frameName = v=>'F'+(v<0?'-':'')+Math.abs(v).toString().padStart(v<0?2:3,'0')
const duration = ()=>frameEnd(state)-start
const pos = value=>100*(value-start)/duration()+'%'

function mark() {
  $('#now').textContent=time(n-start)
  $('#total').textContent=time(duration())
  $('#frame').textContent=frameName(n)
  $('#needle').style.left=pos(n)
  $('#scrub').setAttribute('aria-valuenow',n)
  $('#scrub').setAttribute('aria-valuetext',frameName(n))
}
function seek(value) {
  fresh=false
  n=Math.max(start,Math.min(frameEnd(state)-1,value))
  mark()
  redraw()
}
function pause() {
  playing=false
  cancelAnimationFrame(animation)
  $('#play').replaceChildren(icon(Play))
  $('#play').setAttribute('aria-label','播放')
}
function playAt(value) {
  pause()
  seek(value)
  playing=true
  $('#play').replaceChildren(icon(Pause))
  $('#play').setAttribute('aria-label','暂停')
  from=n
  began=performance.now()
  animation=requestAnimationFrame(tick)
}
function tick(t) {
  if (!playing) return
  let frame=from+Math.floor(Math.max(0,t-began)*fps*Number($('#rate').value)/1000)
  if (frame>=frameEnd(state)) {
    if (!loop) {
      pause()
      seek(frameEnd(state)-1)
      return
    }
    frame = start+(frame-start)%duration()
  }
  if (frame!==n) seek(frame)
  animation=requestAnimationFrame(tick)
}
function playPause() {
  if (playing) pause()
  else playAt(fresh || n===frameEnd(state)-1 ? start : n)
}
function go(value) {
  pause()
  seek(value)
}

const layers=[
  ['main','主标题',Type,13,285,[13,37,45,82,242,285]],
  ['decoration','分隔装饰',Minus,45,292,[45,80,244,292]],
  ['sub','副标题',CaseSensitive,57,290,[57,81,246,290]]
]
function drawTracks() {
  $('#scrub').setAttribute('aria-valuemin',start)
  $('#scrub').setAttribute('aria-valuemax',frameEnd(state)-1)
  $('#ticks').innerHTML=''
  $('#lanes').innerHTML=''
  $('#labels').querySelectorAll('.layer').forEach(el=>el.remove())
  for(let i=0;i<duration();i+=6) {
    const tick=document.createElement('span')
    tick.style.left=pos(i+start)
    tick.className=i%60===0?'second':i%30===0?'half':''
    if(i%60===0 && duration()-i>8) tick.textContent=(i/60)+'s'
    $('#ticks').append(tick)
  }
  for(const [id,name,symbol,a,end,keys] of layers) {
    const label=document.createElement('button')
    label.className='layer '+id
    label.setAttribute('aria-label','显示'+name)
    label.setAttribute('aria-pressed',state[id])
    label.title=(state[id]?'隐藏':'显示')+name
    label.append(icon(symbol),name,icon(state[id]?Eye:EyeOff))
    label.onclick=()=>edit({[id]:!state[id]})
    $('#labels').append(label)
    const lane=document.createElement('div')
    lane.className='lane '+id+(state[id]?'':' muted')
    const clip=document.createElement('div')
    clip.className='clip'
    const b=end+state.extra
    clip.style.left=pos(a)
    clip.style.width=(b-a)*100/duration()+'%'
    for (const keyframe of keys) {
      const point=document.createElement('i')
      const p=keyframe+(keyframe>=242?state.extra:0)
      point.style.left='clamp(7px,'+((p-a)*100/(b-a))+'%,100% - 7px)'
      point.title=frameName(p)
      point.dataset.seek=p
      clip.append(point)
    }
    lane.append(clip)
    $('#lanes').append(lane)
  }
}
const scrub = $('#scrub')
function drag(e) {
  const box=scrub.getBoundingClientRect()
  go(start+Math.round(duration()*(e.clientX-box.left)/box.width))
}
scrub.onpointerdown=e=>{
  if (e.button!==0) return
  scrub.setPointerCapture(e.pointerId)
  if (e.target.dataset.seek) go(+e.target.dataset.seek)
  else drag(e)
}
scrub.onpointermove=e=>{ if (scrub.hasPointerCapture(e.pointerId)) drag(e) }
$('#first').onclick=()=>go(start)
$('#last').onclick=()=>go(frameEnd(state)-1)
$('#next').onclick=()=>go(n+1)
$('#prev').onclick=()=>go(n-1)
$('#rate').onchange=()=>{ if(playing) playAt(n) }
$('#loop').onclick=()=>$('#loop').setAttribute('aria-pressed',loop=!loop)
$('#play').onclick=playPause
$('#picture').onclick=playPause
$('#guide').onclick=()=>{
  $('#safe').hidden=!$('#safe').hidden
  $('#guide').setAttribute('aria-pressed',!$('#safe').hidden)
}
async function fullscreen() {
  try {
    if (document.fullscreenElement) await document.exitFullscreen()
    else await $('.studio').requestFullscreen()
  } catch { toast('当前浏览器无法进入全屏') }
}
$('#expand').onclick=fullscreen
$('#keyboard').onclick=()=>{pause();$('#help').showModal()}
$('#undo').onclick=()=>historyStep(undo,redo)
$('#redo').onclick=()=>historyStep(redo,undo)
$('#reset').onclick=()=>{restore(defaults);toast('已恢复默认设置')}

buildPanel()
createIcons({nameAttr:'data-icon',icons:{Undo2,Redo2,RotateCcw,PanelsTopLeft,ChevronDown,Download,FileDown,FileUp,
  MonitorPlay,ScanLine,Maximize,SkipBack,StepBack,StepForward,SkipForward,Repeat2,Keyboard,
  Play,Type,Sparkles,SlidersHorizontal,X,Upload},attrs:{'aria-hidden':true}})
function closeMenus(except) {
  $$('.menu').forEach(menu=>{
    if (menu!==except) {
      menu.querySelector('.popup').hidden=true
      menu.firstElementChild.setAttribute('aria-expanded',false)
    }
  })
}
$$('.menu > button').forEach(btn=>btn.onclick=()=>{
  btn.nextElementSibling.hidden=!btn.nextElementSibling.hidden
  btn.setAttribute('aria-expanded',!btn.nextElementSibling.hidden)
})
document.addEventListener('click',e=>closeMenus(e.target.closest('.menu > button')?.parentElement))
$$('[data-preset]').forEach(btn=>btn.onclick=()=>restore(presets[btn.dataset.preset]))
$$('[data-bg]').forEach(btn=>btn.onclick=()=>{
  edit({bg:btn.dataset.bg})
  if (state.bg==='solid') $('#solid').click()
})
$$('[data-tab]').forEach(btn=>btn.onclick=()=>{
  $$('[data-tab]').forEach(tab=>{
    tab.setAttribute('aria-pressed',tab===btn)
    $('#'+tab.dataset.tab).hidden=tab!==btn
  })
  $('.panels').scrollTop=0
})
$$('[data-style]').forEach(btn=>btn.onclick=()=>edit({pattern:btn.dataset.style}))
$$('[data-y]').forEach(btn=>btn.onclick=()=>edit({y:+btn.dataset.y,x:0}))
$$('#effects [data-seek]').forEach(btn=>btn.onclick=()=>playAt(+btn.dataset.seek+(+btn.dataset.seek>=122?state.extra:0)))
$$('[data-key]').forEach(el=>{
  const name=el.dataset.key
  el.oninput=()=>{
    if (el.type==='number' && el.value==='') return
    let value=el.type==='checkbox' ? el.checked : typeof defaults[name]==='number'?+el.value:el.value
    if (el.tagName==='SELECT' && value==='custom' && !uploadedFont) {
      el.value=state[name]
      chooseFont(name)
      return
    }
    edit({[name]:value},el.type==='checkbox'||el.tagName==='SELECT'?'':name,el)
  }
  if (el.type==='number') el.onblur=()=>{el.value=state[name]}
})
function chooseFont(name) {
  $('#fontFile').dataset.face=name
  $('#fontFile').click()
}
$('#fontLoad').onclick=()=>chooseFont('font')
$('#fontFile').onchange=async e=>{
  const file=e.target.files[0]
  if (!file) return
  e.target.value=''
  try {
    const font=await new FontFace('LocalTitle',await file.arrayBuffer()).load()
    if (uploadedFont) document.fonts.delete(uploadedFont)
    uploadedFont=font
    document.fonts.add(font)
    edit({[e.target.dataset.face]:'custom'})
    preview.sprites.clear()
    redraw()
    toast('字体仅在当前页面生效')
  } catch { toast('无法读取此字体') }
}
$('#save').onclick=()=>{
  const config=JSON.stringify({version:1,settings:state},null,2)
  download(new Blob([config],{type:'application/json'}),'metatron.json')
}
$('#load').onclick=()=>$('#configFile').click()
$('#configFile').onchange=async e=>{
  const file=e.target.files[0]
  if(!file) return
  e.target.value=''
  try {
    if (file.size>64000) throw Error()
    const data=JSON.parse(await file.text())
    if (data.version!==1 || typeof data.settings?.title!=='string') throw Error()
    restore(data.settings)
    toast('已导入配置')
  } catch { toast('请选择从编辑器保存的 JSON 配置') }
}
document.addEventListener('keydown',e=>{
  if (e.key==='Escape') closeMenus()
  if ($('dialog[open]') || e.target.matches('input,select,textarea') || e.isComposing) return
  const k=e.key.toLowerCase()
  if (e.ctrlKey||e.metaKey) {
    if (k==='z'||k==='y') {
      e.preventDefault()
      $(k==='y'||e.shiftKey?'#redo':'#undo').click()
    }
    return
  }
  if (k===' ') playPause()
  else if (k==='arrowleft'||k==='arrowright') go(n+(k==='arrowleft'?-1:1)*(e.shiftKey?10:1))
  else if (k==='home'||k==='end') go(k==='home'?start:frameEnd(state)-1)
  else if (k==='f') fullscreen()
  else return
  e.preventDefault()
})

const format=$('#format'), dialog=$('#output')
const exportModes=setupExportModes(frameName)
function exportInfo() {
  const value=format.value, all=!['png','still'].includes(value)
  const out = all ? duration()+' 帧 · 60 FPS · '+(duration()/fps).toFixed(2)+' 秒' : frameName(n)
  const desc = {
    png:'仅导出当前帧，保留透明通道。',still:'包含当前背景，透明模式下保留透明通道。',
    zip:'逐帧打包为 ZIP，文件较大。',mov:'无损 PNG 编码，保留透明通道。建议用电脑导出。',
    mp4:'H.264 编码，透明区域填充黑色。'
  }
  $('#details').textContent=out+'。'+desc[value]
  $('#message').textContent=''
}
format.onchange=exportInfo
$('#export').onclick=()=>{
  pause()
  exportInfo()
  exportModes.sync(state,n)
  dialog.showModal()
  dialog.scrollTop=0
}
function closeDialog(d) {
  if (cancel) cancel.abort()
  else if (d!==dialog || !exportModes.cancel()) d.close()
}
$$('dialog .close').forEach(btn=>btn.onclick=()=>closeDialog(btn.closest('dialog')))
dialog.oncancel=e=>{e.preventDefault();closeDialog(dialog)}
$('#encode').onsubmit=async e=>{
  e.preventDefault()
  if(cancel) return
  cancel=new AbortController()
  const progress=$('#encode progress'), msg=$('#message'), kind=format.value
  const disable=flag=>$$('#encode select,#encode [type="submit"],#exportModes button').forEach(el=>el.disabled=flag)
  disable(true)
  progress.hidden=false
  progress.value=0
  msg.textContent='正在准备…'
  try {
    const [{encode}]=await Promise.all([import('./export.js'),ready,fullFont])
    const blob=await encode(state,n,+$('#resolution').value,kind,cancel.signal,(i,count)=>{
      progress.value=i/count
      msg.textContent='正在渲染 '+i+' / '+count
    })
    cancel.signal.throwIfAborted()
    const name=(state.title.trim()||'Metatron').replace(/[\\/:*?"<>|]/g,'_')
    const still=['still','png'].includes(kind)
    dialog.close()
    download(blob,name+(still?'-'+frameName(n)+'.png':'.'+kind))
  } catch(error) {
    msg.textContent=cancel.signal.aborted ? '已取消导出' : error.message || '导出失败，请尝试较低分辨率'
  } finally {
    progress.hidden=true
    disable(false)
    cancel=null
  }
}

preview=new Renderer($('canvas'),1920)
pause()
try {restore(JSON.parse(localStorage.getItem(key))||defaults)} catch {restore(defaults)}
undo.length=0
refresh()
ready=Promise.all([500,700].map(w=>document.fonts.load(w+' 60px Sample')))
  .then(fontsReady).catch(()=>toast('示例字体加载失败，已使用系统字体'))

$('#viewSamples').onclick=()=>{
  $('#export').click()
  $('#samplesMode').click()
  $('#output').addEventListener('close',()=>{
    if ($('#samplesMode').getAttribute('aria-pressed')==='true') $('#wasmMode').click()
  },{once:true})
}
