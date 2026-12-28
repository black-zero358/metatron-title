// Runtime has no Python, font URL or JS package dependencies outside the deploy manifest.
import {execFileSync} from 'node:child_process'
import {readFileSync,writeFileSync} from 'node:fs'
import {dirname,join} from 'node:path'

const target='wasm32-unknown-unknown'
const args=['--manifest-path','rust/Cargo.toml','--locked']
const run=(cmd,args,extra={})=>execFileSync(cmd,args,{stdio:'inherit',...extra})
run('uv',['run','--frozen','--extra','web','python','-m','tools.rust_assets'])
run('uv',['run','--frozen','--extra','web','python','rust/src/optics/prepare.py'])
run('cargo',['build',...args,'--lib','--release','--target',target,'--target-dir','rust/target'],{
  env:{...process.env,CARGO_TARGET_WASM32_UNKNOWN_UNKNOWN_RUSTFLAGS:'-Ctarget-feature=+simd128'}
})

// Distribute the notices from exactly the crates linked into the browser build.
const licenses={ab_glyph_rasterizer:'LICENSE',libm:'LICENSE.txt',miniz_oxide:'LICENSE-MIT.md',
  adler2:'LICENSE-0BSD','simd-adler32':'LICENSE.md','ttf-parser':'LICENSE-MIT'}
const {packages}=JSON.parse(execFileSync('cargo',['metadata',...args,'--format-version=1',
  '--filter-platform',target],{encoding:'utf8'}))
const notices=packages.filter(p=>p.source).map(p=>{
  if (!licenses[p.name]) throw Error('Missing license selection for '+p.name)
  return p.name+' '+p.version+'\n'+readFileSync(join(dirname(p.manifest_path),licenses[p.name]),'utf8')
})
writeFileSync('.work/rust/licenses.txt',notices.join('\n\n'))
