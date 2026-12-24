'use strict';
/* The page's two films: pictures made by scripts/brand/hive.py, moved by the scroll position.
   film.json says when each picture is (t, a stop at each whole number), how the comb moves from one
   to the next, and where in each the things stand that words are pinned to: those words are text.
   Between two pictures both are laid on the place between them, so the camera glides and nothing
   doubles, also while only every eighth has arrived. Reduced motion, a slow line or no script: the
   page keeps its still pictures (the script in its head decides). */
{
const STOPS = 5, AHEAD = 12, root = document.documentElement;
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const smooth = f => f * f * f * (f * (f * 6 - 15) + 10);
const phone = matchMedia('(max-width: 760px), (max-aspect-ratio: 1/1)'), calm = matchMedia('(prefers-reduced-motion: reduce)');

function film(scene) {
  const stage = scene.querySelector('.stage'), hero = scene.querySelector('.hero'), pen = stage.getContext('2d');
  const says = [...scene.querySelectorAll('.says li')], pins = [...scene.querySelectorAll('.pins>*')];
  let map, ways, files, ready, folder, size, box, now, at = 0, before = 0, running = false;

  /* ---- Pictures: the files stay packed; only those near the scroll position are unpacked ---- */
  const kept = k => k % 8 === 0;
  async function unpack(k) {
    if (ready[k] || !files[k]) return;
    const mine = ready, one = ready[k] = {};
    try { one.picture = await createImageBitmap(files[k]); } catch { delete mine[k]; return; }
    if (mine === ready) again(); else one.picture.close();
  }
  function around() {
    for (let k = Math.max(0, Math.floor(at) - AHEAD); k < Math.min(map.t.length, at + AHEAD); k++) unpack(k);
    for (const k in ready) if (!kept(k) && Math.abs(k - at) > 2 * AHEAD && ready[k].picture) { ready[k].picture.close(); delete ready[k]; }
  }
  async function load() {
    const from = `assets/hive/${scene.dataset.film}${phone.matches ? '-phone' : ''}/`;
    if (folder === from) return;
    folder = from;
    const next = await (await fetch(from + 'film.json')).json();
    if (folder !== from) return;
    map = next; files = []; ready = {}; at = 0;
    // From the first picture's flat place to that of each other one
    ways = [new DOMMatrix()];
    for (const move of map.move) ways.push(new DOMMatrix(move).multiply(ways.at(-1)));
    measure();
    const order = new Set();
    for (const step of [8, 4, 2, 1]) for (let k = 0; k < map.t.length; k += step) order.add(k);
    const queue = order.values();
    const fetchNext = async () => {
      for (const k of queue) {
        if (folder !== from) return;
        const answer = await fetch(`${from}${String(k).padStart(3, '0')}.webp`).catch(() => null);
        const file = answer?.ok && await answer.blob();
        if (!file || folder !== from) continue;
        files[k] = file;
        if (kept(k) || Math.abs(k - at) <= AHEAD) unpack(k);
      }
    };
    for (let n = 0; n < 6; n++) fetchNext();
  }

  /* ---- Drawing ---- */
  function measure() {
    if (!map) return;
    const place = scene.getBoundingClientRect(), W = stage.clientWidth, H = stage.clientHeight, [w, h] = map.size;
    const s = Math.max(W / w, H / h) * 1.02, dots = Math.min(devicePixelRatio || 1, 2, Math.max(1, 1920 / W));
    size = {top: place.top + scrollY, length: place.height - innerHeight, high: innerHeight};
    box = {W, H, w: w * s, h: h * s, dots};
    stage.width = Math.round(W * dots); stage.height = Math.round(H * dots);
    scene.style.setProperty('--h', `${box.h.toFixed()}px`);
    for (const one of pins) one.half = one.firstElementChild.offsetWidth / 2 + 10;
    now = undefined;
    again();
  }
  const near = (k, step) => { while (map.t[k] !== undefined && !ready[k]?.picture) k += step; return ready[k]?.picture ? k : -1; };
  function put(k, way, much, x, y) {
    const m = way.multiply(ways[k].inverse());
    pen.setTransform(box.dots * box.w, 0, 0, box.dots * box.h, box.dots * x, box.dots * y);
    pen.transform(m.a, m.b, m.c, m.d, m.e, m.f);
    pen.globalAlpha = much;
    pen.drawImage(ready[k].picture, 0, 0, 1, 1);
  }
  function paint(k, f, x, y) {
    const low = near(k, -1), high = near(k + 1, 1);
    if (low < 0 && high < 0) return;
    // The flat place at k + f, a part of the way from k to k + 1
    const [a, b, c, d, e, g] = map.move[k];
    const way = new DOMMatrix([1 + (a - 1) * f, b * f, c * f, 1 + (d - 1) * f, e * f, g * f]).multiply(ways[k]);
    if (low < 0 || high < 0) { put(low < 0 ? high : low, way, 1, x, y); return; }
    const much = smooth(clamp(((k + f - low) / (high - low) - .25) / .5));
    // The one that sees more lies below, so that no edge shows
    const step = ways[high].multiply(ways[low].inverse()), wider = step.a * step.d - step.b * step.c < 1;
    const [below, above, cover] = wider ? [high, low, 1 - much] : [low, high, much];
    if (cover < 1) put(below, way, 1, x, y);
    if (cover > 0) put(above, way, cover, x, y);
  }
  function pin(one, t, k, f, x, y) {
    const on = t >= +one.dataset.from && t <= +one.dataset.to;
    one.classList.toggle('on', on);
    if (!on) return;
    const way = map.at[one.dataset.at], [a, b] = [way[k], way[k + 1]];
    const left = clamp(x + (a[0] + (b[0] - a[0]) * f) * box.w, one.half, box.W - one.half);
    one.style.transform = `translate(${left.toFixed(1)}px,${(y + (a[1] + (b[1] - a[1]) * f) * box.h).toFixed(1)}px)`;
  }
  function place(raw) {
    const i = clamp(Math.floor(raw), 0, STOPS - 1), t = raw < 0 ? raw : i + smooth(clamp((raw - i - .08) / .84));
    let k = 0, end = map.t.length - 1;
    while (end - k > 1) { const half = (k + end) >> 1; if (map.t[half] <= t) k = half; else end = half; }
    const f = clamp((t - map.t[k]) / (map.t[k + 1] - map.t[k])), along = list => list[k] + (list[k + 1] - list[k]) * f;
    const x = (box.W - box.w) * along(map.middle), y = (box.H - box.h) / 2;
    at = k + f;
    around();
    paint(k, f, x, y);
    if (hero) {
      const out = clamp(raw / .4);
      hero.style.opacity = 1 - out;
      hero.style.transform = `translateY(${-out * 40}px)`;
      hero.style.visibility = out < 1 ? '' : 'hidden';
    }
    // The first film opens with the hero, the second with its first text
    const shown = hero ? (raw > .5 ? Math.round(raw) - 1 : -1) : raw > -.25 ? Math.max(0, Math.round(raw)) : -1;
    says.forEach((one, n) => one.classList.toggle('on', n === shown));
    for (const one of pins) pin(one, t, k, f, x, y);
  }

  /* ---- The film follows the scroll position with a little weight; the scrolling is the browser's ---- */
  function goal() {
    const way = scrollY - size.top;
    return way < 0 ? Math.max(map.t[0], -map.t[0] * way / size.high) : Math.min(STOPS, way / size.length * (STOPS + .25));
  }
  function draw(time) {
    running = false;
    const far = scrollY - size.top;
    if (!root.classList.contains('live') || far < -1.5 * size.high || far > size.length + 1.5 * size.high) return;
    const to = goal(), step = Math.min(50, time - before || 16);
    before = time;
    now = now === undefined || Math.abs(to - now) > 2.5 ? to : now + (to - now) * (1 - Math.exp(-step / 130));
    if (Math.abs(to - now) < .0006) now = to;
    place(now);
    if (now !== to) { running = true; requestAnimationFrame(draw); }
  }
  function again() {
    if (running || !map) return;
    running = true;
    requestAnimationFrame(draw);
  }
  addEventListener('scroll', again, {passive: true});
  // The texts are there for screen readers and the keyboard all the time: a link that gets the focus brings its stop
  says.forEach((one, n) => one.addEventListener('focusin', () => {
    if (one.classList.contains('on') || !root.classList.contains('live')) return;
    const place = scene.getBoundingClientRect();
    scrollTo({top: place.top + scrollY + (place.height - innerHeight) * (n + (hero ? 1 : 0)) / (STOPS + .25) + 2, behavior: 'instant'});
  }));
  return {measure, load};
}

if (root.classList.contains('live')) {
  const films = [...document.querySelectorAll('[data-film]')].map(scene => {
    const one = film(scene), start = () => one.load().catch(() => root.classList.remove('live'));
    new IntersectionObserver((seen, eye) => {
      if (!seen.at(-1).isIntersecting) return;
      eye.disconnect();
      phone.addEventListener('change', start);
      if (document.readyState === 'complete') start(); else addEventListener('load', start, {once: true});
    }, {rootMargin: '150% 0px'}).observe(scene);
    return one;
  });
  // The page above a film may still grow (fonts, a turned phone): measured then, never while scrolling
  let wait;
  const all = () => { clearTimeout(wait); wait = setTimeout(() => films.forEach(one => one.measure()), 80); };
  new ResizeObserver(all).observe(document.body);
  addEventListener('resize', all);
  calm.addEventListener('change', () => { if (calm.matches) root.classList.remove('live'); });
}

/* ---- Copying the commands ---- */
for (const box of document.querySelectorAll('.code')) {
  const button = box.querySelector('button');
  button.hidden = !navigator.clipboard;
  button.addEventListener('click', async () => {
    await navigator.clipboard.writeText([...box.querySelectorAll('pre')].find(one => one.offsetParent).textContent);
    button.textContent = 'Copied';
    setTimeout(() => { button.textContent = 'Copy'; }, 1600);
  });
}
}
