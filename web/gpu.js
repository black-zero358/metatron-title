// Optional opaque MP4 pass. The buffers contain little-endian, straight RGBA8.
// Match the WASM compositor's integer rounding before converting to UNORM.
const shader=`
@group(0) @binding(0) var<storage,read> foreground: array<u32>;
@group(0) @binding(1) var<storage,read> background: array<u32>;
override width: u32;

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
  let a = fg >> 24u;
  let color = (a*rgb(fg) + (255u-a)*rgb(background[i]) + vec3u(127)) / vec3u(255);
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
    const pipeline=await device.createRenderPipelineAsync({
      layout:'auto',vertex:{module,entryPoint:'vertex'},
      fragment:{module,entryPoint:'over',constants:{width},targets:[{format}]}
    })
    const buffers=[0,1].map(()=>device.createBuffer({
      size:width*height*4,usage:GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_DST
    }))
    device.queue.writeBuffer(buffers[1],0,renderer.background())
    const group=device.createBindGroup({
      layout:pipeline.getBindGroupLayout(0),
      entries:buffers.map((buffer,binding)=>({binding,resource:{buffer}}))
    })
    return {
      close,
      async frame(rgba,time) {
        if (failure) throw failure
        device.pushErrorScope('validation')
        let frame
        try {
          device.queue.writeBuffer(buffers[0],0,rgba)
          const encoder=device.createCommandEncoder()
          const pass=encoder.beginRenderPass({colorAttachments:[{
            view:context.getCurrentTexture().createView(),loadOp:'clear',storeOp:'store'
          }]})
          pass.setPipeline(pipeline)
          pass.setBindGroup(0,group)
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
