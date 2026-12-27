// A repeatable, resolution-independent backdrop. It is never part of a transparent render.
function randomStream(seed) {
  return () => (seed = Math.imul(seed, 1664525) + 1013904223 >>> 0) / 4294967296
}

function nebula() {
  const random = randomStream(101)
  const field = Float32Array.from({length: 65536}, random)
  function noise(x, y) {
    const ix = Math.floor(x), iy = Math.floor(y)
    let dx = x - ix, dy = y - iy
    dx *= dx * (3 - 2 * dx)
    dy *= dy * (3 - 2 * dy)
    const a = (ix & 255) + (iy & 255) * 256
    const b = ((ix + 1) & 255) + (iy & 255) * 256
    return (field[a]*(1-dx) + field[b]*dx)*(1-dy) +
      (field[(a+256)&65535]*(1-dx) + field[(b+256)&65535]*dx)*dy
  }
  function fbm(x, y, count) {
    let sum = 0, amount = .52
    while (count--) {
      sum += amount * noise(x,y)
      const t = 1.74*x - 1.18*y + 19.1
      y = 1.18*x + 1.74*y
      x = t
      amount *= .51
    }
    return sum
  }
  const canvas = document.createElement('canvas')
  canvas.width = 960
  canvas.height = 540
  const ctx = canvas.getContext('2d'), image = ctx.createImageData(960,540)
  for (let i=0; i<960*540; i++) {
    const x = i%960/480 - 1, y = Math.floor(i/960)/270 - 1
    const u = x*2.3, v = (y + .65*x)*2.8
    const w = fbm(u+24,v*.85,4) - .5
    const f = fbm(u+w*1.7,v*1.35+w*2.4+5,8)
    const arc = y + .68*x + .21*Math.sin(x*4+1.8) + w*.8
    const fall = Math.exp(-arc*arc*2.8)
    const fog = Math.pow(Math.max(0, f-.23),2.15) * (fall*1.7+.14)
    const veil = Math.exp(-arc*arc*8)*(.34+f)*(.28+Math.abs(x))
    const light = .7*Math.exp(-x*x*1.4 - y*y*3.5)
    const t = .5+.5*Math.sin(u*2.2+f*4+v*.8)
    const dust = (random()-.5)*3
    image.data.set([6+fog*(49+48*t)+11*veil+light*18+dust,
      8+fog*(57-15*t)+veil*10+light*19+dust,
      24+fog*152+veil*31+light*55+dust,255],i*4)
  }
  ctx.putImageData(image,0,0)
  return canvas
}

let clouds
export function paintSky(ctx, mode, solid) {
  if (mode === 'transparent') return
  if (mode === 'sky') {
    clouds ??= nebula()
    ctx.drawImage(clouds,0,0,1920,1080)
    const random = randomStream(1533)
    const glow = ctx.createRadialGradient(0,0,0,0,0,1)
    glow.addColorStop(0,'#ebe9ff')
    glow.addColorStop(.11,'#899fffaa')
    glow.addColorStop(.36,'#756dff44')
    glow.addColorStop(1,'#5b51ff00')
    for (let i=0; i<3300; i++) {
      const x = random()*1920, y = random()*1080
      const r = .3+Math.pow(random(),8)*1.38
      ctx.globalAlpha = .15+.83*random()
      if (r>1.4) {
        ctx.save()
        ctx.translate(x,y)
        ctx.scale(r*9,r*9)
        ctx.fillStyle = glow
        ctx.fillRect(-1,-1,2,2)
        ctx.restore()
      }
      ctx.fillStyle = ['#acc5ff','#ffffff','#ddd7ff','#c6abff'][i%4]
      ctx.beginPath()
      ctx.arc(x,y,r,0,Math.PI*2)
      ctx.fill()
    }
    ctx.globalAlpha = 1
  } else {
    if (mode === 'blue') {
      const grad = ctx.createRadialGradient(960,612,0,960,612,1080)
      grad.addColorStop(0,'#253764')
      grad.addColorStop(1,'#0a0f17')
      ctx.fillStyle = grad
    } else ctx.fillStyle = mode === 'black' ? '#000' : solid
    ctx.fillRect(0,0,1920,1080)
  }
}
