export async function video({width,height}, fps, signal) {
  const {Muxer,ArrayBufferTarget}=await import('mp4-muxer')
  const config = {
    codec:width===3840?'avc1.640034':'avc1.64002a',width,height,
    bitrate:width===3840 ? 64000000 : 18000000,
    framerate:fps,avc:{format:'avc'}
  }
  if (!globalThis.VideoEncoder || !globalThis.VideoFrame || !(await VideoEncoder.isConfigSupported(config)).supported)
    throw Error('当前浏览器不支持该分辨率的 H.264 编码，请尝试降低分辨率或选择 MOV。')
  const target=new ArrayBufferTarget()
  const muxer=new Muxer({target,video:{codec:'avc',width,height,frameRate:fps},fastStart:'in-memory'})
  let error, received=0, sent=0
  const encoder=new VideoEncoder({
    output:(chunk,meta)=>{
      try {
        muxer.addVideoChunk(chunk,meta)
        received++
      } catch (e) {error=e}
    },
    error:e=>error=e
  })
  encoder.configure(config)
  const stamp=i=>Math.round(i*1e6/fps)
  return {
    async add(source) {
      while (encoder.encodeQueueSize>=5 && !error) {
        signal?.throwIfAborted()
        await new Promise(resolve=>setTimeout(resolve,6))
      }
      if (error) throw error
      const time={timestamp:stamp(sent),duration:stamp(sent+1)-stamp(sent)}
      if (typeof source==='function') source=await source(time)
      let frame
      if (source instanceof VideoFrame) frame=source
      else if (ArrayBuffer.isView(source)) {
        frame=new VideoFrame(source,{...time,format:'RGBA',codedWidth:width,codedHeight:height})
      } else frame=new VideoFrame(source,{...time,alpha:'discard'})
      try {
        encoder.encode(frame,{keyFrame:sent%fps===0})
        sent++
      } finally {frame.close()}
    },
    async finish() {
      await encoder.flush()
      if (error) throw error
      if (received!==sent) throw Error('浏览器未编码所有视频帧，请改用 MOV。')
      muxer.finalize()
      return new Blob([target.buffer],{type:'video/mp4'})
    },
    close() { if (encoder.state!=='closed') encoder.close() }
  }
}
