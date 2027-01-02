import { mkdirSync, rmSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { expect, type Page, test } from './fixtures'
import { contrasts, messageBox, openFreshConversation, say } from './helpers'
import { PROJECT_DIR } from './paths.mjs'

const FOLDER = path.join(PROJECT_DIR, 'trip-notes')
test.beforeEach(() => {
  mkdirSync(FOLDER, { recursive: true })
  writeFileSync(path.join(FOLDER, 'days.md'), '# The days\n\nMonday: the ferry.\n')
})
test.afterEach(() => {
  rmSync(FOLDER, { recursive: true, force: true })
  rmSync(path.join(PROJECT_DIR, 'diagram68.md'), { force: true })
})

const ferries = { id: 'ferries', text: '| Ferry | Price |\n|---|---|\n| Morning | 62 |\n| Night | 48 |', at: [0, 0] }
const towns = { id: 'towns', title: 'Towns on the way', at: [1400, 900], size: [420, 300] }
const first = { id: 'first', text: 'Two nights by the harbour.', in: 'towns' }
/** Its Canvas tool is called with `args`; with each of them in turn, in one answer, where they are more. */
const asks = (page: Page, args: object | object[], answer: RegExp) =>
  say(
    page,
    `canvas: ${[args]
      .flat()
      .map(one => JSON.stringify(one))
      .join('\n')}`,
    answer,
  )
const strip = (page: Page) => page.getByRole('region', { name: 'Shown to you' })
/** Whether a thing of the Canvas is wholly on the stage, beside the chat and clear of the strip. */
const inSight = async (page: Page, id: string) => {
  const [node, stage] = [page.locator(`.react-flow__node[data-id="drawn:${id}"]`), page.locator('.canvas-flow')]
  await expect
    .poll(async () => {
      const [a, b] = [await node.boundingBox(), await stage.boundingBox()]
      return (
        !!a && !!b && a.x >= b.x && a.y >= b.y && a.x + a.width <= b.x + b.width && a.y + a.height <= b.y + b.height
      )
    })
    .toBe(true)
}

test('a tour of two places and a file, with Back and Next, the keys and nothing after a reload', async ({ page }) => {
  await page.setViewportSize({ width: 1500, height: 900 })
  await openFreshConversation(page)
  await asks(
    page,
    {
      put: [ferries, towns, first],
      show: [
        { id: 'ferries', say: 'The night ferry is cheaper, and saves a hotel.' },
        { id: 'towns', say: 'These are the towns <b>on the way</b>.' },
        { id: 'file:trip-notes/days.md', say: 'And this is the plan, day by day.' },
      ],
    },
    /The user is taken there/,
  )
  await expect(strip(page)).toContainText('1 / 3')
  await expect(strip(page)).toContainText('The night ferry is cheaper')
  await expect(page.locator('.canvas-taken')).toHaveAttribute('data-id', 'drawn:ferries')
  await inSight(page, 'ferries')
  for (const colorScheme of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme })
    const pale = (await strip(page).evaluate(contrasts)).filter(one => one.ratio < 4.5)
    expect(pale, colorScheme).toEqual([])
  }
  await page.emulateMedia({ colorScheme: 'light' })

  await messageBox(page).focus()
  await page.keyboard.press('F6')
  await expect(strip(page).getByRole('button', { name: 'Next' })).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(strip(page)).toContainText('These are the towns <b>on the way</b>.')
  await expect(page.locator('.canvas-taken')).toHaveAttribute('data-id', 'drawn:towns')
  await inSight(page, 'towns')
  await page.keyboard.press('ArrowRight')
  await expect(strip(page)).toContainText('3 / 3')
  await expect(page.getByRole('tab', { name: /days\.md/ })).toHaveAttribute('aria-selected', 'true')
  await expect(page.locator('#files-window')).toContainText('Monday: the ferry.')
  // (Next goes no further: the focus is on Back.)
  await expect(strip(page).getByRole('button', { name: 'Back' })).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page.locator('#files-window')).toBeHidden()
  await inSight(page, 'towns')
  await page.keyboard.press('Escape')
  await expect(strip(page)).toHaveCount(0)
  await expect(messageBox(page)).toBeFocused()

  await page.reload()
  await expect(page.locator('.drawn-group')).toBeVisible()
  await expect(strip(page)).toHaveCount(0)
})

test('nobody is pulled from what they read: what is shown, or drawn out of sight, is one press away', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1500, height: 900 })
  await openFreshConversation(page)
  await asks(page, { put: [ferries] }, /Done; the user sees it/)
  await inSight(page, 'ferries')
  await expect(strip(page)).toHaveCount(0) // (it is in sight: nothing to say)

  // They read the project's files: nothing comes in front of those.
  const files = page.getByRole('tab', { name: 'Workspace' })
  await files.click()
  await asks(page, { put: [towns, first], show: [{ id: 'first', say: 'Start here.' }] }, /The user is taken there/)
  await expect(strip(page)).toContainText('To show you: Start here.')
  await expect(files).toHaveAttribute('aria-selected', 'true')
  await strip(page).getByRole('button', { name: 'Show me' }).click()
  await inSight(page, 'first')
  await strip(page).getByRole('button', { name: 'Close' }).click()

  await asks(page, { put: [{ id: 'late', text: 'Bring cash.', at: [-900, 2600] }] }, /Done; the user sees it/)
  await expect(strip(page)).toContainText('New on the Canvas, out of sight: Bring cash.')
  await strip(page).getByRole('button', { name: 'Show me' }).click()
  await inSight(page, 'late')
})

test('one place alone has its keys; what is shown later is gone to; a file opens to be read', async ({ page }) => {
  await page.setViewportSize({ width: 1500, height: 900 })
  await openFreshConversation(page)
  await asks(page, { put: [ferries, towns], show: [{ id: 'ferries', say: 'The ferries.' }] }, /The user is taken there/)
  await expect(strip(page)).toHaveText('The ferries.')
  await messageBox(page).focus()
  await page.keyboard.press('F6')
  await expect(strip(page).getByRole('button', { name: 'Close' })).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(strip(page)).toHaveCount(0)
  await expect(messageBox(page)).toBeFocused()

  // Twice in one answer: they are at the later one, and the first is behind Back. What is new in the file is a press away.
  await say(page, 'write the diagram note', /The note is written/)
  await page.getByRole('tab', { name: 'Canvas' }).click()
  await asks(
    page,
    [{ show: [{ id: 'towns', say: 'The towns.' }] }, { show: [{ id: 'file:diagram68.md', say: 'The note.' }] }],
    /The user is taken there/,
  )
  await expect(strip(page)).toContainText('2 / 2')
  await expect(strip(page)).toContainText('The note.')
  const files = page.locator('#files-window')
  await expect(files.getByRole('button', { name: 'Preview' })).toHaveAttribute('aria-pressed', 'true')
  await expect(files.getByRole('button', { name: 'Changes' })).toHaveAttribute('aria-pressed', 'false')

  // The strip closed, they are still where it took them: what they ask for next is gone to.
  await strip(page).getByRole('button', { name: 'Close' }).click()
  await asks(page, { show: [{ id: 'ferries', say: 'Back to the ferries.' }] }, /The user is taken there/)
  await expect(strip(page)).toHaveText('Back to the ferries.')
  await inSight(page, 'ferries')
})

test('on a phone: a line over the chat, and the place on the Canvas, in dark too', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'dark', reducedMotion: 'reduce' })
  await page.setViewportSize({ width: 375, height: 760 })
  await openFreshConversation(page)
  await asks(
    page,
    {
      put: [ferries, towns, first],
      show: [
        { id: 'ferries', say: 'The night ferry is cheaper, and saves a hotel.' },
        { id: 'file:trip-notes/days.md', say: 'The plan, day by day.' },
      ],
    },
    /The user is taken there/,
  )
  await expect(strip(page)).toContainText('To show you: The night ferry is cheaper, and saves a hotel. (and 1 more)')
  await strip(page).getByRole('button', { name: 'Show me' }).click()
  await inSight(page, 'ferries')
  await strip(page).getByRole('button', { name: 'Next' }).click()
  await expect(page.locator('#files-window')).toContainText('Monday: the ferry.')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(375)
})
