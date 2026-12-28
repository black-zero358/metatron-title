import {start,end,fps,origin,title,subtitle} from './scene.js'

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

// Keep credentials and loopback requests out of the browser-only render path.
async function browserRender(spec,signal,progress) {
  if (!globalThis.Worker || !globalThis.WebAssembly) throw Error('请使用支持 Web Worker 和 WebAssembly 的浏览器。')
  const worker=new Worker(new URL('./worker.js',import.meta.url),{type:'module'})
  try {
    return await new Promise((resolve,reject)=>{
      signal.addEventListener('abort',()=>reject(signal.reason),{once:true})
      worker.onerror=event=>{
        event.preventDefault()
        reject(Error('无法启动浏览器渲染器，请刷新页面，检查资源是否加载成功。'))
      }
      worker.onmessageerror=()=>reject(Error('读取渲染结果失败，请缩短导出范围。'))
      worker.onmessage=({data})=>{
        if (data.compositor) {
          $('wasmGpuStatus').textContent=data.compositor
          $('wasmGpuStatus').hidden=false
        } else if (data.error) reject(Error(data.error))
        else if (data.blob) resolve(data.blob)
        else progress(data.completed,data.total)
      }
      const webgpu=spec.format==='mp4' && $('wasmGpu').checked
      worker.postMessage({spec,fps,origin,webgpu})
    })
  } finally {
    worker.terminate()
  }
}

async function localRender(spec,signal,progress,token) {
  let result=await request('jobs',token,'POST',spec)
  const path='jobs/'+encodeURIComponent(result.id)
  while (!signal.aborted && result.status==='running') {
    progress(result.completed,result.total)
    await new Promise(resolve=>setTimeout(resolve,400))
    if (!signal.aborted) result=await request(path,token)
  }
  if (signal.aborted) {
    await request(path,token,'DELETE')
    signal.throwIfAborted()
  }
  if (result.status!=='done' || !result.download?.startsWith('/api/files/')) {
    throw Error(result.error || '未生成文件，请检查本机渲染器')
  }
  return result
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
  const format=$('nativeFormat').value
  const single=format==='png'
  const layer=$('nativeLayer').value
  const shade=layer==='shade'
  const noEffect=shade || layer==='caption'
  for (const id of ['nativeLights','nativeLine','nativeBurst']) $(id).disabled=noEffect
  $('nativeTitle').disabled=$('nativeSub').disabled=shade
  $('nativeSubtitle').disabled=shade || !$('nativeSub').checked
  $('nativeSharpness').placeholder=$('nativeResolution').value==='4k'?'自动 · 1':'自动 · 0'
  $('nativeRange').hidden=single
  const count=$('nativeEnd').valueAsNumber-$('nativeStart').valueAsNumber
  let details=single ? '仅导出下方指定帧，可选 F-12 至 F299。' :
    (count>0 ? count+' 帧 · '+fps+' FPS · '+(count/fps).toFixed(2)+' 秒' : '结束帧需晚于开始帧。')
  if (!single && count>0 && !$('wasmIntro').hidden) {
    if (format==='mp4') details+=' · 需浏览器支持 H.264 编码'
    else if ($('nativeResolution').value==='4k') details+=' · 4K 文件较大，建议在电脑上导出'
  }
  $('wasmGpuOption').hidden=format!=='mp4' || $('wasmIntro').hidden
  $('nativeDetails').textContent=details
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

export function setupExportModes(frameName) {
  const modes=$('exportModes').querySelectorAll('button')
  const status=$('nativeStatus'), connect=$('nativeConnect'), input=$('nativeToken')
  const message=$('nativeMessage'), progress=$('nativeProgress')
  const link=$('nativeDownload'), image=$('nativeImage')
  let state, frame, token='', connected=false, active=null
  let mode=$('wasmMode')

  function controls() {
    $('nativeOptions').disabled=!!active
    const ready=mode===$('wasmMode') || (mode===$('nativeMode') && connected)
    $('nativeSubmit').disabled=$('nativePreview').disabled=!ready || !!active
    $('nativeCancel').hidden=progress.hidden=!active
    for (const button of modes) button.disabled=!!active
    connect.disabled=input.disabled || !!active
  }
  function clearResult() {
    message.textContent=''
    message.classList.remove('error')
    $('wasmGpuStatus').hidden=image.hidden=link.hidden=true
    image.onload=image.onerror=null
    image.removeAttribute('src')
    if (link.protocol==='blob:') URL.revokeObjectURL(link.href)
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
      if (mode===$('nativeMode')) controls()
    }
  }
  function openNative() {
    showSetup()
    if (local || token) check()
    else if (!production) status.textContent='请从 metatron-title.pages.dev 配对，或直接使用本地编辑器。'
  }
  for (const button of modes) button.onclick=()=>{
    if (active || mode===button) return
    mode=button
    clearResult()
    for (const tab of modes) tab.setAttribute('aria-pressed',tab===mode)
    const python=mode===$('nativeMode')
    $('native').hidden=!python && mode!==$('wasmMode')
    $('encode').hidden=mode!==$('quickMode')
    $('samples').hidden=mode!==$('samplesMode')
    $('pythonOptions').hidden=$('pythonFonts').hidden=!python
    $('wasmIntro').hidden=$('wasmFonts').hidden=python
    $('output').scrollTop=0
    controls()
    updateDetails()
    if (python) openNative()
  }
  $('output').addEventListener('close',clearResult)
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
    active.abort()
    $('nativeCancel').disabled=true
    message.textContent='正在取消…'
    return true
  }
  function report(completed,total) {
    if (active.signal.aborted || !total) return
    progress.value=completed/total
    message.textContent=completed===total ? '正在生成文件…' : '正在渲染 '+completed+' / '+total+' 帧'
  }
  async function render(preview) {
    if (active || $('nativeSubmit').disabled) return
    const spec=options(preview)
    if (!spec) return
    const browser=mode===$('wasmMode')
    clearResult()
    active=new AbortController()
    controls()
    $('nativeCancel').disabled=false
    progress.removeAttribute('value')
    message.textContent=browser ? '正在加载浏览器渲染器和字形…' : '正在准备本机渲染…'
    $('nativeResult').scrollIntoView({block:'nearest'})
    try {
      const summary=spec.format==='png' ? frameName(spec.frame) : (spec.end-spec.start)+' 帧'
      if (browser) {
        const blob=await browserRender(spec,active.signal,report)
        const name=spec.title.trim().replace(/[\\/:*?"<>|]/g,'_')
        const frame=spec.format==='png' ? '-'+summary : ''
        link.href=URL.createObjectURL(blob)
        link.download=name+'-'+spec.resolution+frame+'.'+spec.format
        const size=blob.size<1048576 ? Math.ceil(blob.size/1024)+' KiB' : (blob.size/1048576).toFixed(1)+' MiB'
        message.textContent=summary+' 渲染完成 · '+size
      } else {
        const result=await localRender(spec,active.signal,report,token)
        link.href=base+result.download
        link.download=result.filename
        message.textContent=summary+' 渲染完成 · 下载链接最多保留 30 分钟'
      }
      link.hidden=false
      if (preview) {
        image.onload=()=>{
          image.hidden=false
          image.scrollIntoView({block:'nearest'})
        }
        image.onerror=()=>{message.textContent='无法显示预览，请下载 PNG 检查。'}
        image.src=link.href
      } else link.click()
    } catch (error) {
      const cancelled=error.name==='AbortError' && active.signal.aborted
      message.classList.toggle('error',!cancelled)
      message.textContent=cancelled ? '已取消渲染' : error.message || '渲染失败，请重试。'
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
      if (mode===$('nativeMode')) openNative()
    },
    cancel
  }
}
