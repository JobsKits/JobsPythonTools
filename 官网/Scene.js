import * as T from 'three'
import { RoundedBoxGeometry } from './Vendor/RoundedBoxGeometry.js'

const canvas = document.querySelector('.viewer canvas')
const holder = canvas.parentElement
// Keep the transparent product render in place until WebGL has drawn a frame.
const context = canvas.getContext('webgl2', { alpha:true, antialias:true, preserveDrawingBuffer:true })
if (context) mountScene()

function mountScene() {
  const renderer = new T.WebGLRenderer({ canvas, context })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
  renderer.shadowMap.enabled = true
  renderer.shadowMap.type = T.PCFSoftShadowMap
  const scene = new T.Scene()
  const camera = new T.OrthographicCamera(-4, 4, 3, -3, .1, 60)
  camera.position.set(0, 0, 15)
  const model = new T.Group()
  scene.add(model, new T.HemisphereLight(0xfffaff, 0x96a0be, 1.74))
  const studio = (x, y, z, color, strength) => {
    const light = new T.DirectionalLight(color, strength)
    light.position.set(x, y, z)
    scene.add(light)
    return light
  }
  const key = studio(-4, 7, 6, 0xfff2df, 2.1)
  key.castShadow = true
  Object.assign(key.shadow.camera, { left:-5, right:5, top:5, bottom:-5, near:.5, far:23 })
  key.shadow.mapSize.set(1024, 1024)
  key.shadow.normalBias = .017
  key.shadow.bias = -.00018
  studio(4, 2, 4, 0xc6eaff, .84)
  studio(2, 3, -5, 0xc9dfff, 3.5)

  const pi = Math.PI
  const ink = 0x152338, pearl = 0xfffdf2, metal = 0xaabbcd
  const paint = new Map()
  function mesh(parent, geometry, color, x, y, z) {
    if (!paint.has(color)) {
      const chrome = color === metal
      paint.set(color, new T.MeshStandardMaterial({
        color, metalness:chrome ? .54 : .08, roughness:chrome ? .27 : .39
      }))
    }
    const part = new T.Mesh(geometry, paint.get(color))
    part.position.set(x, y, z)
    part.castShadow = part.receiveShadow = true
    parent.add(part)
    return part
  }
  function group(parent, x, y, z) {
    const part = new T.Group()
    parent.add(part)
    part.position.set(x, y, z)
    return part
  }
  function box(parent, c, x, y, z, w, h, d, r = .055) {
    return mesh(parent, new RoundedBoxGeometry(w, h, d, 3, r), c, x, y, z)
  }
  function disk(parent, c, x, y, z, radius, depth) {
    const part = mesh(parent, new T.CylinderGeometry(radius, radius, depth, 56), c, x, y, z)
    part.rotation.x = pi / 2
    return part
  }
  function cable(parent, c, radius, points) {
    const path = new T.CatmullRomCurve3(points.map(p => new T.Vector3(...p)))
    return mesh(parent, new T.TubeGeometry(path, 56, radius, 12), c, 0, 0, 0)
  }

  // Three instruments in a carry case correspond to the directory's three categories.
  const pitch = .22, yaw = .31, roll = -.055, view = 3.8
  const grape = 0x5837b6, violet = 0x8b64ef, lilac = 0xc6b1ff
  const gold = 0xffb629, yellow = 0xffdb55, cyan = 0x45bdfa
  const chest = group(model, 0, -.38, 0)
  box(chest, 0x362763, 0, -1.47, 0, 5.52, 1.33, 2.25, .27)
  box(chest, grape, 0, -.99, 0, 5.62, 1.25, 2.36, .21)
  box(chest, violet, 0, -.54, 0, 5.71, .47, 2.4, .18)
  box(chest, 0x342061, 0, -.33, 0, 5.39, .22, 2.08, .1)
  box(chest, 0x583698, 0, .05, -1.09, 5.45, 2, .41, .2)
  box(chest, lilac, 0, .08, -1.05, 5.26, 1.96, .47, .21)
  for (const x of [-1.98, 1.98]) {
    box(chest, ink, x, -.98, 1.18, .61, .9, .17, .089)
    box(chest, metal, x, -.93, 1.28, .51, .73, .16, .07)
    box(chest, yellow, x, -.91, 1.37, .38, .47, .09)
    box(chest, 0x6e4618, x, -.78, 1.42, .23, .065, .03)
    box(chest, ink, x, -2.09, 0, .69, .2, 1.74)
  }
  // A recessed folding handle sits clear of the two latches.
  for (const x of [-.82,.82]) disk(chest, metal, x, -.86, 1.26, .18, .26)
  cable(chest, ink, .135, [[-.82,-.86,1.4],[-.82,-1.32,1.57],[-.7,-1.46,1.57],[.7,-1.46,1.57],[.82,-1.32,1.57],[.82,-.86,1.4]])
  box(chest, lilac, 0, -1.46, 1.57, 1.22, .35, .36, .14)
  for (const x of [-2.81,2.81]) {
    for (let i=0; i<3; i++) box(chest, violet, x, -1.21, (i-1)*.39, .1, .72, .12)
  }

  const radio = group(model, -1.84, .35, -.04)
  radio.rotation.z = .27
  box(radio, ink, 0, 0, 0, 1.57, 2.39, .71, .23)
  box(radio, cyan, 0, .09, .07, 1.58, 2.19, .79, .24)
  for (const x of [-.48,.48]) {
    box(radio, ink, x, 1.42, -.12, .15, 1.49, .15, .065)
    box(radio, metal, x, 1.26, -.12, .21, .38, .24)
  }
  for (let i=0; i<2; i++) {
    mesh(radio, new T.TorusGeometry(.32+.25*i,.062,12,40,1.68),pearl,0,-.01,.478)
      .rotation.z = pi/2 - .84
  }
  disk(radio, pearl, 0, -.006, .486, .092, .07)
  for (let i=0; i<3; i++) disk(radio, [ink,pearl,yellow][i], (i-1)*.27, .88, .46, .054, .05)

  const gauge = group(model, 0, 1.03, .24)
  box(gauge, metal, 0, -1.46, 0, .71, .87, .62)
  disk(gauge, grape, 0, 0, -.14, 1.23, .59)
  disk(gauge, lilac, 0, 0, .13, 1.25, .43)
  disk(gauge, ink, 0, 0, .31, 1.078, .23)
  mesh(gauge, new T.TorusGeometry(1.15,.103,16,64), pearl, 0, 0, .356)
  for (let i=0; i<19; i++) {
    const a = -pi*.21 + i*pi*1.42/18
    box(gauge, i<4 ? 0xff795b : 0xa2d5ff, .903*Math.cos(a), .903*Math.sin(a), .435,
      .04, i%3===0 ? .175 : .09, .032, .008).rotation.z = a - pi/2
  }
  const needle = group(gauge,0,0,.48)
  box(needle, yellow, .283,0,0,.91,.082,.08)
  disk(needle, pearl, 0,0,.012,.154,.11)
  disk(needle, grape, 0,0,.069,.085,.05)
  for (let i=0; i<7; i++) {
    const h = [.13,.21,.31,.2,.27,.36,.28][i]
    box(gauge, 0x54edc8, (i-3)*.14, -.68+h/2, .45, .077, h, .035)
  }

  const keyring = group(model, 1.9, 1.23, -.11)
  keyring.rotation.z = -.39
  mesh(keyring, new T.TorusGeometry(.566,.237,24,56), gold, 0,0,0)
  mesh(keyring, new T.TorusGeometry(.54,.105,16,56), yellow, 0,0,.167)
  box(keyring, gold, 0,-1.56,0,.49,2.12,.38,.09)
  box(keyring, yellow, -.14,-1.52,.19,.087,1.7,.035)
  for (const y of [-1.12,-1.75,-2.26]) box(keyring, gold, .34,y,0,.59,.34,.38)
  const tools = [radio, gauge, keyring]
  const levels = tools.map(t=>t.position.y)
  const selectedGroup = event => event.detail
  function select(index) {
    const start = tools.map(t=>t.position.y)
    return progress => tools.forEach((tool, i) => {
      tool.position.y = T.MathUtils.lerp(start[i], levels[i] + (i===index ? .52 : 0), progress)
      needle.rotation.z = .94 - .69 * (gauge.position.y-levels[1]) / .52
    })
  }
  needle.rotation.z = .94

  let rx = 0, ry = 0, drag = null, animation = 0, lost = false
  const reduced = matchMedia('(prefers-reduced-motion: reduce)')
  function draw() {
    if (lost) return
    model.rotation.set(pitch + rx, yaw + ry, roll, 'YXZ')
    renderer.render(scene, camera)
  }
  function layout() {
    const { width, height } = canvas.getBoundingClientRect()
    if (!width || !height) return
    const aspect = width / height
    const radius = Math.max(view, view * 1.2 / aspect)
    Object.assign(camera, { left:-radius*aspect, right:radius*aspect, top:radius-.19, bottom:-radius-.19 })
    camera.updateProjectionMatrix()
    renderer.setSize(width, height, false)
    draw()
  }

  // Animate only the transition between two states. No idle render loop.
  let finish
  function settle() {
    cancelAnimationFrame(animation)
    if (finish) finish(1)
    finish = null
    draw()
  }
  function animate(duration, update) {
    settle()
    finish = update
    if (reduced.matches || document.hidden || lost) return settle()
    const start = performance.now()
    const tick = now => {
      const f = Math.max(0, (now-start) / duration)
      if (f >= 1) return settle()
      update(1 - (1-f)**3)
      draw()
      animation = requestAnimationFrame(tick)
    }
    animation = requestAnimationFrame(tick)
  }
  let selected = -1
  document.addEventListener('select-group', event => {
    const choice = selectedGroup(event)
    if (choice === selected) return
    selected = choice
    settle()
    animate(430, select(choice))
  })
  canvas.onpointerdown = event => {
    settle()
    drag = [event.clientX, event.clientY, rx, ry]
    canvas.setPointerCapture(event.pointerId)
  }
  canvas.onpointermove = event => {
    if (!drag) return
    ry = drag[3] + (event.clientX-drag[0])*.012
    rx = T.MathUtils.clamp(drag[2] + (event.clientY-drag[1])*.012, -1, 1)
    draw()
  }
  canvas.onpointerup = canvas.onpointercancel = canvas.onlostpointercapture = () => { drag = null }
  const reset = () => { settle(); rx = ry = 0; draw() }
  holder.querySelector('.restore').onclick = reset
  canvas.onkeydown = event => {
    if (event.key === 'Home') {
      event.preventDefault()
      reset()
    } else if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
      event.preventDefault()
      settle()
      ry += event.key === 'ArrowLeft' ? -.3 : .3
      draw()
    }
  }
  canvas.addEventListener('webglcontextlost', event => {
    event.preventDefault()
    lost = true
    settle()
    holder.classList.remove('live')
  })
  canvas.addEventListener('webglcontextrestored', () => {
    lost = false
    layout()
    holder.classList.add('live')
  })
  reduced.addEventListener('change', settle)
  document.addEventListener('visibilitychange', () => { if (document.hidden) settle() })
  new ResizeObserver(layout).observe(canvas)
  if (!reduced.matches) ry = -.48
  layout()
  holder.classList.add('live')
  animate(780, progress => { ry = -.48 * (1-progress) })
}
