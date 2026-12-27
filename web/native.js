import {start,end,fps,title,subtitle} from './scene.js'

const $ = name => document.getElementById(name)
const local = ['localhost','127.0.0.1','[::1]'].includes(location.hostname)
const production = location.origin==='https://metatron-title.pages.dev'
const base = local ? location.origin : 'http://127.0.0.1:4173'

// The pairing code stays in this page. Never send it to preview sites or follow redirects.
async function request(path,token,method='GET',body) {
  if (!local && (!production || !token)) throw Error('请先连接本机渲染器')
  const headers = {}
  if (!local) headers.Authorization='Bearer '+token
  if (body) headers['Content-Type']='application/json'
  let response, data
  try {
    response=await fetch(base+'/api/'+path,{
      method,headers,body:JSON.stringify(body),credentials:'omit',
      redirect:'error',cache:'no-store',signal:AbortSignal.timeout(15000)
    })
    data=await response.json()
  } catch {
    throw Error('无法连接本机，请检查渲染服务及浏览器的本地网络权限。')
  }
  if (!response.ok) {
    const error=Error(data.error || '渲染服务请求失败')
    error.status=response.status
    throw error
  }
  return data
}

function setSource(s) {
  $('nativeTitle').value=s.title
  $('nativeSubtitle').value=s.subtitle
  $('nativeSub').checked=s.sub
  $('nativeLights').checked=s.lights
  $('nativeLine').checked=s.decoration && s.line
  $('nativeBurst').checked=s.burst
  const layer=s.main ? (s.caption ? (s.shade?'all':'both') : 'title') :
    (s.caption?'caption':s.shade?'shade':'title')
  $('nativeLayer').value=layer
  const notes=[]
  if (s.main!==['title','both','all'].includes(layer) || s.shade!==['all','shade'].includes(layer)) {
    notes.push('当前图层组合不受支持，请确认上方所选图层。')
  }
  if (s.decoration && s.line!==s.cross) notes.push('十字跟随分隔线开关。')
  if (s.extra) notes.push('原版固定使用 F-12 至 F299，请核对帧号。')
  $('nativeNotice').textContent=notes.join('')
}

function updateDetails() {
  const single=$('nativeFormat').value==='png'
  const layer=$('nativeLayer').value
  const shade=layer==='shade'
  const noEffect=shade || layer==='caption'
  for (const id of ['nativeLights','nativeLine','nativeBurst']) $(id).disabled=noEffect
  $('nativeTitle').disabled=$('nativeSub').disabled=shade
  $('nativeSubtitle').disabled=shade || !$('nativeSub').checked
  $('nativeSharpness').placeholder=$('nativeResolution').value==='4k'?'自动 · 1':'自动 · 0'
  $('nativeRange').hidden=single
  const count=$('nativeEnd').valueAsNumber-$('nativeStart').valueAsNumber
  $('nativeDetails').textContent=single ? '仅导出下方指定帧，可选 F-12 至 F299。' :
    (count>0 ? count+' 帧 · '+fps+' FPS · '+(count/fps).toFixed(2)+' 秒' : '结束帧需晚于开始帧。')
}

function options(preview) {
  const format=preview ? 'png' : $('nativeFormat').value
  const main=$('nativeTitle')
  main.setCustomValidity(main.value.trim()?'':'请输入主标题')
  if (!main.reportValidity() || !$('nativeSharpness').reportValidity()) return
  const spec={
    format,resolution:$('nativeResolution').value,
    title:main.disabled ? title : main.value,subtitle:$('nativeSubtitle').value,
    noSubtitle:!$('nativeSub').checked,lights:$('nativeLights').checked,
    line:$('nativeLine').checked,burst:$('nativeBurst').checked,
    layer:$('nativeLayer').value,sharpness:$('nativeSharpness').value==='' ? null : $('nativeSharpness').valueAsNumber
  }
  if (format==='png') {
    if (!$('nativeFrame').reportValidity()) return
    spec.frame=$('nativeFrame').valueAsNumber
  } else {
    const a=$('nativeStart'), b=$('nativeEnd')
    b.setCustomValidity(b.valueAsNumber<=a.valueAsNumber?'结束帧需晚于开始帧':'')
    if (!a.reportValidity() || !b.reportValidity()) return
    spec.start=a.valueAsNumber
    spec.end=b.valueAsNumber
  }
  return spec
}

export function setupNative(frameName) {
  const modes=$('exportModes').querySelectorAll('button')
  const status=$('nativeStatus'), connect=$('nativeConnect'), input=$('nativeToken')
  const message=$('nativeMessage'), progress=$('nativeProgress')
  const link=$('nativeDownload'), image=$('nativeImage')
  let state, frame, token='', connected=false, active=null

  function controls() {
    $('nativeOptions').disabled=!!active
    $('nativeSubmit').disabled=$('nativePreview').disabled=!connected || !!active
    $('nativeCancel').hidden=progress.hidden=!active
    for (const button of modes) button.disabled=!!active
    connect.disabled=!!active
  }
  function clearResult() {
    message.textContent=''
    image.hidden=link.hidden=true
    image.onload=image.onerror=null
    image.removeAttribute('src')
    link.removeAttribute('href')
  }
  function showSetup() {
    $('nativeSetup').hidden=connected
    $('pairHelp').hidden=local || !production
    input.hidden=!production || connected
    $('localHint').hidden=local
    connect.hidden=!local && !production
    connect.textContent=connected || local ? '重新检测' : '连接本机'
  }
  async function check() {
    if (connect.disabled || active) return
    const code=input.value.trim() || token
    if (!local && !code) {
      status.textContent='请填写配对码'
      input.focus()
      return
    }
    connected=false
    controls()
    input.disabled=connect.disabled=true
    status.textContent='正在连接本机…'
    try {
      const data=await request('status',code)
      if (data.version!==1) throw Error('请更新本机渲染器')
      token=code
      input.value=''
      connected=true
      const device={cpu:'CPU',auto:'自动选设备',cuda:'CUDA'}[data.device] || 'CPU'
      const encoder={x264:'x264',auto:'自动编码',nvenc:'NVENC'}[data.encoder] || 'x264'
      status.textContent='已连接 · '+device+' · MP4 '+encoder+
        (data.font?' · 指定主字体 '+data.font:' · 自动选字')+
        (data.busy?' · 渲染器忙，请稍后再试':'')
    } catch (error) {
      token=''
      status.textContent=error.message
    } finally {
      status.classList.toggle('connected',connected)
      input.disabled=false
      showSetup()
      controls()
    }
  }
  function openNative() {
    showSetup()
    if (local || token) check()
    else if (!production) status.textContent='请从 metatron-title.pages.dev 配对，或直接使用本地编辑器。'
  }
  for (const button of modes) button.onclick=()=>{
    for (const mode of modes) {
      mode.setAttribute('aria-pressed',mode===button)
      $(mode.getAttribute('aria-controls')).hidden=mode!==button
    }
    $('output').scrollTop=0
    if (button===$('nativeMode')) openNative()
  }
  connect.onclick=check
  input.onkeydown=e=>{if (e.key==='Enter') check()}
  $('nativeOptions').oninput=()=>{
    clearResult()
    updateDetails()
  }
  $('nativeFromEditor').onclick=()=>{
    setSource(state)
    clearResult()
    updateDetails()
  }
  $('nativeOriginal').onclick=()=>{
    setSource({title,subtitle,main:true,sub:true,decoration:true,line:true,cross:true,
      lights:true,burst:true,caption:false,shade:false})
    $('nativeSharpness').value=''
    clearResult()
    updateDetails()
  }

  function cancel() {
    if (!active) return false
    active.cancelled=true
    $('nativeCancel').disabled=true
    message.textContent='正在取消…'
    return true
  }
  async function render(preview) {
    if (!connected || active) return
    const spec=options(preview)
    if (!spec) return
    clearResult()
    const job=active={cancelled:false}
    controls()
    $('nativeCancel').disabled=false
    progress.removeAttribute('value')
    message.textContent='正在准备本机渲染…'
    $('nativeResult').scrollIntoView({block:'nearest'})
    try {
      let result=await request('jobs',token,'POST',spec)
      const path='jobs/'+encodeURIComponent(result.id)
      while (!job.cancelled && result.status==='running') {
        if (result.total) progress.value=result.completed/result.total
        message.textContent='正在渲染 '+result.completed+' / '+result.total+' 帧'
        await new Promise(resolve=>setTimeout(resolve,400))
        if (!job.cancelled) result=await request(path,token)
      }
      if (job.cancelled) {
        await request(path,token,'DELETE')
        message.textContent='已取消渲染'
        return
      }
      if (result.status!=='done' || !result.download?.startsWith('/api/files/')) {
        throw Error(result.error || '未生成文件，请检查本机渲染器')
      }
      link.href=base+result.download
      link.download=result.filename
      link.hidden=false
      const summary=spec.format==='png' ? frameName(spec.frame) : result.total+' 帧'
      message.textContent=summary+' 渲染完成 · 下载链接最多保留 30 分钟'
      if (preview) {
        image.onload=()=>{
          image.hidden=false
          image.scrollIntoView({block:'nearest'})
        }
        image.onerror=()=>{message.textContent='无法显示预览，请下载 PNG 检查。'}
        image.src=link.href
      } else link.click()
    } catch (error) {
      message.textContent=error.message
      if (error.status===401 && production) {
        token=''
        connected=false
        status.classList.remove('connected')
        status.textContent='请重新配对'
        showSetup()
        input.focus()
      }
    } finally {
      active=null
      controls()
    }
  }
  $('nativePreview').onclick=()=>render(true)
  $('nativeSubmit').onclick=()=>render(false)
  $('nativeCancel').onclick=cancel
  controls()
  return {
    sync(settings,n) {
      if (settings!==state || n!==frame) {
        if (settings!==state) setSource(settings)
        frame=n
        state=settings
        $('nativeFrame').value=n>=start && n<end ? n : ''
        clearResult()
        updateDetails()
      }
      if (!$('native').hidden) openNative()
    },
    cancel
  }
}
