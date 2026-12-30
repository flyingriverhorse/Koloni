import { mkdirSync, rmSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { expect, type Page, test } from './fixtures'
import { OWN, contrasts, dropKnowledge, e2eProject, openFreshConversation, shot } from './helpers'
import { PROJECT_DIR } from './paths.mjs'

// Memory › Sources: one box that adds a source and learns it, a comb with a cell for each, and
// beside it what the chosen one holds. What a spec makes it takes away.
const DOCS = path.join(PROJECT_DIR, 'docs-bilgi')
const KEPT = path.join(PROJECT_DIR, '.koloni', 'knowledge', 'prices-md')

test.afterEach(async ({ request }) => {
  await dropKnowledge(request, 'prices.md')
  await dropKnowledge(request, 'Fees')
  await dropKnowledge(request, 'MLflow')
  await dropKnowledge(request, 'KOLONİ guide')
  rmSync(DOCS, { recursive: true, force: true })
  rmSync(KEPT, { recursive: true, force: true })
})

const lowContrast = async (page: Page, where: string) =>
  (await page.locator(where).evaluate(contrasts)).filter(piece => piece.ratio < 4.5)
const comb = (page: Page) => page.getByRole('group', { name: 'What KOLONİ has learned' })

/** A source that is not learned yet. */
async function addSource(page: Page, topic: string) {
  const data = { topic, sources: ['docs/'], learn_with: null }
  const pid = await e2eProject(page)
  expect((await page.request.post(`/api/projects/${pid}/knowledge`, { headers: OWN, data })).ok()).toBe(true)
}

async function openSources(page: Page) {
  await openFreshConversation(page)
  await page.getByRole('button', { name: 'Memory', exact: true }).click()
  await page.getByRole('tab', { name: /^Sources/ }).click()
}

for (const theme of ['light', 'dark'] as const) {
  test(`a file written into the box is learned, and its guide and its page are read beside the comb (${theme})`, async ({
    page,
  }) => {
    test.setTimeout(60_000)
    mkdirSync(DOCS, { recursive: true })
    writeFileSync(path.join(DOCS, 'prices.md'), '# Prices\n\nA bee costs 5 cents. Honey is <b>free</b>.\n')
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await page.setViewportSize({ width: 1440, height: 900 })
    await addSource(page, 'MLflow')
    await openSources(page)
    const cells = comb(page)
    await cells.getByRole('button', { name: 'MLflow, not learned' }).click()
    await expect(page.getByRole('article', { name: 'MLflow' })).toContainText('Not learned yet.')
    expect(await lowContrast(page, '.knowledge-page')).toEqual([])

    await page.getByLabel('What should KOLONİ learn?').fill('docs-bilgi/prices.md')
    await expect(page.getByText('A file or folder of this project')).toBeVisible()
    await page.getByRole('button', { name: 'Learn', exact: true }).first().click()
    // Its cell is there, chosen, and says when it is learned; the panel is its own.
    const cell = cells.getByRole('button', { name: 'prices.md, 1 page, learned' })
    await expect(cell).toHaveAttribute('aria-pressed', 'true', { timeout: 15_000 })
    const panel = page.getByRole('article', { name: 'prices.md' })
    await expect(panel).toContainText('1 page, learned today with')
    await panel.getByRole('button', { name: 'Pitfalls' }).click()
    await expect(panel).toContainText('Amounts are in cents')
    await panel.getByRole('tab', { name: 'Pages 1' }).click()
    await panel.getByRole('button', { name: /^Prices/ }).click()
    // (The page's own words, shown as text: nothing in them is drawn.)
    await expect(panel).toContainText('Honey is <b>free</b>.')
    await panel.getByLabel('Find a word in them').fill('elephant')
    await expect(panel).toContainText('None of them has it')
    await panel.getByLabel('Find a word in them').fill('bee')
    await panel.getByRole('button', { name: /^Prices/ }).click()
    await expect(panel.locator('mark')).toHaveText('bee')
    await shot(page, `k-bilgi-page-${theme}`)
    expect(await lowContrast(page, '.source-panel')).toEqual([])
    // This project's, not every project's.
    const pid = await e2eProject(page)
    const listed = (await (await page.request.get(`/api/projects/${pid}/knowledge`, { headers: OWN })).json()) as {
      project_id: string | null
      knowledge: { topic: string }
    }[]
    expect(listed.find(one => one.knowledge.topic === 'prices.md')?.project_id).toBe(pid)

    await panel.getByRole('button', { name: 'Remove' }).click()
    await page.getByRole('alertdialog').getByRole('button', { name: 'Remove' }).click()
    await expect(cell).toHaveCount(0)
  })
}

test('the comb is pulled and zoomed with the mouse; the page stands still where there is room, and only the panel scrolls', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  await addSource(page, 'Fees')
  await addSource(page, 'MLflow')
  await openSources(page)
  const cells = comb(page)
  const mlflow = cells.getByRole('button', { name: /^MLflow/ })
  const fees = cells.getByRole('button', { name: /^Fees/ })
  await fees.click()
  // By keyboard the arrows go from cell to cell, a ring round the one with the focus, chosen or not; one Tab leaves.
  await expect(fees.locator('.source-focus')).toBeHidden()
  await page.keyboard.press('ArrowUp')
  await expect(cells.locator('.source-focus').filter({ visible: true })).toHaveCount(1)
  await expect(fees.locator('.source-focus')).toBeHidden()
  await page.keyboard.press('ArrowDown')
  await expect(fees.locator('.source-focus')).toBeVisible()
  await page.keyboard.press('Tab')
  await expect(page.getByRole('button', { name: 'Closer' })).toBeFocused()
  // (Its middle: under the pointer a cell is drawn a little larger.)
  const middle = async () => {
    const { x, y, width, height } = (await mlflow.boundingBox())!
    return { x: x + width / 2, y: y + height / 2, width }
  }
  const before = await middle()
  await page.mouse.move(before.x, before.y)
  await page.mouse.down()
  await page.mouse.move(before.x + 40, before.y + 50, { steps: 4 })
  await page.mouse.up()
  const pulled = await middle()
  expect(Math.abs(pulled.x - before.x - 40)).toBeLessThan(2)
  expect(Math.abs(pulled.y - before.y - 50)).toBeLessThan(2)
  await expect(fees).toHaveAttribute('aria-pressed', 'true') // (the pull chose none)
  await page.mouse.wheel(0, -200)
  await expect.poll(async () => (await middle()).width).toBeGreaterThan(pulled.width * 1.1)
  const stands = () =>
    page.locator('.memory-page').evaluate(it => {
      const part = it.querySelector('.knowledge-page')!.parentElement!
      return [it.scrollHeight - it.clientHeight, part.scrollHeight - part.clientHeight].every(over => over <= 0)
    })
  expect(await stands()).toBe(true)
  // (Also where the source says more than the window holds.)
  const long = page.locator('.source-panel')
  await long.evaluate(it => it.append(Object.assign(document.createElement('div'), { style: 'height: 3000px' })))
  expect(await long.evaluate(it => it.scrollHeight > it.clientHeight + 2000)).toBe(true)
  expect(await stands()).toBe(true)
  // (Side by side, half and half.)
  const [left, right] = [
    (await page.locator('.source-desk').boundingBox())!,
    (await page.locator('.source-panel').boundingBox())!,
  ]
  expect(Math.abs(left.width - right.width)).toBeLessThan(2)
  expect(left.y).toBe(right.y)
  // A low window with the box's settings open: the comb and the panel keep a height to be used in.
  await page.setViewportSize({ width: 1024, height: 610 })
  await page.getByLabel('What should KOLONİ learn?').fill('github.com/pallets/click')
  await page.locator('.learn-box').getByRole('button', { name: 'Settings' }).click()
  await expect(page.getByLabel('Code files at most')).toBeVisible()
  expect((await page.locator('.source-panel').boundingBox())!.height).toBeGreaterThanOrEqual(240)
  await page.getByLabel('What should KOLONİ learn?').fill('')
  // Narrower: one below the other, nothing cut off sideways.
  for (const width of [800, 390]) {
    await page.setViewportSize({ width, height: 800 })
    // (Zoomed in above: as high as its cells need.)
    await expect.poll(async () => (await page.locator('.source-desk').boundingBox())!.height).toBeGreaterThan(360)
    const [comb_, panel] = [
      (await page.locator('.source-desk').boundingBox())!,
      (await page.locator('.source-panel').boundingBox())!,
    ]
    expect(panel.y).toBeGreaterThan(comb_.y + comb_.height)
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0)
    expect(await page.locator('.memory-page').evaluate(it => it.scrollWidth - it.clientWidth)).toBeLessThanOrEqual(0)
    // The wheel over the comb is the page's here.
    await page.mouse.move(comb_.x + 40, comb_.y + 40)
    await page.mouse.wheel(0, 150)
    await expect.poll(() => page.locator('.memory-page').evaluate(it => it.scrollTop)).toBeGreaterThan(0)
    await page.locator('.memory-page').evaluate(it => it.scrollTo(0, 0))
  }
})

test('on a phone the page’s own scroll shows every cell, however near the comb is', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  const pid = await e2eProject(page)
  const topics = Array.from({ length: 20 }, (_, at) => `Phone ${at + 1}`)
  try {
    for (const topic of topics) {
      const data = { topic, sources: ['docs/'], learn_with: null }
      expect((await page.request.post(`/api/projects/${pid}/knowledge`, { headers: OWN, data })).ok()).toBe(true)
    }
    await openSources(page)
    const cells = comb(page).getByRole('button')
    await expect(cells).toHaveCount(topics.length)
    const cut = (sides: string[]) =>
      comb(page).evaluate((pile, of) => {
        const box = pile.getBoundingClientRect()
        return [...pile.querySelectorAll('.source-cell')].filter(cell => {
          const at = cell.getBoundingClientRect()
          return of.some(side =>
            side === 'x' ? at.left < box.left || at.right > box.right : at.top < box.top || at.bottom > box.bottom,
          )
        }).length
      }, sides)
    await expect.poll(() => cut(['x', 'y'])).toBe(0)
    // Nearer, more of them lies sideways, and is pulled in; none lies over or under the comb. The button stays under the
    // finger, though the comb grows.
    const closer = page.getByRole('button', { name: 'Closer' })
    const before = await closer.boundingBox()
    await closer.click()
    await expect.poll(() => cut(['x'])).toBeGreaterThan(0)
    await expect.poll(() => cut(['y'])).toBe(0)
    expect(await closer.boundingBox()).toEqual(before)
    // Nothing lies on a cell: + and − have their own strip.
    const [zoom, pile] = [(await page.locator('.source-zoom').boundingBox())!, (await comb(page).boundingBox())!]
    expect(zoom.y + zoom.height).toBeLessThanOrEqual(pile.y)
  } finally {
    for (const topic of topics) await dropKnowledge(page.request, topic)
  }
})

test('nothing of Memory makes the window itself scroll, a low one neither', async ({ page }) => {
  await openSources(page)
  await shot(page, 'k-bilgi-nothing-learned')
  for (const name of [/^Sources/, 'Your rules']) {
    await page.getByRole('tab', { name }).click()
    for (const size of [
      { width: 1280, height: 590 },
      { width: 640, height: 360 },
    ]) {
      await page.setViewportSize(size)
      await expect
        .poll(() => page.evaluate(() => document.documentElement.scrollHeight - window.innerHeight))
        .toBeLessThanOrEqual(0)
    }
  }
})

// KOLONİ's own guide: one press adds it - its source names only KOLONİ's docs/ - and nothing is learned until Learn.
test('KOLONİ’s own guide is added from the page’s menu, not learned, and offered no more', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 })
  await openSources(page)
  await page.getByRole('button', { name: 'More', exact: true }).click()
  await page.getByRole('menuitem', { name: 'Add KOLONİ’s own guide' }).click()
  await expect(comb(page).getByRole('button', { name: 'KOLONİ guide, not learned' })).toHaveAttribute(
    'aria-pressed',
    'true',
  )
  await expect(page.getByRole('article', { name: 'KOLONİ guide' }).getByRole('button', { name: 'Learn' })).toBeEnabled()
  await page.getByRole('button', { name: 'More', exact: true }).click()
  await expect(page.getByRole('menuitem', { name: 'Add KOLONİ’s own guide' })).toHaveCount(0)
  const pid = await e2eProject(page)
  const listed = (await (await page.request.get(`/api/projects/${pid}/knowledge`)).json()) as {
    knowledge: { topic: string; sources: string[] }
    state: { learning: boolean; learned: unknown }
  }[]
  const kept = listed.find(one => one.knowledge.topic === 'KOLONİ guide')!
  expect(kept.knowledge.sources).toEqual(['koloni-guide:'])
  expect(kept.state.learning).toBe(false)
  expect(kept.state.learned).toBeNull()
})
