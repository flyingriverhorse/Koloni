import { expect, type Locator, type Page, test } from './fixtures'
import { contrasts, openFreshConversation } from './helpers'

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
/** A box with these words; what the page then asks the server to keep has come back. */
async function addBox(page: Page, text: string) {
  await page.getByRole('button', { name: 'Add a box' }).click()
  await words(page).fill(text)
  const kept = saved(page)
  await page.keyboard.press('Control+Enter')
  await kept
}
const saved = (page: Page) => page.waitForResponse(r => r.request().method() === 'PATCH' && r.url().endsWith('/canvas'))

test('boxes and an arrow drawn by hand go to the chat as one message, with the line typed', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  await openFreshConversation(page)
  for (const text of ['Head', 'Menu', 'Offers']) await addBox(page, text)
  await expect(page.locator('.react-flow__node-drawnText')).toHaveCount(3)

  await page.getByRole('button', { name: 'Fit View' }).click()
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
  // (What the model answers with: the drawing reached it.)
  await expect(
    page.getByRole('region', { name: 'Chat' }).getByText('I was given the drawing. Arrows: 2 to 3'),
  ).toBeVisible()
  await said.getByText('From the Canvas').click()
  await expect(said.locator('pre')).toContainText('1. box, at 0, 0,')
  await expect(said.locator('pre')).toContainText('Arrows: 2 to 3')
})

test('on a phone: a box, an arrow by two taps, and Do this fit the screen', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  await openFreshConversation(page)
  await page.setViewportSize({ width: 390, height: 844 })
  // (Pressed until it holds: the page turning to a phone's shows the chat first, at a moment of its own.)
  await expect(async () => {
    await page.getByRole('tab', { name: 'Canvas' }).click()
    await expect(page.getByRole('tab', { name: 'Chat' })).toHaveAttribute('aria-selected', 'false', { timeout: 500 })
    await expect(page.getByRole('button', { name: 'Add a box' })).toBeVisible({ timeout: 500 })
  }).toPass()
  for (const text of ['Morning', 'Noon']) await addBox(page, text)
  await page.getByRole('button', { name: 'Fit View' }).click()
  await thing(page, 'Morning').click()
  await page.getByRole('button', { name: 'Connect' }).click()
  await expect(page.getByRole('status').filter({ hasText: 'Pick the thing' })).toBeVisible()
  const kept = saved(page)
  await thing(page, 'Noon').click()
  await kept
  await expect(page.getByRole('group', { name: 'Arrow from Morning to Noon' })).toHaveCount(1)
  await page.locator('.drawn-bar').getByRole('button', { name: 'Do this' }).click()
  const form = page.getByRole('form', { name: 'Do this' })
  await expect(form).toContainText('2 boxes, 1 arrow')
  const [box, screen] = [(await form.boundingBox())!, page.viewportSize()!]
  expect(box.x).toBeGreaterThanOrEqual(0)
  expect(box.x + box.width).toBeLessThanOrEqual(screen.width)
})
