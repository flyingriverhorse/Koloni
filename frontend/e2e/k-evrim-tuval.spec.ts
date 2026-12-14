import { expect, type Locator, test } from './fixtures'
import { OWN, openFreshConversation, settled, setProject, shot, putAppBack, repoProject, underCards } from './helpers'

// (The app's settings outlive the spec - 0.1.11: what it changed is put back for the specs after it.)
test.afterAll(async ({ request }) => putAppBack(request))

// K-evrim on the canvas (the user's, 5 Nov): an Evolve of two rounds, played by the fake model - its first round one line,
// the second's Coders right under it in the team's frame. A card clicked with the mouse moving a few pixels was pinned
// where it stood: once a round folded above it, it stayed down, under and out of its frame. (0.2.0: the team's lead runs
// the Evolve on its own git branch - the project a git repository of its own, so the lead has a branch and the candidates
// copies of it.)
const RECIPE = 'Evolve 2 rounds, tuval'
const MEASURE = 'measure_ev2.py'

test.afterEach(async ({ request }) => {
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
  test.setTimeout(90_000)
  await page.setViewportSize({ width: 1440, height: 900 })
  const root = repoProject('evrim', { [MEASURE]: "print(len(open('ev2.py').read()))\n" })
  const id = await openFreshConversation(page, { leadWrites: false, root })
  await setProject(page, { spawn_approval: 'never', measure_command: `python ${MEASURE}` }, root)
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
  // (The turn's last thing drawn: KOLONİ's Checks node of the picks, after the Orchestrator.)
  await expect(page.locator('.react-flow__node-checks')).toContainText("KOLONİ's pick: Coder 4", { timeout: 30_000 })
  await settled(page)
  await shot(page, 'k-evrim-tuval-two-rounds')
  // Round 2's pick, the work that went on - KOLONİ's Checked section says each pick, its node after the Orchestrator
  // (0.2.0: no Checks box in the frame, no Ready for you at the recipe's end).
  await expect(card('Coder 4')).toContainText('picked by KOLONİ')
  await expect(page.locator('.react-flow__node-ready')).toHaveCount(0)
  // No line runs behind a card: the round's into the two under it bends half way between.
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
