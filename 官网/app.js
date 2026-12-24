const $ = selector => document.querySelector(selector)
const root = document.documentElement
const input = $('input')
const items = Array.from(document.querySelectorAll('.item'))
const screens = $('#screenshots')
const compare = $('.compare')
const buttons = Array.from(document.querySelectorAll('.chip'))
const theme = $('#theme'), language = $('#language')
const media = matchMedia('(prefers-color-scheme: dark)')
const key = id => document.body.dataset.model + '.' + id
function restore(menu) {
  try { menu.value = localStorage.getItem(key(menu.id)) || 'auto' } catch {}
  if (!menu.value) {
    menu.value='auto'
    if (menu===theme) {
      try { localStorage.setItem(key(menu.id),menu.value) } catch {}
    }
  }
}
function applyTheme() {
  root.toggleAttribute('data-dark', theme.value==='dark'||(theme.value==='auto'&&media.matches))
  root.dataset.theme=theme.value
}
const header = $('header')
const stops = $('.jump')
const [up, down] = stops.querySelectorAll('a')
function jump() {
  const end = root.scrollHeight - root.clientHeight
  const focused = document.activeElement
  stops.hidden = end <= 1
  up.hidden = root.scrollTop <= 1
  down.hidden = root.scrollTop >= end - 1
  if (!stops.hidden && focused === up && up.hidden) down.focus({preventScroll:true})
  if (!stops.hidden && focused === down && down.hidden) up.focus({preventScroll:true})
}
stops.addEventListener('click', event => {
  const link = event.target.closest('a')
  if (!link || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return
  event.preventDefault()
  window.scrollTo({top:link === up ? 0 : root.scrollHeight, behavior:'instant'})
  jump()
})
// 导航换行或切换语言后，分组吸顶和页内跳转共用实际高度。
new ResizeObserver(() => {
  root.style.setProperty('--nav-height', header.offsetHeight+'px')
}).observe(header)
function filter() {
  const active = buttons.findIndex(b=>b.getAttribute('aria-pressed')==='true')-1
  const query = input.value.trim().toLowerCase()
  let count=0
  for (const el of items) {
    const hit = active<0 || Number(el.dataset.group)===active
    el.hidden = !hit || !(el.innerText+' '+el.dataset.search).toLowerCase().includes(query)
    const pair = document.getElementById('screens-'+el.querySelector('h3').textContent)
    if (pair) pair.hidden = el.hidden
    if(!el.hidden)count++
  }
  $('output').textContent = String(count).padStart(2,'0')+' / '+items.length
  $('#empty').hidden = !!count
  const first = screens.querySelector('details:not([hidden])')
  screens.hidden = compare.hidden = !first
  if (first && !screens.querySelector('details[open]:not([hidden])')) first.open = true
  document.dispatchEvent(new CustomEvent('select-group',{detail:active}))
  jump()
}
buttons.forEach(btn=>btn.onclick=()=>{
  for(const other of buttons) other.setAttribute('aria-pressed',String(btn===other))
  filter()
})
// 顶栏沿用正文顺序和当前译文，搜索结果计数不属于标题。
function syncNavigation() {
  const nav = $('header nav')
  const links = Array.from(document.querySelectorAll('main > section[id]'), section => {
    const title = section.querySelector('h2').cloneNode(true)
    title.querySelector('output')?.remove()
    const link = document.createElement('a')
    link.href = '#' + section.id
    link.textContent = title.textContent.trim()
    return link
  })
  nav.replaceChildren(...links, ...nav.querySelectorAll('a:not([href^="#"])'))
}
// 仅在筛选隐藏整组时恢复默认结果，避免顶栏跳到不可见的目标。
$('header nav').addEventListener('click', event => {
  if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
  if (event.target.closest('a')?.hash !== '#screenshots' || !screens.hidden) return
  input.value = ''
  buttons[0].click()
})
function localize() {
  const langs=language.value==='auto' ? navigator.languages : [language.value]
  const data=JSON.parse($('#lexicon').textContent)
  const lang=langs.map(s=>/^zh-(tw|hk|mo|hant)/i.test(s)?'tw':s.split('-')[0]).find(k=>Object.hasOwn(data,k))||'en'
  const [headline,intro,labels,groups]=data[lang]
  const words=labels.split('|')
  root.lang=lang==='tw'?'zh-Hant':lang==='zh'?'zh-Hans':lang
  $('.lead').replaceChildren()
  const parts=headline.split('\n')
  $('.lead').append(parts[0])
  if(parts.length>1){
    const span=document.createElement('span')
    span.textContent=parts[1]
    $('.lead').append(document.createElement('br'),span)
  }
  $('#summary').textContent=intro
  for(const el of document.querySelectorAll('[data-word]'))el.textContent=words[el.dataset.word]
  for(const el of document.querySelectorAll('[data-label]')) {
    const text=words[el.dataset.label]
    el.setAttribute('aria-label',text)
    el.title=text
  }
  input.placeholder=words[3]
  language.options[0].textContent='🌐 '+words[11]
  buttons.slice(1).forEach((b,i)=>b.textContent=groups.split('|')[i])
  for(const el of items)el.querySelector('p').textContent=el.dataset[lang==='zh'||lang==='tw'?'zh':'alt']
  for(const el of document.querySelectorAll('[data-copy]')) el.textContent=el.dataset[lang==='zh'||lang==='tw'?'zh':'en']
  syncNavigation()
  filter()
}
for(const menu of [theme,language]){
  restore(menu)
  menu.onchange=()=>{
    try { localStorage.setItem(key(menu.id),menu.value) } catch {}
    if(menu===theme)applyTheme()
    else localize()
  }
}
media.addEventListener('change',applyTheme)
window.addEventListener('languagechange',localize)
// 恢复语言后首屏高度会变。直达或刷新分组时，避免浏览器沿用翻译前的滚动位置。
window.addEventListener('pageshow', event => {
  if (event.persisted || !location.hash || performance.getEntriesByType('navigation')[0]?.type === 'back_forward') return
  requestAnimationFrame(() => $('main > section:target')?.scrollIntoView())
})
input.oninput=filter
document.addEventListener('keydown',e=>{
  if(e.key==='/'&&!e.ctrlKey&&!e.altKey&&!e.metaKey&&e.target!==input){
    e.preventDefault()
    input.focus()
  }
  if(e.key==='Escape'&&e.target===input){input.value='';filter()}
})
new ResizeObserver(jump).observe(document.body)
window.addEventListener('resize',jump)
window.addEventListener('scroll',jump,{passive:true})
applyTheme()
localize()
