import { rmSync } from 'node:fs'
import path from 'node:path'
import { expect, type Locator, type Page, test } from './fixtures'
import { OWN, openFreshConversation, putAppBack, setProject, shot } from './helpers'
import { judgeOnFast } from './judge-turn'
import { PROJECT_DIR } from './paths.mjs'

// The owner's pictures of 11 Dec: an Evolve of four rounds of two Coders on the canvas - lines ran down the frame's left from
// every pick to every later Coder and from the work kept to every later Judge, too many to read ("oklar hâlâ çok karışık").
// Now one spine: one line into the frame, each round's bracket into its Judge, one line straight down from each Judge to the
// next round's line, one line into Checks. Played by the fake model: no measure command, so the Judge (the Fast tier's fake model) reads each round, the
// work kept of the round before too; KOLONİ picks on its word at Full auto.
const RECIPE = 'Evolve 4 passes, canvas'
// Pictures taken on request (KOLONI_SHOTS=1): runtime/shots/k-evolve-canvas-*.png.
const snap = async (target: Locator, name: string) => {
  if (process.env.KOLONI_SHOTS) await shot(target, `k-evolve-canvas-${name}`)
}

test.afterAll(async ({ request }) => putAppBack(request))
// (Its pictures sharp enough to read a line's way at the canvas's fitted zoom.)
test.use({ deviceScaleFactor: 2 })

/** The view has stopped moving: its transform the same twice, 300 ms apart (as helpers' `settled`). */
async function still(page: Page) {
  const viewport = () => page.locator('.react-flow__viewport').evaluate(el => (el as HTMLElement).style.transform)
  let last = ''
  await expect
    .poll(
      async () => {
        const [was, now] = [last, await viewport()]
        last = now
        return was === now
      },
      { intervals: [300] },
    )
    .toBe(true)
}

/**
 * An Evolve frame's lines as drawn (the owner's, 11 Dec: one spine, no side channel), in the canvas's own units - a path's
 * points as drawn, every card and text box mapped into them: how many of each kind, and what is wrong - a point left of its
 * cards (the gutter its door's fork and the rounds' lines ran down), inside a card not its own, over the frame's header or
 * done line; a line round to round not straight down the middle of the round it goes into; an arrow off its card's dots.
 */
const spine = (page: Page) =>
  page.locator('.react-flow__edges').evaluate(() => {
    const frame = document.querySelector<HTMLElement>('.react-flow__node-team')!
    const paths = [...document.querySelectorAll<SVGPathElement>('.react-flow__edge path.react-flow__edge-path')]
    const back = paths[0].getScreenCTM()!.inverse()
    const toFlow = (x: number, y: number) => new DOMPoint(x, y).matrixTransform(back)
    const box = (r: DOMRect) => {
      const [a, b] = [toFlow(r.left, r.top), toFlow(r.right, r.bottom)]
      return { x: a.x, y: a.y, w: b.x - a.x, h: b.y - a.y }
    }
    type Box = ReturnType<typeof box>
    const f = box(frame.getBoundingClientRect())
    const within = (b: Box) =>
      b.x >= f.x - 1 && b.y >= f.y - 1 && b.x + b.w <= f.x + f.w + 1 && b.y + b.h <= f.y + f.h + 1
    const cards = [...document.querySelectorAll<HTMLElement>('.react-flow__node:not(.react-flow__node-team)')]
      .map(el => ({
        id: el.dataset.id!,
        lead: /coordinator/.test(el.textContent ?? ''),
        box: box(el.getBoundingClientRect()),
        dots: [...el.querySelectorAll('.react-flow__handle')].map(h => {
          const r = h.getBoundingClientRect()
          return toFlow(r.left + r.width / 2, r.top + r.height / 2)
        }),
      }))
      .filter(card => within(card.box))
    const left = Math.min(...cards.map(c => c.box.x))
    // (Its words as drawn: cut where the element cuts them.)
    const text = (el: Element | null) => {
      if (!el?.textContent?.trim()) return []
      const range = document.createRange()
      range.selectNodeContents(el)
      const [r, own] = [range.getBoundingClientRect(), el.getBoundingClientRect()]
      const [x, y] = [Math.max(r.left, own.left), Math.max(r.top, own.top)]
      return [
        {
          id: el.className,
          box: box(new DOMRect(x, y, Math.min(r.right, own.right) - x, Math.min(r.bottom, own.bottom) - y)),
        },
      ]
    }
    const words = ['.team-title', '.team-steps', '.team-foot'].flatMap(one => text(frame.querySelector(one)))
    const inside = (p: { x: number; y: number }, b: Box, pad: number) =>
      p.x > b.x + pad && p.x < b.x + b.w - pad && p.y > b.y + pad && p.y < b.y + b.h - pad
    // (Its ends by its id - one to a folded round's line after its `@`; a door's from the agent named.)
    const ends = (id: string) => {
      const [s, t] = (id.split('@')[1] ?? id).replace(/^(work|door|spine):/, '').split('>')
      return [id.startsWith('door:') ? `agent:${s}` : s, t]
    }
    const lines = paths
      .map(path => {
        const id = path.closest('.react-flow__edge')!.getAttribute('data-id')!
        const length = path.getTotalLength()
        const points = Array.from({ length: Math.ceil(length / 4) + 1 }, (_, k) =>
          path.getPointAtLength(Math.min(length, k * 4)),
        )
        const [source, target] = ends(id)
        const at = path.getAttribute('marker-start') ? points[0] : points[points.length - 1]
        return { id, source, target, points, at }
      })
      .filter(line => cards.some(c => c.id === line.source || c.id === line.target) || line.target === frame.dataset.id)
      .filter(line => !line.source.startsWith('checks:'))
    const found: string[] = []
    // T2b redraws this: the frame→lead line runs in the gutter today
    const toLead = (line: { source: string; target: string }) =>
      line.source === frame.dataset.id && cards.some(c => c.lead && c.id === line.target)
    for (const line of lines) {
      if (!toLead(line) && line.points.some(p => p.x > f.x + 1 && p.x < left - 1 && p.y > f.y && p.y < f.y + f.h))
        found.push(`${line.id} left of the cards`)
      for (const card of cards.filter(c => c.id !== line.source && c.id !== line.target))
        if (line.points.some(p => inside(p, card.box, 2))) found.push(`${line.id} through ${card.id}`)
      for (const one of words) if (line.points.some(p => inside(p, one.box, 0))) found.push(`${line.id} over ${one.id}`)
      // (React Flow ends a line at its dot's outer edge, 4 px off its middle.)
      const card = cards.find(c => c.id === line.target)
      if (card && !card.dots.some(d => Math.hypot(d.x - line.at.x, d.y - line.at.y) <= 5))
        found.push(`${line.id} arrow at ${Math.round(line.at.x)},${Math.round(line.at.y)} off a dot`)
      const middle = card ? card.box.x + card.box.w / 2 : NaN
      if (line.id.startsWith('spine:') && line.points.some(p => !(Math.abs(p.x - middle) <= 2)))
        found.push(`${line.id} not straight down the middle`)
    }
    const count = (test: (line: (typeof lines)[number]) => boolean) => lines.filter(test).length
    const kinds = {
      door: count(line => line.target === frame.dataset.id),
      lead: count(toLead),
      fromLead: count(line => cards.some(c => c.lead && c.id === line.source)),
      brackets: count(line => line.target.startsWith('judge:')),
      spine: count(line => line.id.startsWith('spine:')),
      checks: count(line => line.target.startsWith('checks:')),
      all: lines.length,
    }
    return { found, kinds }
  })

async function evolve(page: Page, request: Parameters<typeof judgeOnFast>[0], word: string) {
  const id = await openFreshConversation(page, { leadWrites: false })
  await setProject(page, {
    spawn_approval: 'never',
    measure_command: '',
    check_command: 'python check.py',
    after_change: 'check',
  })
  const graph = {
    version: 1,
    steps: [{ id: 'build', name: 'Make it better', who: { candidates: 'Coder', most: 2 } }],
    ends: [{ id: 'end', then: 'in' }],
    arrows: [
      { from: 'start', to: 'build' },
      { from: 'build', to: 'end' },
    ],
    loops: [{ from: 'build', to: 'build', rounds: 3 }],
  }
  expect((await request.post('/api/recipes', { headers: OWN, data: { name: RECIPE, graph } })).ok()).toBe(true)
  const recipe = ((await (await request.get('/api/recipes')).json()).recipes as { id: string; name: string }[]).find(
    r => r.name === RECIPE,
  )
  const web = ((await (await request.get('/api/teams')).json()) as { id: string; name: string }[]).find(
    t => t.name === 'Web app',
  )
  const set = await request.patch(`/api/conversations/${id}`, {
    headers: OWN,
    data: { permission_mode: 'full_auto', teams_mode: 'manual', teams: [{ team_id: web!.id, recipe_id: recipe!.id }] },
  })
  expect(set.ok()).toBe(true)
  await page.getByLabel('Message', { exact: true }).fill(`evolve it, ev2 owner ${word}`)
  await page.getByRole('button', { name: 'Send', exact: true }).click()
}

/** What the spec changed, put back: the models, the project's commands, ev2.py, the recipe. */
async function putBack(page: Page, request: Parameters<typeof judgeOnFast>[0], models: () => Promise<void>) {
  await models()
  await setProject(page, { check_command: '', after_change: 'nothing' })
  rmSync(path.join(PROJECT_DIR, 'ev2.py'), { force: true })
  const { recipes } = (await (await request.get('/api/recipes')).json()) as { recipes: { id: string; name: string }[] }
  for (const one of recipes.filter(r => r.name === RECIPE))
    expect((await request.delete(`/api/recipes/${one.id}`, { headers: OWN })).ok()).toBe(true)
}

const evolved = (page: Page) =>
  expect(page.getByRole('region', { name: 'Chat' }).getByText('Evolved.').last()).toBeVisible({ timeout: 90_000 })

for (const theme of ['dark', 'light'] as const)
  test(`an Evolve of four rounds (${theme}): one line in, a bracket into each Judge, one straight down to each next round, one into Checks - nothing in its gutter`, async ({
    page,
    request,
  }) => {
    test.fixme(
      true,
      "T2b: Evolve's canvas under its lead - its fake-model script still plays the Orchestrator running the row, and no 'Evolved.' comes",
    )
    test.setTimeout(180_000)
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await page.setViewportSize({ width: 1600, height: 1900 })
    const models = await judgeOnFast(request)
    try {
      await evolve(page, request, theme)
      const rounds = page.locator('.react-flow__node-round')
      const frame = page.locator('.react-flow__node-team')
      await evolved(page)
      await expect(page.locator('.react-flow__node-checks')).toContainText('✓ check.py', { timeout: 30_000 })
      await expect(rounds).toHaveCount(4)
      // Its rounds folded (as a finished turn is drawn): one line down from each round's line to the next.
      const unfolded = rounds.locator('button[aria-expanded="true"]')
      while (await unfolded.count()) await unfolded.first().click()
      await expect(page.locator('.react-flow__node-judge')).toHaveCount(1)
      await still(page)
      if (theme === 'dark') await snap(frame, 'folded-dark')
      const folded = await spine(page)
      expect(folded.found).toEqual([])
      expect(folded.kinds).toMatchObject({ door: 1, spine: 3, checks: 1 })
      await page.getByRole('button', { name: 'Expand all' }).click()
      await expect(page.locator('.react-flow__node-judge')).toHaveCount(4)
      await still(page)
      await snap(frame, theme)
      const open = await spine(page)
      expect(open.found).toEqual([])
      expect(open.kinds).toEqual({ door: 1, lead: 1, fromLead: 2, brackets: 8, spine: 3, checks: 1, all: 16 })
    } finally {
      await putBack(page, request, models)
    }
  })

test('an Evolve stopped after its first round: one line in, its bracket, one line into Checks', async ({
  page,
  request,
}) => {
  test.fixme(
    true,
    "T2b: Evolve's canvas under its lead - its fake-model script still plays the Orchestrator running the row, and no 'Evolved.' comes",
  )
  test.setTimeout(120_000)
  await page.setViewportSize({ width: 1600, height: 1900 })
  const models = await judgeOnFast(request)
  try {
    await evolve(page, request, 'JUDGE-NOTHING-MISSING')
    await evolved(page)
    // (The fake Judge finds nothing missing in both readings, so the first round is the last: one round on the canvas.
    // The page does not write the sentence of why - it goes to the Lead - so only the stop is asserted.)
    await expect(page.locator('.react-flow__node-checks')).toContainText("KOLONİ's pick", { timeout: 30_000 })
    await expect(page.locator('.react-flow__node-round')).toHaveCount(1)
    await still(page)
    await snap(page.locator('.react-flow__node-team'), 'one-round')
    const one = await spine(page)
    expect(one.found).toEqual([])
    expect(one.kinds).toEqual({ door: 1, lead: 1, fromLead: 2, brackets: 2, spine: 0, checks: 1, all: 7 })
  } finally {
    await putBack(page, request, models)
  }
})
