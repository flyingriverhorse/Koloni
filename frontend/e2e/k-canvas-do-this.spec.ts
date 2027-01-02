import { expect, type Locator, type Page, test } from './fixtures'
import { contrasts, openFreshConversation, settled } from './helpers'

const words = (page: Page) => page.getByRole('textbox', { name: 'Note' })
const thing = (page: Page, text: string) => page.locator('.react-flow__node-drawnText').filter({ hasText: text })
const middle = async (at: Locator) => {
  const box = (await at.boundingBox())!
  return { x: box.x + box.width / 2, y: box.y + box.height / 2 }
}
async function drag(page: Page, from: { x: number; y: number }, to: { x: number; y: number }) {
  await page.mouse.move(from.x, from.y)
  await page.mouse.down()
  await page.mouse.move((from.x + to.x) / 2, (from.y + to.y) / 2, { steps: 4 })
  await page.mouse.move(to.x, to.y, { steps: 4 })
  await page.mouse.up()
}
/** Among the canvas's own buttons: an empty Canvas has one more in its middle. */
const add = (page: Page) => page.locator('.react-flow__controls').getByRole('button', { name: 'Add a box' })
/** A box with these words; what the page then asks the server to keep has come back. */
async function addBox(page: Page, text: string, button = add(page)) {
  await button.click()
  // (It opens in sight, nothing over it.)
  const field = await middle(words(page))
  expect(await page.evaluate(({ x, y }) => document.elementFromPoint(x, y)?.className, field)).toContain('drawn-edit')
  await words(page).fill(text)
  const kept = saved(page)
  await page.keyboard.press('Control+Enter')
  await kept
}
const saved = (page: Page) => page.waitForResponse(r => r.request().method() === 'PATCH' && r.url().endsWith('/canvas'))

/** Five boxes, the first from the middle of the empty Canvas: the view never moves, and each is seen whole. */
async function addFive(page: Page) {
  const view = page.locator('.react-flow__viewport')
  const was = await view.getAttribute('style')
  for (const [i, text] of ['Head', 'Menu', 'Offers', 'Photo', 'Foot'].entries()) {
    await addBox(
      page,
      text,
      i === 0 ? page.locator('.canvas-empty').getByRole('button', { name: 'Add a box' }) : undefined,
    )
    expect(await view.getAttribute('style'), text).toBe(was)
  }
  const rects = (of: string) =>
    page.locator(of).evaluateAll(all => all.map(el => el.getBoundingClientRect().toJSON() as DOMRect))
  const over = (a: DOMRect, b: DOMRect) =>
    a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom && a.width > 0 && b.width > 0
  const [boxes, [stage]] = [await rects('.react-flow__node-drawnText'), await rects('.canvas-flow')]
  const covers = await rects('.chat:visible, .react-flow__controls, .drawn-row')
  expect(boxes).toHaveLength(5)
  for (const box of boxes) {
    expect(box.left >= stage.left && box.top >= stage.top).toBe(true)
    expect(box.right <= stage.right && box.bottom <= stage.bottom).toBe(true)
    expect(covers.filter(one => over(one, box))).toEqual([])
  }
  return boxes.flatMap((a, i) => boxes.slice(i + 1).filter(b => over(a, b))).length
}

test('boxes come where the user looks, beside each other, and the view does not move', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  await openFreshConversation(page)
  expect(await addFive(page)).toBe(0)
})

test('boxes and an arrow drawn by hand go to the chat as one message, with the line typed', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  await openFreshConversation(page)
  for (const text of ['Head', 'Menu', 'Offers']) await addBox(page, text)
  await expect(page.locator('.react-flow__node-drawnText')).toHaveCount(3)

  await page.getByRole('button', { name: 'Fit View' }).click()
  await settled(page)
  // Sized by its corner, and an arrow from a side of one to anywhere on another.
  await thing(page, 'Head').click()
  const before = (await thing(page, 'Head').boundingBox())!
  const corner = await middle(page.locator('.drawn-corner'))
  let kept = saved(page)
  await drag(page, corner, { x: corner.x - 20, y: corner.y + 60 })
  await kept
  expect((await thing(page, 'Head').boundingBox())!.height).toBeGreaterThan(before.height + 20)
  await thing(page, 'Menu').hover()
  kept = saved(page)
  await drag(
    page,
    await middle(thing(page, 'Menu').locator('.drawn-out.react-flow__handle-bottom')),
    await middle(thing(page, 'Offers')),
  )
  await kept
  await expect(page.getByRole('group', { name: 'Arrow from Menu to Offers' })).toHaveCount(1)

  // (Beside the chat, which lies over the canvas's left.)
  await page.locator('.react-flow__pane').click({ position: { x: 900, y: 600 } })
  await page.locator('.drawn-bar').getByRole('button', { name: 'Do this' }).click()
  const form = page.getByRole('form', { name: 'Do this' })
  await expect(form).toContainText('3 boxes, 1 arrow')
  for (const theme of ['light', 'dark']) {
    if (theme === 'dark') await page.getByRole('button', { name: 'Theme: switch to dark' }).click()
    const pale = (await form.evaluate(contrasts)).filter(one => one.ratio < 4.5)
    expect(pale, theme).toEqual([])
  }
  await form.getByRole('textbox').fill('As a page for the shop')
  await page.keyboard.press('Enter')
  await expect(form).toHaveCount(0)
  const said = page.getByRole('region', { name: 'Chat' }).locator('.msg-user')
  await expect(said).toContainText('Make this from my drawing: 3 boxes, 1 arrow.')
  await expect(said).toContainText('As a page for the shop')
  // (What the model answers with: the drawing reached it. Which box is which goes by where each came to stand.)
  await expect(
    page.getByRole('region', { name: 'Chat' }).getByText(/I was given the drawing\. Arrows: [1-3] to [1-3]/),
  ).toBeVisible()
  await said.getByText('From the Canvas').click()
  await expect(said.locator('pre')).toContainText('1. box, at 0, 0,')
  await expect(said.locator('pre')).toContainText(/Arrows: [1-3] to [1-3]/)
})

test('on a phone: a box, an arrow by two taps, and Do this fit the screen', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  await openFreshConversation(page)
  await page.setViewportSize({ width: 390, height: 844 })
  // (Pressed until it holds: the page turning to a phone's shows the chat first, at a moment of its own.)
  await expect(async () => {
    await page.getByRole('tab', { name: 'Canvas' }).click()
    await expect(page.getByRole('tab', { name: 'Chat' })).toHaveAttribute('aria-selected', 'false', { timeout: 500 })
    await expect(add(page)).toBeVisible({ timeout: 500 })
  }).toPass()
  await addFive(page)
  await page.getByRole('button', { name: 'Fit View' }).click()
  await settled(page)
  await thing(page, 'Head').click()
  await page.getByRole('button', { name: 'Connect' }).click()
  await expect(page.getByRole('status').filter({ hasText: 'Pick the thing' })).toBeVisible()
  const kept = saved(page)
  await thing(page, 'Menu').click()
  await kept
  await expect(page.getByRole('group', { name: 'Arrow from Head to Menu' })).toHaveCount(1)
  await page.locator('.drawn-bar').getByRole('button', { name: 'Do this' }).click()
  const form = page.getByRole('form', { name: 'Do this' })
  await expect(form).toContainText('5 boxes, 1 arrow')
  const [box, screen] = [(await form.boundingBox())!, page.viewportSize()!]
  expect(box.x).toBeGreaterThanOrEqual(0)
  expect(box.x + box.width).toBeLessThanOrEqual(screen.width)
})
