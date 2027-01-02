import { mkdtempSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { expect, test, type Locator, type Page } from './fixtures'
import { messageBox, openFreshConversation, OWN, say } from './helpers'
import { letMapOn } from './plan-map.mjs'

/** The Reviewer's group, by its title (the lead's group may name the Reviewer as the one it waits for). */
const reviewerGroup = (page: Page) =>
  page.locator('.react-flow__node-agent').filter({ has: page.locator('.node-title', { hasText: /^Reviewer$/ }) })

/** Where each node is on the canvas (React Flow places every node by a transform) and whether it shows. */
async function placed(page: Page) {
  return page.locator('.react-flow__node').evaluateAll(all =>
    Object.fromEntries(
      all.map(n => {
        const el = n as HTMLElement
        const [x, y] = (el.style.transform.match(/-?[\d.]+/g) ?? []).map(Number)
        return [el.dataset.id ?? '', { x, y, shown: el.style.visibility }]
      }),
    ),
  )
}

/** Wait until the view has finished fitting itself to the work. */
async function settled(page: Page) {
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

async function drag(page: Page, handle: Locator, dx: number, dy: number, during?: () => Promise<void>) {
  const box = await handle.boundingBox()
  if (!box) throw new Error('nothing to take hold of')
  await page.mouse.move(box.x + box.width / 2, box.y + 12)
  await page.mouse.down()
  await page.mouse.move(box.x + box.width / 2 + dx, box.y + 12 + dy, { steps: 8 })
  await during?.()
  await page.mouse.up()
}

test('the user’s (5 Nov): two agents are two small nodes - what each did is counted on it, and the side panel shows it', async ({
  page,
}) => {
  await openFreshConversation(page)
  const chat = page.getByRole('region', { name: 'Chat' })
  await page.getByLabel('Message', { exact: true }).fill('review the greeting')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(chat.getByText('The reviewer found no problems.')).toBeVisible()

  // Joined by the line of the hand-off; three lines each at most, nothing inside.
  const agents = page.locator('.react-flow__node-agent')
  const reviewer = reviewerGroup(page)
  await expect(agents).toHaveCount(2)
  await expect(page.locator('.react-flow__edge')).toHaveCount(2)
  await expect(reviewer.locator('.node-head')).toContainText('Reviewer')
  await expect(reviewer.locator('.node-body > *')).toHaveText(['Done ✓', '1 tool'])
  await expect(page.getByRole('button', { name: /^(Expand|Collapse) Reviewer$/ })).toHaveCount(0)
  // every agent node is as tall as the others
  const heights = await agents.evaluateAll(all => all.map(n => Math.round(n.getBoundingClientRect().height)))
  expect(new Set(heights).size).toBe(1)

  // Dragged, it moves alone.
  await settled(page)
  const before = await placed(page)
  const ids = Object.keys(before)
  const reviewerId = ids.find(id => id.startsWith('agent:') && before[id].y > 200)!
  await drag(page, reviewer, 70, 50, async () => {
    expect(Object.values(await placed(page)).map(p => p.shown)).toEqual(ids.map(() => 'visible'))
  })
  const moved = await placed(page)
  expect(moved[reviewerId].x - before[reviewerId].x).toBeGreaterThan(20)
  for (const id of ids.filter(one => one !== reviewerId)) expect(moved[id]).toEqual(before[id])

  // Picked, the side panel shows its report card: who asked it what.
  await reviewer.getByText('Reviewer', { exact: true }).click()
  const inspector = page.getByRole('complementary', { name: 'Inspector' })
  await expect(inspector.getByText('Review hello.py')).toBeVisible()
})

test('an agent that waits for your answer is lit, and says so on its state line', async ({ page }) => {
  await openFreshConversation(page)
  await page.getByLabel('Message', { exact: true }).fill('review the greeting carefully')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(page.locator('[data-run="waiting_approval"]')).toBeVisible()

  // (k-soru, 0.2.1: the Reviewer's question goes to the Orchestrator, which asks you itself - it is the one lit)
  const lead = page.locator('.react-flow__node-agent').filter({ hasText: 'Waits for your answer' })
  await expect(lead).toHaveCount(1)
  await expect(lead.locator('.node')).toHaveClass(/node-approval/)
  await expect(reviewerGroup(page)).not.toContainText('Waits for your answer')

  // (the Orchestrator's own question: its card's options, then Submit)
  const card = page.getByRole('region', { name: 'Chat' }).getByRole('form', { name: 'Orchestrator asks' })
  await card.getByRole('radio', { name: 'strict' }).check()
  await card.getByRole('button', { name: 'Submit' }).click()
  await expect(page.locator('[data-run="completed"]')).toBeVisible()
})

// 2 Jan: beside a tall drawing and a small one the note opened below the screen, and its words went in unseen.
test('a note of yours opens where you see it, whatever is drawn already', async ({ page }) => {
  await page.setViewportSize({ width: 1500, height: 900 })
  const id = await openFreshConversation(page)
  await say(page, 'hello', 'Hello! Ask me to read or change a file.')
  const tall = Array.from({ length: 34 }, (_, i) => `- step ${i + 1} of the order`).join('\n')
  const put = [
    { id: 'flow', text: tall },
    { id: 'prices', text: 'Prices: 12, 14, 15' },
  ]
  const drawn = await page.request.patch(`/api/conversations/${id}/canvas`, { headers: OWN, data: { put } })
  expect(drawn.ok(), await drawn.text()).toBe(true)
  for (const words of ['first', 'second', 'third']) {
    await page.getByRole('button', { name: 'Add a note' }).click()
    const note = page.locator('.react-flow__node textarea')
    await expect(note).toBeFocused()
    await settled(page)
    // (All of it: the browser reckons 0.9999999 of it at times.)
    await expect(note).toBeInViewport({ ratio: 0.999 })
    await note.fill(words)
    await note.press('Control+Enter')
    await expect(note).toHaveCount(0)
  }
})

/** Which boxes lie on another: of the work, and of the drawn groups with them - not one on the group it is in. */
const overlapping = (page: Page, held: string[] = []) =>
  page.locator('.react-flow__node').evaluateAll((all, held) => {
    const boxes = all.map(el => ({ id: el.getAttribute('data-id')!, at: el.getBoundingClientRect() }))
    const isHeld = (a: string, b: string) => a.startsWith('drawn:') && held.includes(b)
    return boxes.flatMap((a, i) =>
      boxes
        .slice(i + 1)
        .filter(b => !isHeld(a.id, b.id) && !isHeld(b.id, a.id))
        .filter(
          ({ at }) =>
            a.at.left < at.right - 1 &&
            at.left < a.at.right - 1 &&
            a.at.top < at.bottom - 1 &&
            at.top < a.at.bottom - 1,
        )
        .map(b => `${a.id} on ${b.id}`),
    )
  }, held)

// 2 Jan: with every step folded away "It is done when" went to the corner, over your message; dragged onto the groups it
// stayed over them and their first step.
test('no box lies on another: with all the steps in a group folded, and with a box dragged onto the group', async ({
  page,
}) => {
  test.setTimeout(90_000)
  await page.setViewportSize({ width: 1280, height: 900 })
  await page.addInitScript(() => localStorage.setItem('koloni-theme', 'light'))
  letMapOn(0)
  const id = await openFreshConversation(page, { root: mkdtempSync(path.join(os.tmpdir(), 'koloni-groups-')) })
  await messageBox(page).fill('Let customers keep a delivery address, but show me a plan first')
  await messageBox(page).press('Enter')
  await page
    .locator('.cmd-approval')
    .filter({ hasText: 'Approve this plan?' })
    .getByRole('button', { name: /^Approve/ })
    .click({ timeout: 20_000 })
  const goal = page.locator('.react-flow__node-goal')
  await expect(goal).toContainText('It is done when', { timeout: 20_000 })
  const steps = page.locator('.react-flow__node-step')
  await expect(steps).toHaveCount(6)
  const ids = await steps.evaluateAll(all => all.map(el => el.getAttribute('data-id')!))
  const put = [{ id: 'all', title: 'All of it' }, ...ids.map(one => ({ id: one, in: 'all' }))]
  const made = await page.request.patch(`/api/conversations/${id}/canvas`, { headers: OWN, data: { put } })
  expect(made.ok(), await made.text()).toBe(true)
  const group = page.locator('.react-flow__node-drawnGroup')
  await expect(group).toBeVisible()
  const fits = async () => {
    await page.getByRole('button', { name: 'Fit View' }).click()
    await settled(page)
  }

  await group.click({ position: { x: 20, y: 12 } })
  await page.getByRole('button', { name: 'Fold', exact: true }).click()
  await expect(group).toContainText('6 folded')
  await expect(steps).toHaveCount(0)
  await fits()
  await expect.poll(() => overlapping(page), { timeout: 10_000 }).toEqual([])

  await group.click({ position: { x: 20, y: 12 } })
  await page.getByRole('button', { name: 'Fold', exact: true }).click()
  await expect(steps).toHaveCount(6)
  await fits()
  const [from, to] = [(await goal.boundingBox())!, (await group.boundingBox())!]
  const stood = await placed(page)
  await drag(page, goal, to.x + to.width / 2 - from.x - from.width / 2, to.y + 20 - from.y, async () => {
    // (Nothing jumps under the hand.)
    const now = await placed(page)
    for (const one of ['drawn:all', ...ids]) expect(now[one]).toEqual(stood[one])
  })
  await expect.poll(async () => (await placed(page))['drawn:all'].x).toBeGreaterThan(stood['drawn:all'].x)
  await fits()
  await expect.poll(() => overlapping(page, ids), { timeout: 10_000 }).toEqual([])

  // (The work waits for its next stage: ended here, it holds nothing of the next test's.)
  await page.getByRole('region', { name: 'Chat' }).getByRole('button', { name: 'Stop', exact: true }).click()
  await expect(page.locator('[data-run="cancelled"]')).toBeVisible()
})
