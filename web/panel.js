import {title,subtitle} from './scene.js'

export const defaults = {
  main:true, title:'永恒超验统辖矩阵', font:'serif', size:152, gap:10, color:'#ffffff',
  sub:true, subtitle:'全域监护者', subFont:'serif', subSize:46, subGap:9, subColor:'#f4f1ff',
  decoration:true, line:true, cross:true, points:true, pattern:'solid', lineColor:'#f4edff',
  length:1580, stroke:3, crossSize:100,
  lights:true, starSize:100, glow:true, glowPower:80, glowRadius:100, tint:'#9685ff',
  shards:true, dispersion:true, zoom:true, zoomPower:100, invert:true, burst:true, flashPower:95,
  wipe:true, diamondSize:100, shade:false, caption:false,
  scale:100, x:0, y:474, lineY:120, subY:188, extra:0, bg:'sky', solid:'#172140'
}
export const presets = {
  default:defaults,
  ice:{...defaults, title:'寒霜之主', subtitle:'永恒的守望者', color:'#ebffff', size:178,
    gap:26,subColor:'#c9f8ff',tint:'#45caff',lineColor:'#84f5ff',length:1240,bg:'blue',pattern:'dash'},
  original:{...defaults,title,subtitle,size:150,gap:0,subSize:45,subGap:1,subFont:'latin',
    y:660,lineY:116,subY:169,length:1678,points:false,bg:'blue',subColor:'#ffffff'}
}
const fonts = {serif:'宋体',sans:'黑体',kai:'楷体',latin:'罗马体',custom:'本地字体'}
const choices = {font:fonts,subFont:fonts,pattern:{solid:'实线',dot:'点线',dash:'虚线'},
  bg:{sky:1,blue:1,transparent:1,black:1,solid:1}}
const limits = {}
const icon = name => '<i data-icon="'+name+'"></i>'
const toggle = (key,label,cls='switch') =>
  `<input type="checkbox" class="${cls}" data-key="${key}" aria-label="${label}">`
const group = (name,body,key,mark='') =>
  `<section class="group"><div class="section-head">${mark}<h2>${name}</h2>
    ${key ? toggle(key,name) : ''}</div><div class="body" ${key?'data-dep="'+key+'"':''}>${body}</div></section>`
function slider(key,label,min,max,unit='',step=1,dep='') {
  limits[key] = {min,max,step}
  return `<div class="slider" ${dep?'data-dep="'+dep+'"':''}><span>${label}</span>
    <input type="range" aria-label="${label}" data-key="${key}" min="${min}" max="${max}" step="${step}">
    <label class="value"><input type="number" data-key="${key}" aria-label="${label}数值" min="${min}" max="${max}" step="${step}">${unit}</label></div>`
}
const color = (key,label) => `<label class="color"><input type="color" aria-label="${label}" data-key="${key}"><span data-hex="${key}"></span></label>`
const row = (key,label,desc='') =>
  `<label class="option"><span>${label}</span>${desc ? '<small>'+desc+'</small>':''}${toggle(key,label)}</label>`
const checks = (key,label) => `<label class="check">${toggle(key,label,'box')}${label}</label>`

function textGroup(sub) {
  const [key,label,show,face,paint,size,gap] = sub ?
    ['subtitle','副标题','sub','subFont','subColor','subSize','subGap'] :
    ['title','主标题','main','font','color','size','gap']
  return group(label,`
    <div class="field"><input aria-label="${label}内容" data-key="${key}" type="text" maxlength="64" autocomplete="off" spellcheck="false" placeholder="输入${label}"><small data-count="${key}"></small></div>
    <div class="fontline">
      <div class="family"><span>Aa</span>
        <select data-key="${face}" aria-label="${label}字体">${Object.entries(fonts).map(([k,v])=>'<option value="'+k+'">'+v+'</option>').join('')}</select>
        ${icon('ChevronDown')}
      </div>
      ${color(paint,label+'颜色')}
    </div>
    ${slider(size,'字号',sub?12:36,sub?110:250,'px')}
    ${slider(gap,'字间距',-5,sub?45:60,'px')}`,show)
}

export function buildPanel() {
  document.querySelector('#type').innerHTML = textGroup(false)+textGroup(true)+
    group('分隔装饰',`<div class="checkrow">${checks('line','分隔线')}${checks('points','光点')}${checks('cross','中心十字')}</div>
      <div class="patterns" data-dep="line">${Object.entries(choices.pattern).map(([key,label])=>
        `<button data-style="${key}" aria-label="${label}" title="${label}"><b class="${key}"></b></button>`).join('')}</div>
      ${slider('length','线长',100,1920,'px',5)}
      ${slider('stroke','线宽',1,12,'px',.5,'line')}
      ${slider('crossSize','十字大小',30,200,'%',1,'cross')}
      <div class="option"><span>装饰颜色</span>${color('lineColor','装饰颜色')}</div>`,'decoration')+
    group('其他图层',row('caption','底部双行小字')+
      '<button id="fontLoad" class="soft">'+icon('Upload')+'载入本地字体</button>')
  document.querySelector('#effects').innerHTML =
    group('辉光',`<div class="option"><span>光晕颜色</span>${color('tint','光晕颜色')}</div>`+
      slider('glowPower','发光强度',0,200,'%')+slider('glowRadius','扩散半径',10,200,'%'),'glow')+
    group('星芒',slider('starSize','星芒大小',20,200,'%'),'lights')+
    group('入场动效',row('shards','碎片聚合','F013')+row('dispersion','色散')+row('zoom','缩放回弹')+
      slider('zoomPower','缩放强度',0,150,'%',1,'zoom')+row('invert','黑白反相','F039')+
      row('burst','曝光闪光','F044')+slider('flashPower','闪光强度',0,150,'%',1,'burst')+
      '<button class="soft" data-seek="4">播放入场 '+icon('Play')+'</button>')+
    group('退场动效',row('wipe','菱形消散','F242')+slider('diamondSize','网格大小',35,200,'%',1,'wipe')+
      '<button class="soft" data-seek="233">播放退场 '+icon('Play')+'</button>')
  document.querySelector('#layout').innerHTML =
    group('整体位置',slider('scale','整体缩放',25,160,'%')+slider('x','水平偏移',-960,960,'px')+
      slider('y','纵向坐标',0,1080,'px')+
      '<div class="positions"><button class="soft" data-y="474">画面居中</button><button class="soft" data-y="660">原片位置</button></div>')+
    group('垂直间距',slider('lineY','标题到线',0,320,'px')+slider('subY','主副标题',0,440,'px'))+
    group('时间',slider('extra','定格增减',-100,300,'帧')+
      '<div class="option"><span>动画总长</span><output id="duration"></output></div>')+
    group('辅助图层',row('shade','蓝紫暗底')+row('caption','底部双行小字'))+
    '<p>坐标与字号以 1920 × 1080 为基准。内容过长时会自动压缩字宽，以适应画面。</p>'
}

export function sanitized(raw) {
  const obj = {...defaults}
  for (const [key,def] of Object.entries(defaults)) {
    const v = raw?.[key]
    if (typeof def !== typeof v) continue
    if (typeof def === 'number') {
      if (!Number.isFinite(v)) continue
      const {min,max,step} = limits[key]
      obj[key] = Math.min(max,Math.max(min,Math.round(v/step)*step))
    } else if (typeof def === 'boolean') obj[key] = v
    else if (choices[key]) {
      if (Object.hasOwn(choices[key],v)) obj[key] = v
    } else if (def.startsWith('#')) {
      if (/^#[0-9a-f]{6}$/i.test(v)) obj[key] = v
    } else obj[key] = v.replace(/[\r\n]/g,' ').slice(0,64)
  }
  return obj
}

export function syncPanel(s,skip) {
  document.querySelectorAll('[data-key]').forEach(el => {
    const key = el.dataset.key, v = s[key]
    if (el.type==='checkbox') el.checked = v
    else if (el!==skip && el.value!==String(v)) el.value = v
    if (el.type==='range') el.style.setProperty('--fill',100*(v-el.min)/(el.max-el.min)+'%')
  })
  document.querySelectorAll('[data-dep]').forEach(el => {
    el.classList.toggle('off',!s[el.dataset.dep])
    el.inert = !s[el.dataset.dep]
  })
  document.querySelectorAll('[data-hex]').forEach(el=>el.textContent=s[el.dataset.hex].toUpperCase())
  document.querySelectorAll('[data-count]').forEach(el=>el.textContent=s[el.dataset.count].length+'/64')
  document.querySelectorAll('[data-style]').forEach(el=>el.setAttribute('aria-pressed',el.dataset.style===s.pattern))
  document.querySelectorAll('[data-bg]').forEach(el=>{
    el.setAttribute('aria-pressed',el.dataset.bg===s.bg)
    if (el.dataset.bg===s.bg) document.querySelector('#bgName').textContent=el.textContent.replace('…','')
  })
  document.querySelector('#chip').className = s.bg
  document.querySelector('#chip').style.backgroundColor = s.bg==='solid'?s.solid:''
  document.querySelector('#picture').classList.toggle('checker',s.bg==='transparent')
  document.querySelector('#duration').value = ((312+s.extra)/60).toFixed(2)+' 秒'
}
