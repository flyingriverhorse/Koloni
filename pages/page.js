// The live scene, where index.html's first script says it may run. Else, and where it cannot be read, the still pictures
const root = document.documentElement
if (root.classList.contains('may')) import('./scene.js').catch(() => root.classList.remove('may'))

// The film, the bar's button and the commands. Without this file the film has the browser's own controls and both systems can be chosen.
const film = document.querySelector('.film')
const video = film.querySelector('video')
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches
const CHAPTERS = [['You ask', 0], ['Agents open', 8.1], ['Each on its branch', 11.3], ['Merged and tested', 19.9]]

const press = document.createElement('button')
press.type = 'button'
press.className = 'play'
const row = document.createElement('div')
row.className = 'chapters'
row.role = 'group'
row.ariaLabel = 'The film'
row.append(press)
const marks = CHAPTERS.map(([name, from]) => {
  const one = document.createElement('button')
  one.type = 'button'
  one.textContent = name
  one.onclick = () => {
    wanted = true
    video.currentTime = from
    play()
  }
  row.append(one)
  return one
})
// plays when in sight, until it is stopped by hand; on a small screen, or where data is to be saved, only when asked
let wanted = !calm && innerWidth >= 820 && !navigator.connection?.saveData
const play = () => video.play().catch(() => {}) // (a browser may refuse to start it by itself: the button is there)
const show = () => { press.textContent = video.paused ? 'Play' : 'Pause' }
press.onclick = () => {
  wanted = video.paused
  wanted ? play() : video.pause()
}
video.onplay = video.onpause = show
video.ontimeupdate = () => {
  const at = CHAPTERS.findLastIndex(([, from]) => video.currentTime >= from - 0.05)
  marks.forEach((one, k) => (k === at && video.played.length ? one.setAttribute('aria-current', 'step') : one.removeAttribute('aria-current')))
}
video.controls = false
video.loop = true
show()
video.after(row)
new IntersectionObserver(([{ isIntersecting }], own) => {
  if (!isIntersecting) return
  video.poster = 'assets/run.jpg'
  own.disconnect()
}, { rootMargin: '100%' }).observe(video)
new IntersectionObserver(([{ isIntersecting }]) => (isIntersecting ? wanted && play() : video.pause()), { threshold: 0.4 }).observe(video)

// The bar's button comes when the first screen's own has gone
const later = document.querySelector('.bar .button')
new IntersectionObserver(([{ isIntersecting }]) => later.classList.toggle('later', isIntersecting)).observe(document.querySelector('.first .button'))

const code = document.querySelector('.code')
if (!/Win/.test(navigator.userAgent)) code.querySelector('#on-unix').checked = true
const copy = code.querySelector('button')
copy.hidden = !navigator.clipboard
copy.onclick = async () => {
  const text = [...code.querySelectorAll('pre')].find((one) => one.offsetParent).textContent
  copy.textContent = await navigator.clipboard.writeText(text).then(() => 'Copied', () => 'Not copied')
  setTimeout(() => (copy.textContent = 'Copy'), 2000)
}
