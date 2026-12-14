import { rmSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { expect, type Locator, test } from './fixtures'
import { OWN, openFreshConversation, settled, setProject, shot, putAppBack, underCards } from './helpers'
import { PROJECT_DIR } from './paths.mjs'

// (The app's settings outlive the spec - 0.1.11: what it changed is put back for the specs after it.)
test.afterAll(async ({ request }) => putAppBack(request))

// K-evrim on the canvas (the user's, 5 Nov): an Evolve of two rounds, played by the fake model - its first round one line,
// the second's Coders right under it in the team's frame. A card clicked with the mouse moving a few pixels was pinned
// where it stood: once a round folded above it, it stayed down, under and out of its frame.
const RECIPE = 'Evolve 2 rounds, tuval'
const MEASURE = 'measure_ev2.py'

test.afterEach(async ({ page, request }) => {
  await setProject(page, { measure_command: '', check_command: '', after_change: 'nothing' })
  for (const file of [MEASURE, 'ev2.py']) rmSync(path.join(PROJECT_DIR, file), { force: true })
  const { recipes } = (await (await request.get('/api/recipes')).json()) as { recipes: { id: string; name: string }[] }
  for (const recipe of recipes)
    if (recipe.name === RECIPE)
      expect((await request.delete(`/api/recipes/${recipe.id}`, { headers: OWN })).ok()).toBe(true)
})

const rect = async (one: Locator) => (await one.boundingBox())!
/**
 * How far `card` stands under `line`, in the canvas's own units - the page's px divided by its fitted zoom: under an Evolve's
 * round line a row's gap, 28 (the owner's, 11 Dec), so a bound of 30 holds at any zoom.
 */
const under = async (card: Locator, line: Locator) => {
  const transform = await card
    .page()
    .locator('.react-flow__viewport')
    .evaluate(el => (el as HTMLElement).style.transform)
  const zoom = Number(/scale\(([\d.]+)\)/.exec(transform)?.[1] ?? 1)
  const [c, l] = [await rect(card), await rect(line)]
  return (c.y - (l.y + l.height)) / zoom
}

test('Evolve’s rounds on the canvas: the first a line, the second under it in the frame - a card clicked with a jitter follows the layout', async ({
  page,
  request,
}) => {
  test.fixme(
    true,
    "T2b: Evolve's canvas under its lead - its fake-model script still plays the Orchestrator running the row, and no 'Evolved.' comes",
  )
  test.setTimeout(90_000)
  await page.setViewportSize({ width: 1440, height: 900 })
  const id = await openFreshConversation(page, { leadWrites: false })
  writeFileSync(path.join(PROJECT_DIR, MEASURE), "print(len(open('ev2.py').read()))\n")
  // (KOLONİ's checks at the recipe's end: its Checks box is the frame's last part - start-backend.mjs writes check.py.)
  await setProject(page, {
    spawn_approval: 'never',
    measure_command: `python ${MEASURE}`,
    check_command: 'python check.py',
    after_change: 'check',
  })
  const graph = {
    version: 1,
    steps: [{ id: 'build', name: 'Try it', who: { candidates: 'Coder', most: 2 } }],
    ends: [{ id: 'end', then: 'in' }],
    arrows: [
      { from: 'start', to: 'build' },
      { from: 'build', to: 'end' },
    ],
    loops: [{ from: 'build', to: 'build', rounds: 1 }],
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
  await page.getByLabel('Message', { exact: true }).fill('evolve it, ev2')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(page.getByRole('region', { name: 'Chat' }).getByText('Evolved.').last()).toBeVisible({ timeout: 60_000 })

  // (An Evolve's every round has its line - its newest's too, over its cards, folding nothing: the owner's, 11 Dec.)
  const rounds = page.locator('.react-flow__node-round')
  const [line, newest] = [rounds.first(), rounds.last()]
  const frame = page.locator('.react-flow__node-team')
  const card = (name: string) =>
    page
      .locator('.react-flow__node-agent')
      .filter({ has: page.locator('.node-title, .node-chip-name', { hasText: new RegExp(`^${name}$`) }) })
  await expect(rounds).toHaveCount(2)
  await expect(line).toContainText('Round 1 · Coder, Coder 2')
  await expect(newest).toContainText('Round 2 · Coder 3, Coder 4')
  await expect(card('Coder')).toHaveCount(0)
  const checks = page.locator('.react-flow__node-checks')
  await expect(checks).toContainText('✓ check.py', { timeout: 30_000 })
  await settled(page)
  await shot(page, 'k-evrim-tuval-two-rounds')
  // The Checks box is joined to what it checked - the work that went on, round 2's pick (0.1.12: not every candidate of
  // the round) - and on to Ready for you, in place of the frame's own line (the owner's, 9 Dec: one arrow in, none out).
  const idOf = async (one: Locator) => (await one.getAttribute('data-id'))!
  const [box, ready] = [await idOf(checks), await idOf(page.locator('.react-flow__node-ready'))]
  const into = (id: string) => page.locator(`.react-flow__edge[data-testid$=">${id}"]`)
  await expect(page.getByTestId(`rf__edge-${await idOf(card('Coder 4'))}>${box}`)).toHaveCount(1)
  await expect(into(box)).toHaveCount(1)
  await expect(card('Coder 4')).toContainText('picked by KOLONİ')
  await expect(page.getByTestId(`rf__edge-${box}>${ready}`)).toHaveCount(1)
  await expect(into(ready)).toHaveCount(1)
  // (The frame's own dot for it hidden: no line leaves by it.)
  await expect(frame.locator('.react-flow__handle.team-out.found-handle')).toHaveCount(1)
  // No line runs behind a card: the round's into the two under it bends half way between, the one into Checks goes round
  // the row.
  expect(await underCards(page)).toEqual([])
  const inFrame = async (one: Locator) => {
    const [f, b] = [await rect(frame), await rect(one)]
    return (
      b.x >= f.x - 1 && b.y >= f.y - 1 && b.x + b.width <= f.x + f.width + 1 && b.y + b.height <= f.y + f.height + 1
    )
  }
  // Right under their round's line, in the frame.
  for (const name of ['Coder 3', 'Coder 4']) {
    expect(await inFrame(card(name)), name).toBe(true)
    expect(await under(card(name), newest)).toBeLessThan(30)
  }
  // Checks dragged out of its frame, under it (the review, 9 Dec: a straight line ran from Coder 3 through Coder 4): the
  // pick still joined to it, round the cards.
  const [outline, grip] = [await rect(frame), await rect(checks.locator('.node-head'))]
  await page.mouse.move(grip.x + 40, grip.y + 8)
  await page.mouse.down()
  await page.mouse.move(grip.x - 120, outline.y + outline.height + 60, { steps: 8 })
  await page.mouse.up()
  await settled(page)
  expect((await rect(checks)).y).toBeGreaterThan(outline.y + outline.height)
  await expect(into(box)).toHaveCount(1)
  expect(await underCards(page)).toEqual([])

  // Everything open: round 1's cards over round 2's. Coder 3 (its chip: a finished agent of the newest round) clicked with
  // the mouse moving 3 pixels, round 1 folded again: Coder 3 goes back up under its round's line, in its frame.
  await page.getByRole('button', { name: 'Expand all' }).click()
  await expect(card('Coder')).toHaveCount(1)
  await settled(page)
  const head = card('Coder 3')
  const at = await rect(head)
  await page.mouse.move(at.x + at.width / 2, at.y + 10)
  await page.mouse.down()
  await page.mouse.move(at.x + at.width / 2 + 3, at.y + 10, { steps: 3 })
  await page.mouse.up()
  await line.getByRole('button', { expanded: true }).click()
  await expect(card('Coder')).toHaveCount(0)
  await expect.poll(() => inFrame(card('Coder 3'))).toBe(true)
  expect(await under(card('Coder 3'), newest)).toBeLessThan(30)
  await shot(page, 'k-evrim-tuval-folded-again')
})
