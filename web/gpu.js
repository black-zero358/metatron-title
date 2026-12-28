// Optional opaque MP4 pass. The buffers contain little-endian, straight RGBA8.
// Match the WASM compositor's integer rounding before converting to UNORM.
const shader=`
@group(0) @binding(0) var<storage,read> foreground: array<u32>;
@group(0) @binding(1) var<storage,read> background: array<u32>;
@group(0) @binding(2) var<storage,read> veil: array<u32>;
override width: u32;
override veilOffset: u32;

@vertex fn vertex(@builtin(vertex_index) i: u32) -> @builtin(position) vec4f {
  let xy = array(vec2f(-1,-1),vec2f(3,-1),vec2f(-1,3));
  return vec4f(xy[i],0,1);
}

fn rgb(pixel: u32) -> vec3u {
  return (vec3u(pixel) >> vec3u(0,8,16)) & vec3u(255);
}

@fragment fn over(@builtin(position) p: vec4f) -> @location(0) vec4f {
  let i = u32(p.y) * width + u32(p.x);
  let fg = foreground[i];
  var alpha = fg >> 24u;
  var color = rgb(fg);
  // Match Veil::apply, including rounding to straight RGBA8 before flattening.
  if (i >= veilOffset && i-veilOffset < arrayLength(&veil)) {
    let shade = veil[i-veilOffset];
    let b = (shade >> 24u) * (255u-alpha);
    if (b > 0u) {
      let a = alpha*255u;
      let total = a+b;
      color = (a*color + b*rgb(shade) + vec3u(total/2u)) / vec3u(total);
      alpha = (total+127u)/255u;
    }
  }
  color = (alpha*color + (255u-alpha)*rgb(background[i]) + vec3u(127)) / vec3u(255);
  return vec4f(vec3f(color)/255.0,1);
}`

export async function compositor(renderer) {
  const adapter=await navigator.gpu?.requestAdapter()
  if (!adapter) throw Error('WebGPU 不可用')
  const {width,height}=renderer
  const canvas=new OffscreenCanvas(width,height)
  const context=canvas.getContext('webgpu')
  if (!context) throw Error('浏览器不支持离屏 WebGPU')
  const device=await adapter.requestDevice()
  function close() {
    context.unconfigure()
    device.destroy()
  }
  try {
    let failure
    device.lost.then(info=>failure=info)
    device.addEventListener('uncapturederror',event=>{
      event.preventDefault()
      failure=event.error
    })
    const format=navigator.gpu.getPreferredCanvasFormat()
    context.configure({device,format,alphaMode:'opaque'})
    const module=device.createShaderModule({code:shader})
    const scale=width/1920
    const veilOffset=320*scale*width
    const pipeline=await device.createRenderPipelineAsync({
      layout:'auto',vertex:{module,entryPoint:'vertex'},
      fragment:{module,entryPoint:'over',constants:{width,veilOffset},targets:[{format}]}
    })
    const storage=size=>device.createBuffer({size,usage:GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_DST})
    const foreground=storage(width*height*4)
    const background=storage(width*height*4)
    device.queue.writeBuffer(background,0,renderer.background())
    const bind=shade=>device.createBindGroup({
      layout:pipeline.getBindGroupLayout(0),
      entries:[foreground,background,shade].map((buffer,binding)=>({binding,resource:{buffer}}))
    })
    // An empty veil binds one zero-initialized, transparent pixel. The full
    // 640-row strip is only allocated for the shade and all layer selections.
    const plain=bind(storage(4))
    const veil=renderer.hasVeil ? storage(width*640*scale*4) : null
    const shaded=veil && bind(veil)
    return {
      close,
      async frame(n,time) {
        if (failure) throw failure
        device.pushErrorScope('validation')
        let frame
        try {
          // Upload borrowed views before the next WASM call can grow memory.
          // An unchanged strength returns no bytes and reuses the last strip.
          const layer=veil && renderer.veil(n)
          if (layer?.rgba && layer.key>0) device.queue.writeBuffer(veil,0,layer.rgba)
          device.queue.writeBuffer(foreground,0,renderer.foreground(n))
          const encoder=device.createCommandEncoder()
          const pass=encoder.beginRenderPass({colorAttachments:[{
            view:context.getCurrentTexture().createView(),loadOp:'clear',storeOp:'store'
          }]})
          pass.setPipeline(pipeline)
          pass.setBindGroup(0,layer?.key>0 ? shaded : plain)
          pass.draw(3)
          pass.end()
          device.queue.submit([encoder.finish()])
          // Snapshot before the canvas presents. No pixel readback to JavaScript.
          frame=new VideoFrame(canvas,{...time,alpha:'discard'})
        } finally {
          const error=await device.popErrorScope()
          if (error || failure) {
            frame?.close()
            throw error || failure
          }
        }
        return frame
      }
    }
  } catch (error) {
    close()
    throw error
  }
}
