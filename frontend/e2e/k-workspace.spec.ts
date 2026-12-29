// The Workspace beside the Canvas (0.2.4): a file from Source control's small window on a tab of its own, its changes
// walked, its lines picked and asked about; the list with Find a file and Changed; all that changed with no file open;
// a folder without git, a phone’s width and an attached picture put into the project.
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { expect, test, type Page } from './fixtures'
import { OWN, contrasts, middleTabs, openFreshConversation, repoProject } from './helpers'

test.use({ viewport: { width: 1440, height: 900 } })

// A PNG of one pixel.
const PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==',
  'base64',
)

const spaceOf = (page: Page) => page.getByRole('region', { name: 'Workspace' })
const tab = (page: Page, name: string | RegExp) => middleTabs(page).getByRole('tab', { name })
const fits = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)

const STEP = (n: number) => `def step_${n}(basket):\n    total = basket.sum + ${n}\n    return total\n\n\n`
const BEFORE = Array.from({ length: 12 }, (_, n) => STEP(n)).join('')
/** One line replaced near the top, one taken out in the middle, two put in near the end. */
const AFTER = BEFORE.replace('def step_1(basket)', 'def step_1(basket, rate)')
  .replace('basket.sum + 6\n    return total', 'basket.sum + 6')
  .replace('def step_11(', '# the last one\nLAST = 11\ndef step_11(')

/** A git project with a file changed, one new in a folder and one deleted; opened on a fresh chat. */
async function aChangedShop(page: Page) {
  const root = repoProject('workspace', { 'steps.py': BEFORE, 'gone.py': 'old = 1\n', 'README.md': '# Shop\n' })
  writeFileSync(path.join(root, 'steps.py'), AFTER)
  mkdirSync(path.join(root, 'pay'))
  writeFileSync(path.join(root, 'pay', 'rates.py'), 'RATE = 2\n')
  rmSync(path.join(root, 'gone.py'))
  return { root, id: await openFreshConversation(page, { root }) }
}

test('a file from the small window opens on its tab at what changed; its changes are walked, the lines taken out shown, three picked by their numbers and asked about; × goes back', async ({
  page,
}) => {
  await aChangedShop(page)
  const opener = page.getByRole('button', { name: /^Changes: Source Control/ })
  await opener.click()
  const small = page.getByRole('complementary', { name: 'Source control' })
  await small.getByRole('button', { name: 'steps.py', exact: true }).click()
  await expect(tab(page, 'steps.py')).toHaveAttribute('aria-selected', 'true')
  const space = spaceOf(page)
  await expect(space.getByRole('button', { name: 'Changes', exact: true })).toHaveAttribute('aria-pressed', 'true')
  await expect(space.getByText('changed, 3 added, 2 removed')).toBeVisible()

  await space.getByRole('button', { name: 'The next change' }).click()
  await expect(space.getByText('1 of 3 changes')).toBeVisible()
  await space.getByRole('button', { name: 'The next change' }).click()
  await expect(space.getByText('2 of 3 changes')).toBeVisible()
  await expect(space.locator('.diff-del', { hasText: 'return total' })).toBeInViewport()

  await space.getByRole('button', { name: 'File', exact: true }).click()
  const taken = space.getByRole('button', { name: /^1 line removed here/ })
  await taken.click()
  await expect(space.locator('.diff-del', { hasText: 'return total' })).toBeVisible()

  const number = (line: number) => space.locator(`[data-line="${line}"] .diff-no`)
  await number(6).scrollIntoViewIfNeeded()
  await number(6).hover()
  await page.mouse.down()
  await number(8).hover()
  await page.mouse.up()
  await space.getByRole('button', { name: 'Ask about these lines' }).click()
  const box = page.getByLabel('Message', { exact: true })
  await expect(box).toBeFocused()
  await expect(box).toHaveValue(/^steps\.py:6–8 on main:\n```\ndef step_1\(basket, rate\):\n[^`]*return total\n```\n/)

  await tab(page, 'steps.py').hover()
  await tab(page, 'steps.py').locator('.view-tab-close').click()
  await expect(tab(page, 'steps.py')).toHaveCount(0)
  await box.fill('')
})

test('with no file open all that changed stands under each other; the list finds a file by its name and lists what changed; a line’s number opens the file there', async ({
  page,
}) => {
  await aChangedShop(page)
  await tab(page, /^Workspace/).click()
  const space = spaceOf(page)
  await expect(space.getByRole('heading', { name: 'What changed' })).toBeVisible()
  await expect(space.getByText('3 files, 4 lines added, 3 removed, since the last commit')).toBeVisible()
  await expect(space.getByRole('treeitem', { name: /^steps\.py changed/ })).toBeVisible()
  // (its folder is shut: dotted)
  await expect(space.getByRole('treeitem', { name: 'pay changed' })).toHaveAttribute('aria-expanded', 'false')

  await space.getByRole('button', { name: 'Changed 3' }).click()
  const changed = space.getByRole('tree', { name: 'Changed' })
  await expect(changed.getByRole('treeitem', { name: /^gone\.py deleted/ })).toBeVisible()
  await expect(changed.getByRole('treeitem', { name: /^rates\.py in pay new/ })).toBeVisible()

  const find = space.getByRole('searchbox', { name: 'Find a file' })
  await find.fill('RATE')
  await expect(space.getByRole('tree', { name: 'Found' }).getByRole('treeitem')).toHaveText([/^rates\.py/])
  await find.press('Escape')
  await expect(find).toHaveValue('')
  await expect(space).toBeVisible()

  const steps = space.getByRole('region', { name: 'steps.py' })
  await steps.getByRole('button', { name: 'Open at line 6', exact: true }).click()
  await expect(tab(page, 'steps.py')).toHaveAttribute('aria-selected', 'true')
  await expect(space.locator('[data-line="6"].line-picked')).toBeInViewport()
  // Esc: the Canvas again (the number pressed is gone with its page: the focus went to the tab)
  await expect(tab(page, 'steps.py')).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(tab(page, 'Canvas')).toHaveAttribute('aria-selected', 'true')
})

test('a folder without git: What changed is what this chat’s agents changed, and it says so; the file can be put back', async ({
  page,
}) => {
  const root = mkdtempSync(path.join(os.tmpdir(), 'koloni-e2e-nogit-'))
  writeFileSync(path.join(root, 'view42c.html'), '<!doctype html>\n<h1>A page before the agent</h1>\n')
  writeFileSync(path.join(root, 'mine.txt'), 'mine\n')
  await openFreshConversation(page, { root })
  // (KOLONİ made it a repository as it was added: as where git is not to be had)
  rmSync(path.join(root, '.git'), { recursive: true, force: true, maxRetries: 5 })
  await page.reload()
  await tab(page, /^Workspace/).click()
  const space = spaceOf(page)
  await expect(space.getByRole('heading', { name: 'Nothing changed' })).toBeVisible()

  await page.getByLabel('Message', { exact: true }).fill('change the 42c view page')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(page.getByRole('region', { name: 'Chat' }).getByText('The page is written.')).toBeVisible({
    timeout: 20_000,
  })
  await tab(page, /^Workspace/).click()
  await expect(space.getByText(/^1 file, .*by this chat’s agents\. Your own edits are not listed$/)).toBeVisible()
  await expect(space.getByRole('button', { name: 'Look at another branch' })).toHaveCount(0)
  await space
    .getByRole('region', { name: 'view42c.html' })
    .getByRole('button', { name: /^view42c\.html/ })
    .click()
  await space.getByRole('button', { name: 'Changes', exact: true }).click()
  await space.getByRole('button', { name: 'Put it back as it was' }).click()
  await tab(page, /^Workspace/).click()
  await expect(space.getByRole('heading', { name: 'Nothing changed' })).toBeVisible()
})

test('on a phone: the chat is the first tab, the list and what changed take turns, a file fills the width; nothing scrolls sideways', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 800 })
  await aChangedShop(page)
  await expect(tab(page, 'Chat')).toHaveAttribute('aria-selected', 'true')
  // the Canvas is a tab of its own, the whole width its own, the chat away
  const canvas = page.locator('.stage > .canvas')
  await expect(canvas).toBeHidden()
  await tab(page, 'Canvas').click()
  await expect(canvas).toBeVisible()
  await expect(page.locator('.chat')).toBeHidden()
  expect(await fits(page)).toBe(true)
  await tab(page, /^Workspace/).click()
  await expect(canvas).toBeHidden()
  const space = spaceOf(page)
  await expect(space.getByRole('tree', { name: 'Files' })).toBeVisible()
  await expect(space.getByRole('heading', { name: 'What changed' })).toHaveCount(0)
  await page.getByRole('button', { name: 'Show changes' }).click()
  await expect(space.getByRole('heading', { name: 'What changed' })).toBeVisible()
  await expect(space.getByRole('tree')).toHaveCount(0)
  expect(await fits(page)).toBe(true)
  await space
    .getByRole('region', { name: 'steps.py' })
    .getByRole('button', { name: /^steps\.py/ })
    .click()
  await expect(tab(page, 'steps.py')).toBeInViewport()
  await expect(space.getByRole('heading', { name: 'steps.py' })).toBeInViewport()
  expect(await fits(page)).toBe(true)
})

test('an attached picture is put where it belongs as the user says so, nothing asked; its Revert takes it away', async ({
  page,
}) => {
  const { root, id } = await aChangedShop(page)
  const logo = path.join(root, 'img', 'logo.png')
  await page
    .locator('.att-menu-box input[type=file]')
    .setInputFiles([{ name: 'logo23.png', mimeType: 'image/png', buffer: PNG }])
  await expect(page.getByRole('list', { name: 'Attached' }).getByRole('listitem')).toHaveCount(1)
  await expect(page.locator('.composer').getByRole('checkbox')).toHaveCount(0)
  await page.getByLabel('Message', { exact: true }).fill("use this as the site's logo")
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect.poll(() => existsSync(logo) && readFileSync(logo).equals(PNG), { timeout: 20_000 }).toBe(true)

  await tab(page, /^Workspace/).click()
  const space = spaceOf(page)
  await expect(space.locator('.what-file').filter({ hasText: 'logo.png' })).toHaveCount(1)
  await expect(space.getByRole('button', { name: /^(Approve|Reject)$/ })).toHaveCount(0)
  for (const dark of [false, true]) {
    await page.evaluate(on => document.documentElement.classList.toggle('dark', on), dark)
    await expect.poll(async () => (await space.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
  }

  // On the line under the answer, which then no longer says it is in the project.
  const line = page.locator('.landed-said').last()
  await expect(line).toContainText('In the project: img/logo.png')
  await line.getByRole('button', { name: 'Revert logo.png' }).click()
  await expect(line).toContainText('Nothing of this answer is in the project now: img/logo.png')
  await expect(line.getByRole('button')).toHaveCount(0)
  expect(existsSync(logo)).toBe(false)
})

test('lines picked with Shift, then one alone by a plain click: the click picks that line, nothing moves under the pointer', async ({
  page,
}) => {
  await aChangedShop(page)
  await tab(page, /^Workspace/).click()
  const space = spaceOf(page)
  const steps = space.getByRole('region', { name: 'steps.py' })
  await steps.getByRole('button', { name: /^steps\.py/ }).click()
  await space.getByRole('button', { name: 'File', exact: true }).click()
  // (its lines, then where some went: read one after the other)
  await expect(space.getByRole('button', { name: /^1 line removed here/ })).toBeVisible()
  const number = (line: number) => space.locator(`[data-line="${line}"] .diff-no`)
  /** Pressed where the line is, with the button down long enough for a page that moves to say so. */
  const press = async (line: number) => {
    const at = (await number(line).boundingBox())!
    await page.mouse.move(at.x + at.width / 2, at.y + at.height / 2)
    await page.mouse.down()
    await page.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))))
    await page.mouse.up()
    expect((await number(line).boundingBox())!.y).toBe(at.y)
  }
  const picked = () =>
    space.locator('.line-picked').evaluateAll(all => all.map(one => (one as HTMLElement).dataset.line))
  await press(10)
  await page.keyboard.down('Shift')
  await press(12)
  await page.keyboard.up('Shift')
  expect(await picked()).toEqual(['10', '11', '12'])
  await expect(space.getByRole('group', { name: 'Lines 10 to 12' })).toBeVisible()
  await press(18)
  expect(await picked()).toEqual(['18'])
  // (the line under the bar is still picked by its number)
  await press(19)
  expect(await picked()).toEqual(['19'])
})

test('at the end of a file a click picks its line alone; a CRLF file opened at a line keeps it picked', async ({
  page,
}) => {
  const lines = Array.from({ length: 80 }, (_, i) => `line ${i + 1}`)
  const root = repoProject('ends', { 'long.txt': `${lines.join('\n')}\n`, 'crlf.txt': `${lines.join('\r\n')}\r\n` })
  writeFileSync(path.join(root, 'long.txt'), `${lines.join('\n').replace('line 78', 'line seventy')}\n`)
  writeFileSync(path.join(root, 'crlf.txt'), `${lines.join('\r\n').replace('line 5\r', 'line five\r')}\r\n`)
  await openFreshConversation(page, { root })
  await tab(page, /^Workspace/).click()
  const space = spaceOf(page)
  const picked = () =>
    space.locator('.line-picked').evaluateAll(all => all.map(one => (one as HTMLElement).dataset.line))
  await space
    .getByRole('region', { name: 'crlf.txt' })
    .getByRole('button', { name: 'Open at line 6', exact: true })
    .click()
  await expect(space.getByText(/1 added, 1 removed/)).toBeVisible()
  await expect(space.getByRole('group', { name: 'Line 6' })).toBeVisible()
  expect(await picked()).toEqual(['6'])
  await tab(page, /^Workspace/).click()
  await space
    .getByRole('region', { name: 'long.txt' })
    .getByRole('button', { name: /^long\.txt/ })
    .click()
  await space.getByRole('button', { name: 'File', exact: true }).click()
  const toEnd = () =>
    space.locator('.changes-body').evaluate(box => {
      box.scrollTop = box.scrollHeight
    })
  await toEnd()
  await space.locator('[data-line="80"] .diff-no').click()
  await expect(space.getByRole('group', { name: 'Line 80' })).toBeVisible()
  await toEnd()
  // (its bar goes, the end moves up, and other lines come under the pointer that stands still)
  await space.locator('[data-line="76"] .diff-no').click({ delay: 100 })
  expect(await picked()).toEqual(['76'])
})

test('on a phone another chat opened from Chats is what is shown, not the file left open', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 800 })
  const { root } = await aChangedShop(page)
  const projects = (await (await page.request.get('/api/projects')).json()) as { id: string; root_path: string }[]
  const project = projects.find(one => path.basename(one.root_path) === path.basename(root))!
  const made = await page.request.post('/api/conversations', { data: { project_id: project.id }, headers: OWN })
  const { id } = await made.json()
  await page.request.patch(`/api/conversations/${id}`, { data: { title: 'The other one' }, headers: OWN })
  await tab(page, /^Workspace/).click()
  await page.getByRole('button', { name: 'Show changes' }).click()
  await spaceOf(page)
    .getByRole('region', { name: 'steps.py' })
    .getByRole('button', { name: /^steps\.py/ })
    .click()
  await expect(tab(page, 'steps.py')).toHaveAttribute('aria-selected', 'true')
  await page.getByRole('button', { name: 'Chats' }).first().click()
  await page.getByText('The other one').last().click()
  await expect(tab(page, 'Chat')).toHaveAttribute('aria-selected', 'true')
  await page.getByLabel('Message', { exact: true }).click()
  await expect(page.getByLabel('Message', { exact: true })).toBeFocused()
})
