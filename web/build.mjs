import { build } from 'esbuild'
import { copyFile, writeFile, readFile, readdir, unlink } from 'node:fs/promises'

const dist = '.work/web/dist'
const { metafile } = await build({
  entryPoints: ['web/editor.js', 'web/editor.css', 'web/worker.js'], loader:{'.wasm':'file','.bin':'file'}, bundle: true, minify: true,
  outdir: dist, format: 'esm', target: 'es2022', splitting: true,
  metafile: true, legalComments: 'inline', logLevel: 'info', external: ['*.woff2']
})
for (const name of ['index.html', 'logo.svg']) await copyFile('web/' + name, dist + '/' + name)
const licenses = await Promise.all(['lucide', 'fflate', 'mp4-muxer'].map(async name =>
  name + '\n' + await readFile('node_modules/' + name + '/LICENSE', 'utf8')))
licenses.push(await readFile('.work/rust/licenses.txt','utf8'))
await writeFile(dist + '/licenses.txt', licenses.join('\n\n'))
// The publication allowlist excludes all local renders, tests and working files.
const files = ['index.html', 'logo.svg', 'OFL.txt', 'sample.woff2', 'cjk.woff2', 'licenses.txt',
  ...Object.keys(metafile.outputs).map(path => path.split('/').pop())]
await writeFile('.work/web/public.json', JSON.stringify(files))
for (const name of await readdir(dist)) {
  if (/^[\w-]+-[A-Z0-9]{8}\.(?:js|wasm|bin)$/.test(name) && !files.includes(name))
    await unlink(dist + '/' + name)
}
