import {loadOriginalRuntime} from './runtime.js'
import {engineBytes} from './engine-bytes.js'
import {loadMatmul} from './matmul.js'

function matrixBackend(multiply) {
  return (a,b,out,m,k,n)=>{
    const buffers=[]
    try {
      for (const array of [a,b,out]) buffers.push(array.getBuffer('f32'))
      multiply(buffers[0].data,buffers[1].data,buffers[2].data,m,k,n)
    } finally {
      for (const view of buffers) view.release()
    }
  }
}

// Each export owns a dedicated worker and Python interpreter. Only the fixed
// module is imported. Titles and all other user options travel as JSON data.
export async function createOriginal(spec,progress=()=>{}) {
  const [py,archive,multiply]=await Promise.all([
    loadOriginalRuntime(progress),engineBytes(),loadMatmul().catch(()=>null)
  ])
  progress('正在载入原版 Python 渲染器和拟合参数…')
  py.unpackArchive(archive,'zip')
  // A fast unzip can leave the filesystem timestamp unchanged since startup.
  const imports=py.pyimport('importlib')
  try {imports.invalidate_caches()}
  finally {imports.destroy()}
  const bridge=py.pyimport('original')
  let renderer
  try {
    const settings=JSON.stringify(spec)
    renderer=multiply ? bridge.Renderer(settings,matrixBackend(multiply)) : bridge.Renderer(settings)
  } catch (error) {
    const reason=error.message?.match(/ValueError: (.+)/)
    if (reason) throw Error(reason[1])
    throw error
  } finally {
    bridge.destroy()
  }
  progress(multiply ? '正在渲染首帧…' : '未能加载 SIMD，正在用 NumPy 渲染首帧…')
  return {
    width:renderer.width,
    height:renderer.height,
    rgba(n,opaque=false) {
      const frame=renderer.rgba(n,opaque)
      try {
        const view=frame.getBuffer('u8')
        // Copy out before releasing Python's owner or growing WASM memory.
        try {return view.data.slice()}
        finally {view.release()}
      } finally {
        frame.destroy()
      }
    },
    close:()=>renderer.destroy()
  }
}
