'use strict';
/* The hive at work: pictures made by scripts/brand/hive.py, one after another as the page scrolls.
   anchors.json says where the cells stand in each, so the words over them are real text.
   Without this file, with reduced motion or on a slow line the page keeps its still pictures. */
{
const FOLDER = 'assets/hive/', STOPS = 5, RIGHT = .67; // where in the pictures the subject stands
const $ = q => document.querySelector(q);
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const smooth = f => f * f * f * (f * (f * 6 - 15) + 10);
const scene = $('.scene'), stage = $('.stage'), hero = $('.hero'), pen = stage.getContext('2d');
const says = [...document.querySelectorAll('.says li')], pins = [...document.querySelectorAll('.pins>*')];
const calm = matchMedia('(prefers-reduced-motion: reduce)'), line = navigator.connection;
const slow = line && (line.saveData || /2g|3g/.test(line.effectiveType));
const pictures = [];
let map = null, now = -1, before = 0, running = false;

async function load(k) {
  const one = new Image();
  one.src = `${FOLDER}${String(k).padStart(3, '0')}.webp`;
  await one.decode();
  pictures[k] = one;
  again();
}

/* The picture covers the stage; its subject stands right of the words, on a phone in the middle */
function fit() {
  const W = stage.clientWidth, H = stage.clientHeight, [w, h] = map.size, s = Math.max(W / w, H / h);
  const x = clamp((innerWidth <= 760 ? .5 : RIGHT) * W - RIGHT * w * s, W - w * s, 0);
  return {W, H, x, y: (H - h * s) / 2, w: w * s, h: h * s};
}
/* Between two pictures both are drawn, one over the other; until all are here, the nearest one */
function paint(at, box) {
  const dots = Math.min(devicePixelRatio || 1, 2), W = Math.round(box.W * dots), H = Math.round(box.H * dots);
  if (stage.width !== W || stage.height !== H) { stage.width = W; stage.height = H; }
  pen.setTransform(dots, 0, 0, dots, 0, 0);
  const put = (one, much) => { pen.globalAlpha = much; pen.drawImage(one, box.x, box.y, box.w, box.h); };
  const k = Math.floor(at);
  if (pictures[k] && pictures[k + 1]) { put(pictures[k], 1); put(pictures[k + 1], at - k); return; }
  let best = -1;
  pictures.forEach((_, n) => { if (best < 0 || Math.abs(n - at) < Math.abs(best - at)) best = n; });
  if (best >= 0) put(pictures[best], 1);
}
function place(raw) {
  const i = Math.min(STOPS - 1, Math.floor(raw)), t = i + smooth(clamp((raw - i - .1) / .8));
  const at = t / STOPS * (map.frames - 1), box = fit();
  paint(at, box);
  const out = clamp(raw / .4);
  hero.style.opacity = 1 - out;
  hero.style.transform = `translateY(${-out * 40}px)`;
  hero.style.visibility = out < 1 ? '' : 'hidden';
  says.forEach((one, n) => one.classList.toggle('on', raw > .5 && Math.round(raw) === n + 1));
  scene.style.setProperty('--h', box.h.toFixed() + 'px');
  const k = Math.floor(at), f = at - k;
  for (const one of pins) {
    const on = t >= +one.dataset.from && t <= +one.dataset.to;
    one.classList.toggle('on', on);
    if (!on) continue;
    const way = map.at[one.dataset.at], a = way[k], b = way[Math.min(k + 1, map.frames - 1)];
    const half = one.firstElementChild.offsetWidth / 2 + 10;
    const x = clamp(box.x + (a[0] + (b[0] - a[0]) * f) * box.w, half, box.W - half);
    one.style.transform = `translate(${x.toFixed(1)}px,${(box.y + (a[1] + (b[1] - a[1]) * f) * box.h).toFixed(1)}px)`;
  }
}

/* The scene follows the scroll position with a little weight; the scrolling itself is the browser's */
function goal() {
  const r = scene.getBoundingClientRect();
  return Math.min(STOPS, clamp(-r.top / (r.height - innerHeight)) * (STOPS + .25));
}
function draw(time) {
  running = document.documentElement.classList.contains('live');
  if (!running) return;
  const to = goal(), step = Math.min(50, time - before || 16);
  before = time;
  now = now < 0 || Math.abs(to - now) > 2.5 ? to : now + (to - now) * (1 - Math.exp(-step / 150));
  if (Math.abs(to - now) < .0008) now = to;
  place(now);
  running = now !== to;
  if (running) requestAnimationFrame(draw);
}
function again() {
  if (running) return;
  running = true;
  before = 0;
  requestAnimationFrame(draw);
}

async function start() {
  if (calm.matches || slow) return;
  map ??= await (await fetch(FOLDER + 'anchors.json')).json();
  if (!pictures[0]) await load(0);
  document.documentElement.classList.add('live');
  again();
  if (document.readyState !== 'complete') await new Promise(done => addEventListener('load', done, {once: true}));
  // The stops first, then ever finer between them: who scrolls early already sees the story.
  const order = new Set();
  for (const step of [10, 5, 2, 1]) for (let k = step; k < map.frames; k += step) if (!pictures[k]) order.add(k);
  const queue = order.values();
  const next = async () => { for (const k of queue) await load(k).catch(() => {}); };
  for (let n = 0; n < 6; n++) next();
}
addEventListener('scroll', again, {passive: true});
addEventListener('resize', again);
calm.addEventListener('change', () => { document.documentElement.classList.remove('live'); start(); });
start().catch(() => document.documentElement.classList.remove('live'));
}
