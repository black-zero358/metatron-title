import sheet from '../.work/web/sheet.json'
import { paintSky } from './sky.js'

export const { fps, start, end, origin, title, subtitle, sampleGlyphs } = sheet
const lettering = sheet.lettering.map(([path,x]) => [new Path2D(path),x])
const fonts = {
  serif: '"Sample", "SongFull", "Songti SC", "SimSun", "Noto Serif CJK SC", serif',
  sans: '"Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", sans-serif',
  kai: 'KaiTi, STKaiti, "Kaiti SC", cursive',
  latin: 'Georgia, "Times New Roman", serif',
  custom: '"LocalTitle", sans-serif'
}
export const frameEnd = s => end + s.extra
export const sample = (n,s) => sheet.frames[(n<122 ? n : Math.max(122,n-s.extra)) - start]
const clamp = x => Math.max(0,Math.min(1,x))

function canvasFor(width, height, scale) {
  const c = document.createElement('canvas')
  c.width = Math.round(width*scale)
  c.height = Math.round(height*scale)
  const ctx = c.getContext('2d')
  ctx.scale(scale,scale)
  return ctx
}

// Work in a 1920x1080 design space even when sampling the glyphs at 4K.
function ink(c, text, size, gap, face, color, bold, maxWidth = 1840) {
  c.save()
  c.fillStyle = color
  if (text === title && face === 'serif') {
    const width = 1842*size/150+gap*(lettering.length-1)
    c.scale(Math.min(1,1842/width),1)
    c.scale(size/150,size/150)
    c.translate(-960,-120)
    for (const [i,[path,x]] of lettering.entries()) {
      c.save()
      c.translate(x+(i-(lettering.length-1)/2)*gap*150/size,0)
      c.fill(path,'evenodd')
      c.restore()
    }
  } else {
    c.font = (bold ? 700 : 500) + ' ' + size + 'px ' + fonts[face]
    c.textBaseline = 'alphabetic'
    c.textAlign = 'center'
    c.letterSpacing = gap+'px'
    const m = c.measureText(text)
    c.scale(Math.min(1,maxWidth/Math.max(1,m.width)),1)
    c.fillText(text,gap/2,(m.actualBoundingBoxAscent-m.actualBoundingBoxDescent)/2)
  }
  c.restore()
}

function titleSprite(s, k, variant) {
  const c = canvasFor(1920,540,k)
  c.translate(960,270)
  const glyph = color => ink(c,s.title,s.size,s.gap,s.font,color,true)
  if (variant === 'face' && s.glow && s.glowPower) {
    // Render light on its own plane so the face remains sharp and opaque.
    c.save()
    c.shadowOffsetX = 2400*k
    c.translate(-2400,0)
    for (const [r,a,tint] of [[42,.7,s.tint],[18,.97,s.tint],[6,.85,s.color]]) {
      c.shadowColor = tint
      c.shadowBlur = r*k*s.glowRadius/100
      c.globalAlpha = clamp(a*s.glowPower/100)
      glyph(s.color)
      if (s.glowPower > 100) {
        c.globalAlpha = a*(s.glowPower-100)/100
        glyph(s.color)
      }
    }
    c.restore()
  }
  glyph(({dark:'#070614',red:'#ff356e',blue:'#26dfff'})[variant] || s.color)
  return c.canvas
}

function haze(c,x,y,w,h,color,opacity) {
  if (opacity<=0 || !w || !h) return
  c.save()
  c.translate(x,y)
  c.scale(w,h)
  const g = c.createRadialGradient(0,0,0,0,0,1)
  g.addColorStop(0, color)
  g.addColorStop(.3, color+'95')
  g.addColorStop(.68,color+'22')
  g.addColorStop(1,color+'00')
  c.fillStyle = g
  c.globalAlpha *= clamp(opacity)
  c.fillRect(-1,-1,2,2)
  c.restore()
}

function star(c, x, y, width, height, op, color, core = false) {
  if (op<=0 || width<=0 || height<=0) return
  c.save()
  c.translate(x,y)
  c.globalAlpha *= clamp(op)
  const dark = color === '#090615'
  haze(c,0,0,width*.85,height*.68,color,.44)
  haze(c,0,0,width*.35,height*.4,color,.85)
  c.scale(width,height)
  c.fillStyle = dark ? color : '#ffffff'
  for (let j=0; j<4; j++) {
    const spike = c.createLinearGradient(0,0,1,0)
    spike.addColorStop(0,c.fillStyle)
    spike.addColorStop(.28,core ? '#ffffff' : color)
    spike.addColorStop(1,color+'00')
    c.save()
    c.fillStyle = spike
    c.beginPath()
    c.moveTo(0,core ? -.24 : -.14)
    c.bezierCurveTo(.045,-.025,.15,-.012,1,0)
    c.bezierCurveTo(.15,.012,.045,.025,0,core ? .24 : .14)
    c.fill()
    c.restore()
    c.rotate(Math.PI/2)
  }
  c.beginPath()
  c.arc(0,0,core ? .085 : .046,0,2*Math.PI)
  c.fill()
  c.restore()
}

function glints(c,s,n) {
  for (const [x,y,w,h,begin,peak,hold,stop,mat] of sheet.stars) {
    if (n<=begin || n>=stop) continue
    const t = Math.min(1,(n-begin)/(peak-begin),(stop-n)/(stop-hold))
    const k = t**.93 * s.starSize/100
    const color = mat==='k' ? '#090615' : mat==='i' ? (x%2 ? '#ff89dd' : '#88ddff') : s.tint
    star(c,x-960,y-660,w*k,h*k,t*(mat==='h' ? .85 : 1),color)
  }
}

function separator(c,s,f) {
  if (!f.line || !s.decoration) return
  const half = f.reach*s.length/2
  const tint = s.lineColor
  c.save()
  c.translate(0,s.lineY)
  if (s.line) {
    c.save()
    c.globalAlpha = f.line
    const gradient = c.createLinearGradient(-half,0,half,0)
    for (const [pos,alpha] of [[0,'00'],[.13,'77'],[.33,'dd'],[.5,'ff'],[.67,'dd'],[.87,'77'],[1,'00']])
      gradient.addColorStop(pos,tint+alpha)
    c.lineCap = 'round'
    if (s.pattern === 'dot') c.setLineDash([.2,10+s.stroke])
    if (s.pattern === 'dash') c.setLineDash([22,12])
    c.strokeStyle = gradient
    c.lineWidth = s.stroke
    c.shadowColor = s.tint
    c.shadowBlur = 10*c.getTransform().a
    c.beginPath()
    c.moveTo(-half,0)
    c.lineTo(half,0)
    c.stroke()
    c.stroke()
    c.restore()
    haze(c,0,0,half,18,s.tint,f.line*.31)
  }
  const power = clamp(Math.min((f.n-44)*.84,(292-f.n)/18))
  if (s.points) {
    for (const sign of [-1,1]) {
      const x = sign*half*.71
      haze(c,x,0,31,11,s.tint,.86*f.line)
      star(c,x,0,23,13,.94*f.line,tint)
    }
  }
  if (s.cross) {
    const k = s.crossSize/100 * (.6+.4*power)
    haze(c,0,0,240*k,21*k,tint,power*.74)
    haze(c,0,0,110*k,52*k,s.tint,power*.7)
    star(c,0,0,114*k,72*k,power,tint,true)
  }
  c.restore()
}

function flash(c,s,f) {
  const a = s.flashPower/100
  if (!s.burst || !a || !f.flare) return
  c.save()
  c.globalAlpha = clamp(f.flare*a)
  haze(c,0,0,1380,514,s.tint,1)
  haze(c,0,0,1060,344,'#ffffff',1)
  if (f.n>=40) {
    for (let i=0; i<78; i++) {
      const x = Math.sin(78.13*i)*900, y = Math.cos(128.1*i)*375
      const gradient = c.createLinearGradient(x*.32,y*.32,x,y)
      gradient.addColorStop(0,'#ffffff99')
      gradient.addColorStop(1,s.tint+'00')
      c.fillStyle = gradient
      c.beginPath()
      c.moveTo(x*.3,0)
      c.lineTo(x-55,y)
      c.lineTo(x+55,y)
      c.fill()
    }
  }
  haze(c,0,0,1190,158,'#ffffff',f.flare*a)
  c.restore()
}

// Alternating half-period rows reproduce the diamond lattice in bossfx.optics.
function diamonds(c,dx,dy,r,y,parity=-1) {
  c.beginPath()
  for (let row=-5; row<=5; row++) {
    for (let col=-9; col<=9; col++) {
      if (parity>=0 && ((row+col)&1)!==parity) continue
      const x = (col+(row%2===0 ? .5 : 0))*dx, cy = y+row*dy*.5
      c.moveTo(x-r,cy)
      c.lineTo(x,cy-r*dy/dx)
      c.lineTo(x+r,cy)
      c.lineTo(x,cy+r*dy/dx)
      c.closePath()
    }
  }
  c.clip()
}

function drawMain(c,s,f,sprite) {
  const n = f.n
  if (!s.main || !s.title.trim() || !f.zoom) return
  const zoom = s.zoom ? 1+(f.zoom-1)*s.zoomPower/100 : 1
  const reverse = n>=39 && n<=43 && s.invert
  const draw = (variant,dx=0,alpha=1) => {
    if (alpha<=0) return
    c.save()
    c.globalAlpha *= clamp(alpha)
    c.translate(dx,0)
    c.scale(zoom,zoom)
    c.drawImage(sprite(variant),-960,-270,1920,540)
    c.restore()
  }
  if (s.shards && n<35) {
    const cut = clamp((n-12)/18)
    const dx = 160+122*clamp((18-n)/5)
    for (let j=0;j<2;j++) {
      c.save()
      diamonds(c,dx,dx*1.127,dx*(.15+.36*Math.sqrt(cut)), -80+35*cut,j)
      c.translate((1-cut)**2*37*(j?-1:1),0)
      c.globalAlpha = clamp((n-12)/3)
      draw('dark')
      if (s.dispersion) {
        c.globalCompositeOperation = 'lighter'
        draw('blue',f.split,.9)
        draw('red',-f.split,.88)
        c.globalCompositeOperation = 'source-over'
      }
      draw('face',0,f.white*cut)
      c.restore()
    }
    if (n<31) return
  }
  c.save()
  if (n>=242) {
    if (s.wipe) {
      const k = s.diamondSize/100
      const period = 186+3*Math.sin((n-250)*.13)
      diamonds(c,160*k,period*k,Math.max(0,f.radius)*k,(f.y-120)*k)
      c.globalAlpha = clamp((285-n)/13)
    } else c.globalAlpha = clamp((285-n)/32)
  }
  if (n<31 || (s.shards && n<=34))
    c.globalAlpha = clamp((n-(s.shards ? 30 : 12))/(s.shards ? 5 : 10))
  if (s.dispersion && !reverse && (n<31 || (n>=44 && n<85))) {
    draw('blue',f.split*1.8,.69)
    draw('red',-f.split*1.8,.69)
  }
  if (reverse) {
    draw('dark')
    draw('face',0,f.white)
  } else {
    draw('face')
    if (s.burst && f.shine && n>=44) {
      for (let i=1;i<7;i++) draw('face',i*6*(i%2?1:-1),.1*f.shine*s.flashPower/100)
    }
  }
  c.restore()
}

export class Renderer {
  constructor(canvas,width) {
    canvas.width = width
    canvas.height = width*9/16
    this.canvas = canvas
    this.c = canvas.getContext('2d')
    this.k = width/1920
    this.sprites = new Map()
  }
  render(s,n,background=s.bg) {
    const c = this.c, k = this.k, f = sample(n,s)
    const bgKey = [background,s.solid].join()
    if (bgKey !== this.bgKey) {
      this.bgKey = bgKey
      const b = canvasFor(1920,1080,k)
      paintSky(b,background,s.solid)
      this.bg = b.canvas
    }
    if (s !== this.cached) {
      this.sprites.clear()
      this.cached = s
    }
    const sprite = variant => {
      if (!this.sprites.has(variant)) this.sprites.set(variant,titleSprite(s,k,variant))
      return this.sprites.get(variant)
    }
    c.clearRect(0,0,this.canvas.width,this.canvas.height)
    c.drawImage(this.bg,0,0)
    c.save()
    c.scale(k,k)
    c.translate(960+s.x,s.y)
    c.scale(s.scale/100,s.scale/100)
    if (s.shade) haze(c,0,45,1800,300,'#22205f',f.shade*.87)
    if (f.n<=43) flash(c,s,f)
    drawMain(c,s,f,sprite)
    if (f.n>43) flash(c,s,f)
    if (s.lights) glints(c,s,f.n)
    separator(c,s,f)
    if (s.sub && f.sub && s.subtitle) {
      c.save()
      c.translate(0,s.subY)
      c.globalAlpha = f.sub
      if (s.glow) {
        c.shadowColor = s.tint
        c.shadowBlur = k*9*s.glowPower/100
      }
      ink(c,s.subtitle,s.subSize,s.subGap,s.subFont,s.subColor,false,1480)
      c.restore()
    }
    c.restore()
    if (s.caption && f.caption) {
      c.save()
      c.scale(k,k)
      c.translate(960,985)
      c.globalAlpha = f.caption
      if (s.sub) ink(c,s.subtitle,18,1,s.subFont,s.subColor,false)
      c.translate(0,36)
      if (s.main) ink(c,s.title,36,1,s.font,s.color,true)
      c.restore()
    }
  }
}
