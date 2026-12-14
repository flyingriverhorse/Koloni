import { expect, test } from './fixtures'
import { putAppBack, settled, shot, underCards } from './helpers'
import { lookedTurn } from './look-turn'

// (The app's settings outlive the spec - 0.1.11: what it changed is put back for the specs after it.)
test.afterAll(async ({ request }) => putAppBack(request))

// The look before a pick on the canvas (0.1.12, the owner's of 10 Dec): KOLONİ's Reviewer looked at the provisional first
// in its own copy - drawn as a node in the recipe's frame under that candidate, a line from it; before, the Reviewer was a
// loose card under the frame, its dashed lines running to the frame's edge.
test('the look before a pick: a node in the frame under the candidate looked at, no loose Reviewer card', async ({
  page,
  request,
}) => {
  test.setTimeout(150_000)
  await page.setViewportSize({ width: 1440, height: 900 })
  const putBack = await lookedTurn(page, request)
  try {
    const look = page.locator('.react-flow__node-look')
    await expect(look).toHaveCount(1)
    await expect(look).toContainText('Review before the pick')
    await expect(look.locator('.node-line')).toHaveText('Coder 2 - MERGE')
    // (The turn's last thing drawn: KOLONİ's Checks node of the pick, after the Orchestrator.)
    await expect(page.locator('.react-flow__node-checks')).toContainText("KOLONİ's pick", { timeout: 30_000 })
    await settled(page)
    const card = (name: string) =>
      page
        .locator('.react-flow__node-agent')
        .filter({ has: page.locator('.node-title, .node-chip-name', { hasText: new RegExp(`^${name}$`) }) })
    // No Reviewer of its own on the canvas: it is in the node.
    await expect(card('Reviewer')).toHaveCount(0)
    await expect(card('Reviewer 2')).toHaveCount(0)
    // In the frame, under Coder 2, a line from it.
    const frame = (await page.locator('.react-flow__node-team').boundingBox())!
    const [at, coder] = [(await look.boundingBox())!, (await card('Coder 2').boundingBox())!]
    expect(at.y).toBeGreaterThan(coder.y)
    expect(at.x >= frame.x && at.y + at.height <= frame.y + frame.height).toBe(true)
    const [from, into] = [await card('Coder 2').getAttribute('data-id'), await look.getAttribute('data-id')]
    await expect(page.getByTestId(`rf__edge-${from}>${into}`)).toHaveCount(1)
    expect(await underCards(page)).toEqual([])
    await shot(page, 'k-bakis-tuval')
    // Its Reviewer, clicked: its window, as a reviewer in the Checks box.
    await look.getByRole('button', { name: "Open Reviewer's window" }).click()
    await expect(page.locator('.agent-window')).toContainText('Reviewer')
  } finally {
    await putBack()
  }
})
