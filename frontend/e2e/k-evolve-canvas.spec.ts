import { rmSync } from 'node:fs'
import path from 'node:path'
import { expect, type Page, test } from './fixtures'
import { OWN, openFreshConversation, putAppBack, setProject } from './helpers'
import { judgeOnFast } from './judge-turn'
import { PROJECT_DIR } from './paths.mjs'

// The owner's pictures of 11 Dec: an Evolve of four passes of two Coders on the canvas, every round opened - lines ran
// down one channel at the frame's left, on top of each other, into cards' sides, and the line to Checks along the frame's
// done line. Played by the fake model: no measure command, so the Judge (the Fast tier's fake model) reads each round, the
// work kept of the round before too; KOLONİ picks on its word at Full auto.
const RECIPE = 'Evolve 4 passes, canvas'
// (Pictures for a person to look at: KOLONI_SHOTS, else runtime/shots like `shot`.)
const SHOTS = process.env.KOLONI_SHOTS || path.join(PROJECT_DIR, '..', '..', 'shots')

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
 * What is wrong with the lines of the frame, in the canvas's own units (a path's points as it is drawn, every card and
 * text box mapped into them): a line through a card not its own; two lines closer than 8 px for more than 24 px (not two
 * out of one card - a fork's trunk - nor two into one - a join); a line over the frame's header or done line, or along the
 * strip over its done line; an arrow that does not end at a dot of the card it goes to.
 */
const faults = (page: Page) =>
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
        box: box(el.getBoundingClientRect()),
        dots: [...el.querySelectorAll('.react-flow__handle')].map(h => {
          const r = h.getBoundingClientRect()
          return toFlow(r.left + r.width / 2, r.top + r.height / 2)
        }),
      }))
      .filter(card => within(card.box))
    // (Its words as drawn: cut where the element cuts them.)
    const text = (el: Element | null) => {
      if (!el?.textContent?.trim()) return []
      const range = document.createRange()
      range.selectNodeContents(el)
      const [r, own] = [range.getBoundingClientRect(), el.getBoundingClientRect()]
      const left = Math.max(r.left, own.left)
      const top = Math.max(r.top, own.top)
      const cut = new DOMRect(left, top, Math.min(r.right, own.right) - left, Math.min(r.bottom, own.bottom) - top)
      return [{ id: el.className, box: box(cut) }]
    }
    const words = ['.team-title', '.team-steps', '.team-foot'].flatMap(one => text(frame.querySelector(one)))
    const inside = (p: { x: number; y: number }, b: Box, pad: number) =>
      p.x > b.x + pad && p.x < b.x + b.w - pad && p.y > b.y + pad && p.y < b.y + b.h - pad
    const ends = (id: string) => {
      const [s, t] = id.replace(/^(work|door):/, '').split('>')
      return [id.startsWith('door:') ? `agent:${s}` : s, t]
    }
    const lines = paths
      .map(path => {
        const id = path.closest('.react-flow__edge')!.getAttribute('data-id')!
        const length = path.getTotalLength()
        const points = Array.from({ length: Math.ceil(length / 6) + 1 }, (_, k) =>
          path.getPointAtLength(Math.min(length, k * 6)),
        )
        const [source, target] = ends(id)
        const arrows = [
          ...(path.getAttribute('marker-end') ? [{ at: points[points.length - 1] }] : []),
          ...(path.getAttribute('marker-start') ? [{ at: points[0] }] : []),
        ]
        return { id, source, target, points, arrows }
      })
      .filter(line => cards.some(c => c.id === line.source || c.id === line.target) || line.target === frame.dataset.id)
    // (A finished frame's foot: the strip under its last row, and its done line.)
    const foot = frame.querySelector('.team-foot') ? Math.max(...cards.map(c => c.box.y + c.box.h)) : Infinity
    const found: string[] = []
    for (const line of lines) {
      if (line.points.some(p => p.y > foot + 2 && p.y < f.y + f.h && p.x > f.x && p.x < f.x + f.w))
        found.push(`${line.id} along the foot`)
      for (const card of cards.filter(c => c.id !== line.source && c.id !== line.target))
        if (line.points.some(p => inside(p, card.box, 2))) found.push(`${line.id} through ${card.id}`)
      for (const one of words) if (line.points.some(p => inside(p, one.box, 0))) found.push(`${line.id} over ${one.id}`)
      for (const { at } of line.arrows) {
        // (At the card it goes to - drawn from that end, `turned`, too -; React Flow ends it at its dot's outer edge, 4 px off.)
        const card = cards.find(c => c.id === line.target)
        if (card && !card.dots.some(d => Math.hypot(d.x - at.x, d.y - at.y) <= 5))
          found.push(`${line.id} arrow at ${Math.round(at.x)},${Math.round(at.y)} off a dot`)
      }
    }
    for (const [i, a] of lines.entries())
      for (const b of lines.slice(i + 1)) {
        // (One card's lines share a trunk - a fork -, and lines into one card their last leg - a join.)
        if (a.source === b.source || a.target === b.target) continue
        const shared = a.points.filter(p => b.points.some(q => Math.hypot(p.x - q.x, p.y - q.y) < 8)).length * 6
        if (shared > 24) found.push(`${a.id} on ${b.id} for ${shared}px`)
      }
    return found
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

for (const theme of ['dark', 'light'] as const)
  test(`an Evolve of four passes, every round open (${theme}): no line through a card, over the frame's words or on another`, async ({
    page,
    request,
  }) => {
    test.setTimeout(180_000)
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await page.setViewportSize({ width: 1600, height: 1900 })
    const putBack = await judgeOnFast(request)
    try {
      await evolve(page, request, theme)
      // While it runs: a picture of the rounds so far (as the owner's second), best-effort - the fake model is quick.
      const rounds = page.locator('.react-flow__node-round')
      const frame = page.locator('.react-flow__node-team')
      await expect(rounds).toHaveCount(2, { timeout: 60_000 })
      if (await frame.getByRole('button', { name: /^Stop / }).count()) {
        await page.getByRole('button', { name: 'Expand all' }).click()
        await frame.screenshot({ path: path.join(SHOTS, `k-evolve-canvas-running-${theme}.png`) }).catch(() => {})
      }
      await expect(page.getByRole('region', { name: 'Chat' }).getByText('Evolved.').last()).toBeVisible({
        timeout: 90_000,
      })
      await expect(page.locator('.react-flow__node-checks')).toContainText('✓ check.py', { timeout: 30_000 })
      await expect(rounds).toHaveCount(3)
      await page.getByRole('button', { name: 'Expand all' }).click()
      await expect(page.locator('.react-flow__node-judge')).toHaveCount(4)
      await still(page)
      await frame.screenshot({ path: path.join(SHOTS, `k-evolve-canvas-${theme}.png`) })
      expect(await faults(page)).toEqual([])
    } finally {
      await putBack()
      await setProject(page, { check_command: '', after_change: 'nothing' })
      rmSync(path.join(PROJECT_DIR, 'ev2.py'), { force: true })
      const { recipes } = (await (await request.get('/api/recipes')).json()) as {
        recipes: { id: string; name: string }[]
      }
      for (const one of recipes.filter(r => r.name === RECIPE))
        expect((await request.delete(`/api/recipes/${one.id}`, { headers: OWN })).ok()).toBe(true)
    }
  })
