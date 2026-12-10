import { expect, type Locator, test } from './fixtures'
import { putAppBack, settled, shot, underCards } from './helpers'
import { judgedTurn } from './judge-turn'

// (The app's settings outlive the spec - 0.1.11: what it changed is put back for the specs after it.)
test.afterAll(async ({ request }) => putAppBack(request))

// The Judge on the canvas (0.1.12): two candidates no number separates, the Judge asked twice at Full auto, its pick going
// on with no card - a Judge node under the two in the recipe's frame, a line from each into it, and the Checks line from
// the picked one alone (before: from every candidate that changed files).
test('the Judge on the canvas: under the candidates it read, their lines into it, the picked one alone into Checks', async ({
  page,
  request,
}) => {
  test.setTimeout(120_000)
  await page.setViewportSize({ width: 1440, height: 900 })
  const putBack = await judgedTurn(page, request)
  try {
    const judge = page.locator('.react-flow__node-judge')
    await expect(judge).toHaveCount(1)
    await expect(judge).toContainText('Local · fake-qwen')
    await expect(judge).toContainText('Coder 2: 90 · 90')
    await expect(judge).toContainText('Coder: 60 · 60')
    await expect(judge).toContainText('two readings')
    const checks = page.locator('.react-flow__node-checks')
    await expect(checks).toContainText('✓ check.py', { timeout: 30_000 })
    await settled(page)
    const card = (name: string) =>
      page
        .locator('.react-flow__node-agent')
        .filter({ has: page.locator('.node-title, .node-chip-name', { hasText: new RegExp(`^${name}$`) }) })
    const idOf = async (one: Locator) => (await one.getAttribute('data-id'))!
    const [box, read] = [await idOf(checks), await idOf(judge)]
    const into = (id: string) => page.locator(`.react-flow__edge[data-testid$=">${id}"]`)
    for (const name of ['Coder', 'Coder 2'])
      await expect(page.getByTestId(`rf__edge-${await idOf(card(name))}>${read}`), name).toHaveCount(1)
    await expect(into(read)).toHaveCount(2)
    await expect(page.getByTestId(`rf__edge-${await idOf(card('Coder 2'))}>${box}`)).toHaveCount(1)
    await expect(into(box)).toHaveCount(1)
    await expect(card('Coder 2')).toContainText("picked by KOLONİ, on the Judge's word")
    await expect(card('Coder')).not.toContainText('picked')
    // In the frame, under the two; no line behind a card.
    const frame = (await page.locator('.react-flow__node-team').boundingBox())!
    const [at, low] = [(await judge.boundingBox())!, (await card('Coder 2').boundingBox())!]
    expect(at.y).toBeGreaterThan(low.y)
    expect(at.x >= frame.x && at.y + at.height <= frame.y + frame.height).toBe(true)
    expect(await underCards(page)).toEqual([])
    await shot(page, 'k-judge-tuval')
    // (It has no panel of its own: clicked, no other node's opens for it.)
    await judge.locator('.node-head').click()
    await expect(page.getByRole('complementary', { name: 'Inspector' })).toHaveCount(0)
  } finally {
    await putBack()
  }
})
