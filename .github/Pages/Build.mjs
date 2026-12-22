// Build only from indexed blobs, never from an untracked local directory.
import { execFileSync } from 'node:child_process'
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import assert from 'node:assert/strict'

const repo = fileURLToPath(new URL('../../', import.meta.url))
const source = '官网/'
const assets = ['index.html', 'style.css', 'app.js', 'Scene.runtime.js', 'Preview.png', 'Vendor/LICENSE',
  'Screenshots/macOS/LANFileServer.png',
  'Screenshots/macOS/JobsMockTool.png',
  'Screenshots/macOS/JobsRemoteHost.png',
  'Screenshots/macOS/JobsHotspot.png',
  'Screenshots/macOS/JobsSystemMonitor.png',
  'Screenshots/macOS/JobsAppTrafficMonitor.png',
  'Screenshots/macOS/JobsNetScoper.png',
  'Screenshots/macOS/JobsScreenCapture.png',
  'Screenshots/macOS/JobsSSHKeyMgr.png',
  'Screenshots/macOS/JobsReverseIPA.png',
  'Screenshots/macOS/JobsCodexTokenMonitor.png',
  'Screenshots/macOS/JobsCodexAccountSwitcher.png',
  'Screenshots/Windows/LANFileServer.png',
  'Screenshots/Windows/JobsMockTool.png',
  'Screenshots/Windows/JobsRemoteHost.png',
  'Screenshots/Windows/JobsHotspot.png',
  'Screenshots/Windows/JobsSystemMonitor.png',
  'Screenshots/Windows/JobsAppTrafficMonitor.png',
  'Screenshots/Windows/JobsNetScoper.png',
  'Screenshots/Windows/JobsScreenCapture.png',
  'Screenshots/Windows/JobsSSHKeyMgr.png',
  'Screenshots/Windows/JobsReverseIPA.png',
  'Screenshots/Windows/JobsCodexTokenMonitor.png',
  'Screenshots/Windows/JobsCodexAccountSwitcher.png',
]
const git = (args,input) => execFileSync('git',args,{cwd:repo,input,maxBuffer:8*1024*1024})
const list = git(['ls-files','--stage','-z','--',source]).toString().split('\0').filter(Boolean)
const index = new Map(list.map(row=>{
  const [mode,sha,stage] = row.slice(0,row.indexOf('\t')).split(' ')
  const path = row.slice(row.indexOf('\t')+1)
  assert.equal(stage,'0',path)
  return [path,{mode,sha}]
}))
const attr = git(['check-attr','--cached','-z','--stdin','jobs-pages'],[...index.keys()].join('\0')+'\0').toString().split('\0')
const publish = []
for(let i=0;i<attr.length-1;i+=3) if(attr[i+2]==='set') publish.push(attr[i])
assert.deepEqual(publish.sort(),assets.map(file=>source+file).sort(),'Git attributes must match the complete public file list')
const blobs = new Map()
for(const file of assets){
  const {mode,sha} = index.get(source+file)
  assert.equal(mode,'100644','Expected a regular file: '+file)
  const blob = git(['cat-file','blob',sha])
  assert(blob.length > 0 && !blob.toString('utf8',0,80).includes('git-lfs.github.com/spec'),file)
  blobs.set(file,blob)
}
const html = blobs.get('index.html').toString()
assert(html.includes('<h1') && html.includes('class="item"'),'Missing directory')
assert(html.includes('src="./Scene.runtime.js"') && !html.includes('type="importmap"'))
const cards = [...html.matchAll(/<a class="item" href="([^"]+)"/g)]
assert(cards.length>0, 'Expected project cards')
for (const [,href] of cards) {
  const url = new URL(href)
  assert.equal(url.origin, 'https://github.com')
  assert(/^\/JobsKits\/[^/]+(?:\/tree\/main\/.+|\/releases)?$/.test(url.pathname) &&
    !url.hash && !url.search && !/\/README\.md$/i.test(url.pathname), href)
}
for(const ref of html.matchAll(/(?:src|href)="([^"]+)"/g)){
  const url=ref[1]
  if(url.startsWith('#')||url.startsWith('https://github.com/JobsKits/')) continue
  assert(url.startsWith('./') && blobs.has(url.slice(2)),url)
}
assert(process.argv[2], 'Pass a new output directory')
const dest = resolve(process.argv[2])
mkdirSync(dest)
for(const [file,data] of blobs){
  const output = join(dest,file)
  mkdirSync(dirname(output),{recursive:true})
  writeFileSync(output,data,{flag:'wx'})
}
console.log('GitHub Pages:',source,blobs.size,'static files')
