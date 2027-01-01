import { expect, test } from './fixtures'
import { contrasts, level, openFreshConversation, say, settled, shot } from './helpers'

// Slice 84c: findings go to the right role. The fake Reviewer ends its report with two findings, one for the
// Coder and one for the Tester; the Lead hands the Coder its one (findings_from). The Reviewer's node says
// what it found by role, a dashed line in the warn colour goes from it to the Coder with how many it carried,
// and the legend says what that line is. An agent that worked before and is sent back by a message has the same line.
// Nothing leaves the machine: the fake model answers.
test.use({ viewport: { width: 1440, height: 900 } })

for (const theme of ['light', 'dark'] as const) {
  test(`a review's findings are handed on to the role they name, and the canvas shows it (${theme})`, async ({
    page,
  }) => {
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await openFreshConversation(page)
    // The Coder is opened without asking, so that nothing in this turn waits for the user.
    await level(page, 'full_auto')

    await say(page, 'review and hand on the greeting', 'The Coder fixed what the review found.')
    const agents = page.locator('.react-flow__node-agent')
    const box = (name: string) =>
      agents.filter({ has: page.locator('.node-title', { hasText: new RegExp(`^${name}$`) }) })
    // Done, its state line says what it found, by role (each finding is in the side panel - the user's, 5 Nov).
    const found = box('Reviewer').locator('.node-line')
    await expect(found).toHaveText('Done · 2 findings, all open → Coder, Tester')
    await expect(found).toHaveAttribute('title', 'Done · 2 findings, all open → Coder, Tester')
    // (the Coder's report has no Findings section: its node says nothing of findings)
    await expect(box('Coder').locator('.node-line')).toHaveText('Done ✓')
    expect((await found.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])

    const line = page.locator('.react-flow__edge.edge-findings')
    await expect(line).toHaveCount(1)
    await expect(line.locator('.react-flow__edge-path')).toHaveAttribute(
      'style',
      /stroke: var\(--accent\).*stroke-dasharray: 8,? 3/,
    )
    // a short line from the Reviewer's box to the Coder's beside it, not round them
    await settled(page)
    const [from, to, path] = await Promise.all(
      [box('Reviewer'), box('Coder'), line.locator('.react-flow__edge-path')].map(l => l.boundingBox()),
    )
    expect(path!.x).toBeGreaterThanOrEqual(from!.x + from!.width - 2)
    expect(path!.x + path!.width).toBeLessThanOrEqual(to!.x + 2)
    const label = page.locator('.edge-arc')
    await expect(label).toHaveText('1 finding, open')
    // its label stands on the canvas's own background and reads at 4.5 or more
    const canvas = await page.locator('.react-flow').evaluate(element => getComputedStyle(element).backgroundColor)
    expect(await label.evaluate(element => getComputedStyle(element).backgroundColor)).toBe(canvas)
    expect((await label.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    // over the line, not on it (slice 84d)
    const words = await label.boundingBox()
    expect(words!.y + words!.height).toBeLessThanOrEqual(path!.y + 1)
    expect(words!.x + words!.width).toBeLessThan(to!.x - 2)
    // and the line is longer than its label is wide: seen, between boxes stood further apart
    expect(path!.width).toBeGreaterThan(words!.width)
    await settled(page)
    await shot(page, `84c-findings-${theme}`)

    await page.getByRole('button', { name: 'Canvas legend' }).click()
    const legend = page.getByRole('dialog', { name: 'Canvas legend' })
    const row = legend.getByRole('listitem').filter({ hasText: /^Findings handed on/ })
    await expect(row).toHaveCount(1)
    expect((await row.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
  })
}

test('sent back by a message: what the review found goes back to the Coder that was there before it', async ({
  page,
}) => {
  await openFreshConversation(page)
  await level(page, 'full_auto')
  await say(page, 'greet, and send back what is found', 'The Coder mended the greeting.')
  const box = (name: string) =>
    page
      .locator('.react-flow__node-agent')
      .filter({ has: page.locator('.node-title', { hasText: new RegExp(`^${name}$`) }) })
  const line = page.locator('.react-flow__edge.edge-findings')
  await expect(line).toHaveCount(1)
  await expect(page.locator('.edge-arc')).toHaveText('1 finding, open')
  await settled(page)
  const [from, to, path] = await Promise.all(
    [box('Reviewer'), box('Coder'), line.locator('.react-flow__edge-path')].map(l => l.boundingBox()),
  )
  await shot(page, '84c-sent-back')
  expect(from!.x).toBeGreaterThan(to!.x + to!.width)
  expect(path!.x).toBeGreaterThanOrEqual(to!.x + to!.width - 2)
  expect(path!.x + path!.width).toBeLessThanOrEqual(from!.x + 2)
})
