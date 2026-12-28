// Slice 42c in the browser: one Workspace, as VS Code has it. The project's tree under its
// folder's name, read a folder at a time and worked from the keyboard; a changed file once, marked
// M / A / D, with only its latest change as a coloured diff (side by side or in one column,
// remembered; one column when narrow); a page previewed by slice 39's rules or read as code; any
// other file read as code. One Workspace tab - its number what waits for you, as the Board counts it.
// "View changes" opens it at the file. Every text at 4.5 in both themes.
import { rmSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { expect, test, type Locator, type Page } from './fixtures'
import { contrasts, middleTabs, openFreshConversation, shot, viewChanges } from './helpers'
import { PROJECT_DIR } from './paths.mjs'

test.use({ viewport: { width: 1440, height: 900 } })
// (The page `aPageChanged` writes, a name of 42c's own, is taken away after each test, failed or not.)
const OWN_PAGE = path.join(PROJECT_DIR, 'view42c.html')
test.afterEach(() => rmSync(OWN_PAGE, { force: true }))

const ROOT = path.basename(PROJECT_DIR)
const chatOf = (page: Page) => page.getByRole('region', { name: 'Chat' })
const filesOf = (page: Page) => page.getByRole('region', { name: 'Workspace' })
const treeOf = (page: Page) => filesOf(page).getByRole('tree', { name: 'Files' })
const workspaceButton = (page: Page) => page.getByRole('tab', { name: /^Workspace/ })

async function check(root: Locator, least: number) {
  // (Read again till the least is drawn: the window draws its pieces in steps, and once too few were read.)
  await expect
    .poll(async () => {
      const pieces = await root.evaluate(contrasts)
      return pieces.length < least
        ? `only ${pieces.length} of ${least} pieces drawn`
        : pieces.filter(piece => piece.ratio < 4.5)
    })
    .toEqual([])
}

/** In the chat open, a page the agent changed - at once, on the record - opened in Workspace at its change once the
 * answer is over (`viewChanges`): its diff. */
async function aPageChanged(page: Page) {
  // (42c's own page before the change: a modification, whatever ran before)
  writeFileSync(OWN_PAGE, '<!doctype html>\n<h1>A page before the agent</h1>\n')
  await page.getByLabel('Message', { exact: true }).fill('change the 42c view page')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(chatOf(page).getByText('The page is written.')).toBeVisible({ timeout: 20_000 })
  await viewChanges(page)
  await expect(middleTabs(page).getByRole('tab', { name: 'view42c.html' })).toHaveAttribute('aria-selected', 'true')
  await expect(filesOf(page).locator('.changes-body')).toBeVisible()
}

test('on a 1280-1366 px screen a diff goes side by side at Full width (K-42a)', async ({ page }) => {
  test.setTimeout(60_000)
  await openFreshConversation(page)
  {
    await page.setViewportSize({ width: 1280, height: 720 })
    await aPageChanged(page)
    const files = filesOf(page)
    const button = files.getByRole('button', { name: /^(One column|Side by side)$/ })
    // (picked in the list, the list stays beside it)
    await workspaceButton(page).click()
    await page.getByRole('button', { name: 'Full width' }).click()
    await treeOf(page)
      .getByRole('treeitem', { name: /^view42c\.html changed/ })
      .click()
    await page.getByRole('button', { name: 'Show the chat' }).click()
    // with the list and the chat beside it one column, and nothing to choose
    await page.setViewportSize({ width: 1000, height: 720 })
    await expect(files.locator('.diff-line').first()).toBeVisible()
    await expect(files.locator('.diff-split')).toHaveCount(0)
    await expect(button).toHaveCount(0)
    await page.getByRole('button', { name: 'Full width' }).click()
    for (const size of [
      { width: 1280, height: 720 },
      { width: 1366, height: 768 },
    ]) {
      await page.setViewportSize(size)
      await expect(button).toBeVisible()
      if ((await button.textContent()) === 'Side by side') await button.click()
      await expect(files.locator('.diff-split')).toBeVisible()
      if (process.env.KOLONI_SHOTS) await shot(page, `42a-side-by-side-${size.width}`)
    }
  }
})

const PAGE = path.join(PROJECT_DIR, 'page42c.html')
const SECRET = path.join(PROJECT_DIR, '.env')
test.describe('a file of the project that did not change', () => {
  test.beforeEach(() => {
    writeFileSync(
      PAGE,
      '<h1>Plain page</h1>\n<p id="said">not run</p>\n<script>document.getElementById("said").textContent = "ran"</script>\n',
    )
    writeFileSync(SECRET, 'TOKEN=s3cr3t\n')
  })
  test.afterEach(() => [PAGE, SECRET].forEach(file => rmSync(file, { force: true })))

  test('a page is previewed - its script run only once asked - or read as code; any other file is code, one named like a secret too; the tree from the keyboard', async ({
    page,
  }) => {
    test.setTimeout(60_000)
    await openFreshConversation(page)
    await workspaceButton(page).click()
    const files = filesOf(page)
    const tree = treeOf(page)
    const pageItem = tree.getByRole('treeitem', { name: 'page42c.html' })
    await expect(pageItem).toBeVisible({ timeout: 10_000 })
    await pageItem.click()
    const frame = page.frameLocator('.view-panel iframe')
    await expect(frame.locator('h1')).toHaveText('Plain page')
    await expect(files.locator('iframe')).toHaveAttribute('sandbox', '')
    await expect(frame.locator('#said')).toHaveText('not run')
    await files.getByRole('group', { name: 'Run its script?' }).getByRole('button', { name: 'Run once' }).click()
    await expect(frame.locator('#said')).toHaveText('ran')
    await files.getByRole('button', { name: 'File', exact: true }).click()
    await expect(files.locator('iframe')).toHaveCount(0)
    await expect(files.locator('.changes-body .hljs-tag').first()).toBeVisible()
    await expect(files.locator('.changes-body .diff-no').first()).toHaveText('1')
    await tree.getByRole('treeitem', { name: 'hello.py' }).click()
    await expect(files.locator('.changes-body .diff-text').first()).toContainText('print')
    await expect(middleTabs(page).locator('.view-tab-file')).toHaveText(['page42c.html', 'hello.py'])
    if (process.env.KOLONI_SHOTS) await shot(page, '42c-code')
    // a file named like a secret: that one word in the list, and its lines, with nothing to press first
    await tree.getByRole('treeitem', { name: '.env secret' }).click()
    await expect(files.locator('.changes-body')).toContainText('TOKEN=s3cr3t')

    // the keyboard: Home to the root, left closes it, right opens it, End and Enter open the last file; Esc goes to the Canvas, on its tab
    await tree.getByRole('treeitem', { name: 'hello.py' }).focus()
    await page.keyboard.press('Home')
    const root = tree.getByRole('treeitem', { name: ROOT, exact: true })
    await expect(root).toBeFocused()
    await page.keyboard.press('ArrowLeft')
    await expect(root).toHaveAttribute('aria-expanded', 'false')
    await expect(tree.getByRole('treeitem', { name: 'hello.py' })).toHaveCount(0)
    await page.keyboard.press('ArrowRight')
    await expect(root).toHaveAttribute('aria-expanded', 'true')
    await page.keyboard.press('ArrowDown')
    await expect(tree.getByRole('treeitem').nth(1)).toBeFocused()
    await page.keyboard.press('End')
    await page.keyboard.press('Enter')
    await expect(middleTabs(page).locator('.view-tab-file')).toHaveCount(4)
    await page.keyboard.press('Escape')
    await expect(files).toBeHidden()
    await expect(middleTabs(page).getByRole('tab', { name: 'Canvas' })).toBeFocused()
    // a narrow window: the files alone, and the one picked alone
    await page.setViewportSize({ width: 700, height: 900 })
    await workspaceButton(page).click()
    await tree.getByRole('treeitem', { name: 'hello.py' }).click()
    await expect(files.locator('.changes-body .diff-text').first()).toContainText('print')
    await expect(files.getByRole('tree')).toHaveCount(0)
  })
})

for (const theme of ['light', 'dark'] as const)
  test(`in the ${theme} theme every text of the Workspace, its tree, the coloured diff and its tab stands out from what it is on (contrast 4.5 or more)`, async ({
    page,
  }) => {
    test.setTimeout(60_000)
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await openFreshConversation(page)
    {
      await aPageChanged(page)
      const files = filesOf(page)
      await expect(files.locator('.hljs-tag').first()).toBeVisible()
      await check(workspaceButton(page).first(), 1)
      await check(files.locator('.changes-body'), 10)
      // (and picked)
      await files.locator('[data-line] .diff-no').first().click()
      await files
        .locator('[data-line] .diff-no')
        .last()
        .click({ modifiers: ['Shift'] })
      await check(files.locator('.changes-body'), 10)
      if (process.env.KOLONI_SHOTS) await shot(page, `42c-files-${theme}`)
      await page.getByRole('button', { name: 'Full width' }).click()
      await check(files.locator('.changes-body'), 10)
      if (process.env.KOLONI_SHOTS) await shot(files, `42c-diff-side-by-side-${theme}`)
      await files.getByRole('button', { name: 'Preview' }).click()
      // (the file's line, and K-39's ask to run its script: Run once, Always run in this chat, Don't run)
      await check(files.locator('.viewer-head'), 3)
      await check(files.getByRole('group', { name: 'Run its script?' }), 4)
      if (process.env.KOLONI_SHOTS) await shot(files, `42c-preview-${theme}`)
      await workspaceButton(page).click()
      await check(treeOf(page), 3)
    }
  })
