import assets from './releases.json' with {type:'json'}

export const root='https://github.com/black-zero358/metatron-title/releases/download/samples-v1/'
export function release(name) {
  if (!Object.hasOwn(assets,name)) throw Error('未知的发布文件')
  return assets[name]
}

export function blockSize(name) {
  return (name.endsWith('.zip') ? 2 : 8)*1024**2
}
