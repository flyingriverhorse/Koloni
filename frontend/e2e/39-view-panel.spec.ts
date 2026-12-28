// Slice 39 in the browser, on a tab beside the Canvas: what an agent writes to be seen - a page,
// opened from Workspace's list - comes up beside the chat, its script running in a frame that
// reaches neither the app nor the window it is in, and is drawn anew when the agent writes it
// again; a picture the agent shows comes up there too. Esc closes the window, back on its button;
// it expands over the canvas.
import { rmSync } from 'node:fs'
import path from 'node:path'
import { expect, test, type Locator, type Page } from './fixtures'
import { contrasts, middleTabs, openFreshConversation, settled, shot, viewChanges } from './helpers'
import { PROJECT_DIR } from './paths.mjs'

test.use({ viewport: { width: 1440, height: 900 } })
// (The pages a test writes are taken away after it, failed or not: the project is as the next test finds it.)
test.afterEach(() => {
  for (const name of ['view39.html', 'move39.html']) rmSync(path.join(PROJECT_DIR, name), { force: true })
})

const chatOf = (page: Page) => page.getByRole('region', { name: 'Chat' })
const panelOf = (page: Page) => page.getByRole('region', { name: 'Workspace' })
/** The Workspace's tab. */
const filesOf = (page: Page) => page.getByRole('tab', { name: /^Workspace/ })
const frameOf = (page: Page) => page.frameLocator('.view-panel iframe')

/** Every piece of text in it against what it stands on: 4.5 or more. */
async function check(root: Locator, least: number) {
  const pieces = await root.evaluate(contrasts)
  expect(pieces.length).toBeGreaterThanOrEqual(least)
  expect(pieces.filter(piece => piece.ratio < 4.5)).toEqual([])
}

/** A file an agent wrote, opened at its change once the answer is over (`viewChanges`: 0.2.1's k-yol-kartsiz, KOLONİ's
 * own write waits on no card - it runs at once, on the change record). */
async function openWritten(page: Page, name: string) {
  await viewChanges(page)
  await expect(middleTabs(page).getByRole('tab', { name })).toHaveAttribute('aria-selected', 'true')
}

test('a page an agent writes is drawn beside the chat, runs its script once asked to, reaches nothing, and is drawn anew when written again', async ({
  page,
}) => {
  test.setTimeout(90_000)
  // A page not there yet: kept by an earlier run of this test, the same write would change nothing.
  rmSync(path.join(PROJECT_DIR, 'view39.html'), { force: true })
  await openFreshConversation(page)
  const chat = chatOf(page)
  await page.getByLabel('Message', { exact: true }).fill('make a view page')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(chat.getByText('The page is written.')).toBeVisible({ timeout: 20_000 })
  await openWritten(page, 'view39.html')
  const panel = panelOf(page)
  await panel.getByRole('button', { name: 'Preview' }).click()
  const app = page.url()

  // Drawn, and nothing of it run: not until the user asks for it.
  const frame = frameOf(page)
  await expect(frame.locator('h1')).toHaveText('A page an agent wrote')
  await expect(panel.locator('iframe')).toHaveAttribute('sandbox', '')
  await expect(frame.locator('#said')).toHaveText('not run')
  await check(panel, 2)
  await panel.getByRole('button', { name: 'Run once' }).click()
  await expect(panel.getByRole('button', { name: 'Run once' })).toHaveCount(0)

  // Its script ran; it could neither fetch from the app, nor read its cookies, nor move the window it is in.
  await expect(frame.locator('#said')).toHaveText('ran: one')
  // What it names beside itself comes from beside it.
  await expect(frame.locator('#pic')).toHaveText('picture: came')
  await expect(frame.locator('#api')).toHaveText('fetch: blocked')
  await expect(frame.locator('#out')).toHaveText('outside: blocked')
  await expect(frame.locator('#cookie')).toHaveText('cookie: refused')
  await expect(frame.locator('#top')).toHaveText('top: refused')
  expect(page.url()).toBe(app)
  // The frame is the sandbox the server's policy says too: scripts, and an origin of its own.
  await expect(panel.locator('iframe')).toHaveAttribute('sandbox', 'allow-scripts')
  expect(await frame.locator('body').evaluate(() => window.origin)).toBe('null')

  // Expanded over the canvas, and back.
  await page.getByRole('button', { name: 'Full width' }).click()
  await page.getByRole('button', { name: 'Show the chat' }).click()
  await expect(page.getByRole('button', { name: 'Full width' })).toBeVisible()

  // Written again: the panel, still open, draws the new one.
  await page.getByLabel('Message', { exact: true }).fill('change the view page')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  // (run once, it runs again as written again: not asked a second time)
  await expect(frame.locator('#said')).toHaveText('ran: two', { timeout: 20_000 })
  expect(page.url()).toBe(app)
})

test('a picture an agent shows opens on its tab by itself, the focus left in the message box; Full width puts the chat away and Show the chat brings it back; Esc goes back to the Canvas; on a phone it has the whole width', async ({
  page,
}) => {
  test.setTimeout(60_000)
  await openFreshConversation(page)
  const chat = chatOf(page)
  await page.getByLabel('Message', { exact: true }).fill('show the chart')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(chat.getByText('There is the chart.')).toBeVisible({ timeout: 20_000 })
  const button = filesOf(page)
  const panel = panelOf(page)
  const picture = panel.getByRole('img', { name: 'chart39.png' })
  await expect(picture).toBeVisible({ timeout: 10_000 })
  await expect(panel.locator(':focus')).toHaveCount(0)
  expect(await picture.evaluate(img => (img as HTMLImageElement).naturalWidth)).toBe(240)
  await expect(panel).toContainText('the chart, as a picture')
  await expect(panel.locator('.viewer-head')).toContainText('chart39.png')
  await expect(panel.locator('.viewer-head')).toContainText('by Orchestrator')
  // (opened, it is seen)
  await expect(button).not.toHaveAccessibleName(/ new$/)

  // Over all of the canvas, beside the open chat's column.
  const [stage, box, chatBox] = await Promise.all(
    ['.stage', '.view-panel', '.chat'].map(async one => (await page.locator(one).boundingBox())!),
  )
  const right = (one: typeof box) => Math.round(one.x + one.width)
  expect(Math.round(box.x)).toBe(right(chatBox))
  expect(right(box)).toBe(right(stage))
  expect(Math.round(box.height)).toBe(Math.round(stage.height))

  await page.getByRole('button', { name: 'Full width' }).click()
  await expect.poll(async () => Math.round((await panel.boundingBox())!.width)).toBe(Math.round(stage.width))
  await page.getByRole('button', { name: 'Show the chat' }).click()
  await expect.poll(async () => Math.round((await panel.boundingBox())!.x)).toBe(right(chatBox))

  // Esc in it: the Canvas, the focus on its tab.
  const first = middleTabs(page).getByRole('tab').first()
  await panel.getByRole('button', { name: 'More' }).focus()
  await page.keyboard.press('Escape')
  await expect(panel).toBeHidden()
  await expect(first).toBeFocused()
  await expect(first).toHaveAttribute('aria-selected', 'true')
  await expect(chat.getByLabel('Message', { exact: true })).toBeVisible()

  // On a phone the file has the whole width, the chat a tab away.
  await page.setViewportSize({ width: 390, height: 800 })
  await middleTabs(page).getByRole('tab', { name: 'chart39.png' }).click()
  const [phone, whole] = [(await panel.boundingBox())!, (await page.locator('.stage').boundingBox())!]
  expect([Math.round(phone.x), Math.round(phone.width)]).toEqual([Math.round(whole.x), Math.round(whole.width)])
  await expect(chat).toBeHidden()
  await middleTabs(page).getByRole('tab', { name: 'Chat' }).click()
  await expect(chat.getByLabel('Message', { exact: true })).toBeVisible()
})

test('a page that goes elsewhere by itself once its script runs is taken off the panel, and the user told', async ({
  page,
}) => {
  test.setTimeout(60_000)
  rmSync(path.join(PROJECT_DIR, 'move39.html'), { force: true })
  await openFreshConversation(page)
  await page.getByLabel('Message', { exact: true }).fill('make a moving page')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(chatOf(page).getByText('The moving page is written.')).toBeVisible({ timeout: 20_000 })
  await openWritten(page, 'move39.html')
  const panel = panelOf(page)
  await panel.getByRole('button', { name: 'Preview' }).click()
  // Drawn without its script, it stays where it is.
  await expect(frameOf(page).locator('p')).toHaveText('Here a moment.')
  const app = page.url()
  await panel.getByRole('button', { name: 'Run once' }).click()
  await expect(panel.getByText('The page tried to go elsewhere; it was stopped.')).toBeVisible()
  await expect(panel.locator('iframe')).toHaveCount(0)
  expect(page.url()).toBe(app)
})

for (const theme of ['light', 'dark'] as const)
  test(`in the ${theme} theme every text of the view panel and its button stands out from what it is on (contrast 4.5 or more)`, async ({
    page,
  }) => {
    test.setTimeout(60_000)
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await openFreshConversation(page)
    const chat = chatOf(page)
    await page.getByLabel('Message', { exact: true }).fill('show the chart')
    await page.getByRole('button', { name: 'Send', exact: true }).click()
    await expect(chat.getByText('There is the chart.')).toBeVisible({ timeout: 20_000 })
    // (opened by itself on it)
    await expect(panelOf(page).getByRole('img', { name: 'chart39.png' })).toBeVisible({ timeout: 10_000 })
    // (the chat's: a file, with a number only when something is new)
    await check(filesOf(page), 0)
    await page.getByRole('button', { name: 'Full width' }).click()
    await middleTabs(page).getByRole('tab', { name: 'Canvas' }).click()
    await check(chat.getByRole('button', { name: /^Chat/ }), 3)
    await chat.getByRole('button', { name: /^Chat/ }).click()
    await middleTabs(page).getByRole('tab', { name: 'chart39.png' }).click()
    await check(panelOf(page), 2)
    // and with a page to be run: its ask to run it too
    rmSync(path.join(PROJECT_DIR, 'view39.html'), { force: true })
    await page.getByLabel('Message', { exact: true }).fill('make a view page')
    await page.getByRole('button', { name: 'Send', exact: true }).click()
    await expect(chat.getByText('The page is written.')).toBeVisible({ timeout: 20_000 })
    await openWritten(page, 'view39.html')
    await panelOf(page).getByRole('button', { name: 'Preview' }).click()
    await expect(panelOf(page).getByRole('button', { name: 'Run once' })).toBeVisible({ timeout: 20_000 })
    await check(panelOf(page).locator('.viewer-head'), 2)
    await check(panelOf(page).getByRole('group', { name: 'Run its script?' }), 4)
    await check(middleTabs(page), 4)
  })

// Taken on request (KOLONI_SHOTS=1), like slice 38's: runtime/shots/39-*.png.
for (const theme of ['light', 'dark'] as const)
  test(`shots: the view panel of slice 39, ${theme}`, async ({ page }) => {
    test.skip(!process.env.KOLONI_SHOTS, 'screenshots are taken with KOLONI_SHOTS=1')
    test.setTimeout(90_000)
    const snap = (name: string) => shot(page, `39-${name}-${theme}`)
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await openFreshConversation(page)
    const chat = chatOf(page)
    {
      rmSync(path.join(PROJECT_DIR, 'view39.html'), { force: true })
      await page.getByLabel('Message', { exact: true }).fill('make a view page')
      await page.getByRole('button', { name: 'Send', exact: true }).click()
      await expect(chat.getByText('The page is written.')).toBeVisible({ timeout: 20_000 })
      await openWritten(page, 'view39.html')
      await settled(page)
      await snap('diff')
      await panelOf(page).getByRole('button', { name: 'Preview' }).click()
      await expect(frameOf(page).locator('#said')).toHaveText('not run')
      await settled(page)
      await snap('page-not-run')
      await panelOf(page).getByRole('button', { name: 'Run once' }).click()
      await expect(frameOf(page).locator('#api')).toHaveText('fetch: blocked')
      await snap('page')
      await page.getByRole('button', { name: 'Full width' }).click()
      await snap('page-wide')
      await page.getByRole('button', { name: 'Show the chat' }).click()
      await page.getByLabel('Message', { exact: true }).fill('show the chart')
      await page.getByRole('button', { name: 'Send', exact: true }).click()
      await expect(chat.getByText('There is the chart.')).toBeVisible({ timeout: 20_000 })
      await filesOf(page).click()
      await panelOf(page)
        .getByRole('treeitem', { name: /^chart39\.png/ })
        .click()
      await expect(panelOf(page).getByRole('img', { name: 'chart39.png' })).toBeVisible()
      await settled(page)
      await snap('picture')
    }
  })
