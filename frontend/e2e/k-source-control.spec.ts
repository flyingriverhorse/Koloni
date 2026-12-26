import { execFileSync } from 'node:child_process'
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { expect, test } from './fixtures'
import { contrasts, leadWritesTiles, LINK, OWN, putAppBack, seeRow } from './helpers'
import { APP_PORT } from './paths.mjs'

// (The app's settings outlive the spec - 0.1.11: it opens no fresh chat, so it starts from the defaults too, not from
// what the spec before left; what it changed is put back for the specs after it.)
test.beforeAll(async ({ request }) => putAppBack(request))
test.afterAll(async ({ request }) => putAppBack(request))

test.use({ viewport: { width: 1440, height: 900 } })

// 0.1.11, Source Control: a project that is a git repository of its own, in a folder of the e2e's outside the checkout
// (as 70-git has it). Real git; no model is asked anything.
const REPO = path.join(os.tmpdir(), `koloni-e2e-scm-${APP_PORT}`)
const SHOTS = path.join(os.tmpdir(), 'koloni-docs', 'scm-shots')
const ORIGIN = `${REPO}-origin.git`
const empty = `${REPO}.gitconfig`
const git = (...args: string[]) =>
  execFileSync('git', args, {
    cwd: REPO,
    env: { ...process.env, GIT_CONFIG_GLOBAL: empty, GIT_CONFIG_NOSYSTEM: '1' },
    stdio: 'pipe',
  })
    .toString()
    .trim()
/** Whether an element is under nothing: what is at its centre is it, or in it (run in the page). */
const uncovered = (element: Element) => {
  const at = element.getBoundingClientRect()
  return element.contains(document.elementFromPoint(at.x + at.width / 2, at.y + at.height / 2))
}

test.beforeAll(() => {
  rmSync(REPO, { recursive: true, force: true })
  rmSync(ORIGIN, { recursive: true, force: true })
  mkdirSync(REPO, { recursive: true })
  writeFileSync(empty, '')
  writeFileSync(path.join(REPO, 'hello.py'), "print('hi')\n")
  git('init', '-q', '-b', 'main')
  // (The repository's own identity: the server's git reads the machine's settings, which may have none - or a signing key.)
  git('config', 'user.name', 'e2e')
  git('config', 'user.email', 'e2e@example.com')
  git('config', 'commit.gpgsign', 'false')
  git('add', '-A')
  git('commit', '-q', '-m', 'first')
  // A remote that is a folder on this machine: nothing goes over a network.
  git('init', '-q', '--bare', '-b', 'main', ORIGIN)
  git('remote', 'add', 'origin', ORIGIN)
  git('push', '-q', '-u', 'origin', 'main')
  writeFileSync(path.join(REPO, 'hello.py'), "print('hi there')\n") // changed
  writeFileSync(path.join(REPO, 'notes.md'), 'a note\n') // new
  writeFileSync(path.join(REPO, '.env'), 'TOKEN=made-up-for-the-test\n') // a secret by its name
  mkdirSync(SHOTS, { recursive: true })
})

test('Source Control: what changed, a diff, stage and commit, a discard brought back, a secret asked about', async ({
  page,
}) => {
  test.setTimeout(120_000)
  const made = await page.request.post('/api/projects', { data: { root_path: REPO }, headers: OWN })
  expect(made.ok()).toBe(true)
  const pid = (await made.json()).id
  // (A chat of the project, the newest: the one the page opens.)
  expect((await page.request.post('/api/conversations', { data: { project_id: pid }, headers: OWN })).ok()).toBe(true)
  // A request that does not say it is from the app's own page - a command an agent runs - stages nothing.
  const unasked = await page.request.post(`/api/projects/${pid}/git/stage`, { data: { paths: ['hello.py'] } })
  expect(unasked.status()).toBe(403)

  await page.goto('about:blank')
  await page.goto(LINK)
  await page.getByLabel('Message', { exact: true }).waitFor()
  // (What waits on git's read waits longer: the server gives git up to 5 s.)
  const READ = { timeout: 15_000 }
  // The strip at the page's right edge: one button, with how many files changed. The top bar has the branch alone -
  // no Source Control button, and no "this machine".
  const strip = page.getByRole('navigation', { name: 'Side bars' })
  const open = strip.getByRole('button', { name: 'Source Control, 3 changed' })
  await expect(open).toBeVisible(READ)
  await expect(open).toHaveAttribute('aria-pressed', 'false')
  await expect(open.locator('.scm-count')).toHaveText('3')
  const top = page.locator('.topbar')
  await expect(top.getByRole('button', { name: '⑂ main · 3 changed' })).toBeVisible()
  await expect(top.getByRole('button', { name: /Source Control/ })).toHaveCount(0)
  await expect(top.getByText('this machine')).toHaveCount(0)
  await expect(page.getByRole('complementary', { name: 'Source control' })).toHaveCount(0)
  /** Where the message box, the bar and the strip stand, and whether the page scrolls sideways. */
  const sides = () =>
    page.evaluate(() => {
      const box = (query: string) => document.querySelector(query)?.getBoundingClientRect()
      const [scm, message, edge] = [box('.scm'), box('[aria-label="Message"]'), box('.scm-strip')]
      const page = document.documentElement
      return {
        scm: scm?.left,
        scmRight: scm?.right,
        message: message?.right,
        messageWide: message?.width,
        strip: edge?.left,
        stripRight: edge?.right,
        wide: window.innerWidth,
        scrolls: page.scrollWidth > page.clientWidth,
      }
    })
  const closed = await sides()
  expect(closed.stripRight).toBe(closed.wide) // at the very edge
  expect(closed.message).toBeLessThanOrEqual(closed.strip as number) // beside the chat, not over it
  await page.screenshot({ path: path.join(SHOTS, 'strip-light.png') })
  // Its count and its mark stand out from the strip, in both themes.
  for (const dark of [false, true]) {
    await page.evaluate(on => document.documentElement.classList.toggle('dark', on), dark)
    expect((await strip.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
  }
  await page.evaluate(() => document.documentElement.classList.remove('dark'))
  // By the keyboard: the button takes the focus, shows it, and Enter opens the bar beside the strip.
  await open.focus()
  await page.keyboard.press('Enter')
  const bar = page.getByRole('complementary', { name: 'Source control' })
  await expect(open).toHaveAttribute('aria-pressed', 'true')

  // The branch, and each file in its list with its letter; the chat keeps its place beside the bar.
  const changes = bar.getByRole('region', { name: 'Changes' })
  await expect(changes.getByRole('listitem')).toHaveText(['.envsecret · diff hiddenU', 'hello.pyM', 'notes.mdU'], READ)
  await expect(bar.locator('.scm-branch')).toContainText('main')
  await expect(bar.getByRole('region', { name: 'Staged changes' })).toHaveCount(0)
  await expect(page.getByLabel('Message', { exact: true })).toBeVisible()
  const opened = await sides()
  expect(opened.stripRight).toBe(opened.wide) // the strip keeps the edge
  expect(opened.scmRight).toBe(opened.strip) // the bar beside it
  expect(opened.message).toBeLessThanOrEqual(opened.scm as number) // beside the chat, not over it

  // The bar's branch opens the branch picker, as the top bar's git button does: New branch and the local branches,
  // the one the project is on marked - nothing else. Esc closes it, the focus back on the branch.
  const branch = bar.getByRole('button', { name: 'main', exact: true })
  await branch.click()
  const picker = page.getByRole('dialog', { name: 'Switch to a branch' })
  await expect(picker.getByRole('combobox', { name: 'Switch to a branch' })).toBeFocused()
  await expect(picker.getByRole('option')).toHaveText(['+ New branch…', /^main[0-9a-f]{7} · .* ago · 3 changed$/], READ)
  await expect(picker.getByRole('option', { name: /^main/ })).toHaveAttribute('aria-current', 'true')
  await expect(picker.getByRole('button')).toHaveCount(0)
  for (const dark of [false, true]) {
    await page.evaluate(on => document.documentElement.classList.toggle('dark', on), dark)
    expect((await picker.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
  }
  await page.evaluate(() => document.documentElement.classList.remove('dark'))
  await page.screenshot({ path: path.join(SHOTS, 'picker-light.png') })
  await page.keyboard.press('Escape')
  await expect(picker).toHaveCount(0)
  await expect(branch).toBeFocused()

  // In a narrow window the bar lies over the page, beside the strip; closed, the chat has the page less the strip -
  // and nothing scrolls sideways.
  await page.setViewportSize({ width: 700, height: 800 })
  const narrow = await sides()
  expect(narrow.scrolls).toBe(false)
  expect(narrow.stripRight).toBe(narrow.wide)
  expect(narrow.scmRight).toBe(narrow.strip)
  expect(narrow.scm).toBeGreaterThanOrEqual(0)
  await page.getByRole('button', { name: 'Close Source Control' }).click()
  const narrowClosed = await sides()
  expect(narrowClosed.scrolls).toBe(false)
  expect(narrowClosed.message).toBeLessThanOrEqual(narrowClosed.strip as number)
  expect(narrowClosed.messageWide).toBeGreaterThan(300)
  await page.screenshot({ path: path.join(SHOTS, 'narrow-light.png') })
  await open.click()
  await page.setViewportSize({ width: 1440, height: 900 })

  /** A menu of the bar - ⋯ (Git commands), ▾ (More ways to commit), Ask Orchestrator - and one of its entries picked. */
  const command = async (menu: string, entry: string, role: 'menuitem' | 'menuitemcheckbox' = 'menuitem') => {
    await bar.getByRole('button', { name: menu }).click()
    await page.getByRole('menu', { name: menu }).getByRole(role, { name: entry, exact: true }).click()
    if (role === 'menuitemcheckbox') await page.keyboard.press('Escape')
  }

  // Stash, from ⋯: what changed is set aside - listed under STASHES with what git says of it - and Pop brings it back.
  // (the bar sends no message of its own: git's "WIP on main: …" is the one listed)
  await command('Git commands', 'Stash')
  const stashes = bar.getByRole('group', { name: 'Stashes' })
  await expect(stashes.locator('summary')).toHaveText(/^Stashes1WIP on main: [0-9a-f]{7,} first/, READ)
  await stashes.locator('summary').click()
  await expect(stashes.getByRole('listitem')).toHaveText([/^WIP on main: [0-9a-f]{7,} first/])
  await expect(changes.getByRole('listitem')).toHaveText(['.envsecret · diff hiddenU', 'notes.mdU'])
  // (as the last commit has it - in the line endings the server's git writes on this machine)
  expect(readFileSync(path.join(REPO, 'hello.py'), 'utf8')).toMatch(/^print\('hi'\)\r?\n$/)
  await stashes.getByRole('button', { name: /^Pop the stash/ }).click()
  await expect(changes.getByRole('listitem')).toHaveText(['.envsecret · diff hiddenU', 'hello.pyM', 'notes.mdU'], READ)
  await expect(stashes).toHaveCount(0)
  expect(git('stash', 'list')).toBe('')
  expect(readFileSync(path.join(REPO, 'hello.py'), 'utf8')).toMatch(/^print\('hi there'\)\r?\n$/)

  // One file's diff opens in the Workspace on the canvas - wider than the bar, on the side of its list, titled with the
  // path, the side and the branch - its row marked as the one open. A click anywhere on the row past its name opens it
  // too, as an editor's row does. A secret's is never asked for.
  const hello = changes.getByRole('button', { name: 'hello.py', exact: true })
  const helloRow = changes.getByRole('listitem').filter({ hasText: 'hello.py' })
  const rowBox = await helloRow.boundingBox()
  await helloRow.click({ position: { x: Math.round((rowBox?.width ?? 0) * 0.55), y: 10 } })
  const workspace = page.getByRole('region', { name: 'Workspace' })
  const openTabs = workspace.getByRole('tablist', { name: 'Open files' })
  await expect(openTabs.getByRole('tab', { name: 'hello.py (Changes)' })).toHaveAttribute('aria-selected', 'true')
  await expect(workspace.locator('.changes-body')).toContainText("print('hi there')", READ)
  await expect(workspace.locator('.view-where p')).toHaveText('hello.py · Changes · main')
  await expect(hello).toHaveAttribute('aria-current', 'true')
  await expect(bar.locator('.scm-diff')).toHaveCount(0)
  // (wide, over the canvas only - as an editor opens a diff in its main area: from the open chat's column to the bar,
  // the chat's message box in sight and under nothing)
  const composer = page.getByLabel('Message', { exact: true })
  await expect(composer).toBeVisible()
  expect(await composer.evaluate(uncovered)).toBe(true)
  const [diffBox, barBox, chatBox] = [
    await workspace.boundingBox(),
    await bar.boundingBox(),
    await page.locator('.chat').boundingBox(),
  ]
  const [diffLeft, diffRight] = [diffBox?.x as number, (diffBox?.x as number) + (diffBox?.width as number)]
  const [chatRight, barLeft] = [(chatBox?.x as number) + (chatBox?.width as number), barBox?.x as number]
  // (all the canvas between the two, less its 14 px margins - at 1440 with the chat 420 and the bar 400 px wide that is
  // some 480 px: wider than the bar, if not 1.5 times it)
  expect(diffLeft).toBeGreaterThanOrEqual(chatRight)
  expect(diffLeft).toBeLessThanOrEqual(chatRight + 16)
  expect(diffRight).toBeLessThanOrEqual(barLeft)
  expect(diffRight).toBeGreaterThanOrEqual(barLeft - 16)
  expect(diffBox?.width).toBeGreaterThan(barBox?.width as number)
  // Its files folded, a button away: the code has the window - the diff's own pane over 400 px. Shown, and hidden again.
  await expect(workspace.getByRole('tree')).toHaveCount(0)
  expect((await workspace.locator('.changes-body').boundingBox())?.width).toBeGreaterThan(400)
  await workspace.getByRole('button', { name: 'Show files' }).click()
  await expect(workspace.getByRole('tree')).toBeVisible()
  await workspace.getByRole('button', { name: 'Hide files' }).click()
  await expect(workspace.getByRole('tree')).toHaveCount(0)
  await expect(changes.getByRole('button', { name: '.env', exact: true })).toBeDisabled()
  // (a secret's row, clicked past its name: nothing - the diff open stays hello.py's)
  const envRow = changes.getByRole('listitem').filter({ hasText: '.env' })
  const envBox = await envRow.boundingBox()
  await envRow.click({ position: { x: Math.round((envBox?.width ?? 0) * 0.7), y: 10 } })
  await expect(openTabs.getByRole('tab')).toHaveText(['hello.py (Changes)'])
  await expect(hello).toHaveAttribute('aria-current', 'true')

  // A row's buttons are out of sight till the row is pointed at or holds the focus (the one open: in sight); the
  // letters and the list's own buttons always.
  const opacity = (button: ReturnType<typeof bar.getByRole>) => () =>
    button.evaluate(element => getComputedStyle(element).opacity)
  const stageNotes = changes.getByRole('button', { name: 'Stage notes.md' })
  await page.mouse.move(2, 2)
  await expect.poll(opacity(stageNotes)).toBe('0')
  await expect.poll(opacity(changes.getByRole('button', { name: 'Stage hello.py' }))).toBe('1')
  await expect.poll(opacity(changes.getByRole('button', { name: 'Stage all except secrets' }))).toBe('1')
  await changes.getByRole('listitem').filter({ hasText: 'notes.md' }).hover()
  await expect.poll(opacity(stageNotes)).toBe('1')
  await page.mouse.move(2, 2)
  await expect.poll(opacity(stageNotes)).toBe('0')
  await changes.getByRole('button', { name: 'notes.md', exact: true }).focus()
  await page.keyboard.press('Tab')
  await expect(changes.getByRole('button', { name: 'Discard the changes in notes.md' })).toBeFocused()
  await expect.poll(opacity(stageNotes)).toBe('1')

  // Staged: nothing of it is left unstaged, so that side's diff closes; from Staged changes, its staged side opens.
  await bar.getByRole('button', { name: 'Stage hello.py' }).click()
  const staged = bar.getByRole('region', { name: 'Staged changes' })
  await expect(staged.getByRole('listitem')).toHaveText(['hello.pyM'])
  await expect(openTabs.getByRole('tab')).toHaveCount(0, READ)
  const stagedHello = staged.getByRole('button', { name: 'hello.py', exact: true })
  await stagedHello.click()
  await expect(openTabs.getByRole('tab', { name: 'hello.py (Staged)' })).toBeVisible()
  await expect(workspace.locator('.view-where p')).toHaveText('hello.py · Staged · main')
  await expect(workspace.locator('.changes-body')).toContainText("print('hi there')", READ)
  const message = bar.getByRole('textbox', { name: 'Commit message' })
  await expect(message).toHaveAttribute('placeholder', 'Message (Ctrl+Enter to commit on "main")')
  await message.fill('Say hi there')
  await page.mouse.move(2, 2)
  await page.screenshot({ path: path.join(SHOTS, 'page-light.png') })
  await bar.screenshot({ path: path.join(SHOTS, 'bar-light.png') })
  // Every text of the bar and of the diff's title stands out from what it is on, in both themes (contrast 4.5 or more).
  for (const dark of [false, true]) {
    await page.evaluate(on => document.documentElement.classList.toggle('dark', on), dark)
    const pieces = await bar.evaluate(contrasts)
    expect(pieces.length).toBeGreaterThanOrEqual(12)
    expect(pieces.filter(piece => piece.ratio < 4.5)).toEqual([])
    const title = await workspace.locator('.view-where').evaluate(contrasts)
    expect(title.length).toBeGreaterThanOrEqual(2)
    expect(title.filter(piece => piece.ratio < 4.5)).toEqual([])
  }
  await page.evaluate(() => document.documentElement.classList.remove('dark'))
  // ✎ and Ask Orchestrator, the diff open: the request goes into the chat's message box - in sight, under nothing,
  // the focus in it.
  for (const ask of [
    () => bar.getByRole('button', { name: 'Let the Orchestrator write it from the staged diff' }).click(),
    () => command('Ask Orchestrator', 'Write the commit message'),
  ]) {
    await composer.fill('')
    await ask()
    await expect(composer).toBeFocused()
    await expect(composer).toHaveValue(/^Look at what is staged and commit it/)
    await expect(composer).toBeVisible()
    expect(await composer.evaluate(uncovered)).toBe(true)
  }
  await composer.fill('')
  await expect(openTabs.getByRole('tab', { name: 'hello.py (Staged)' })).toBeVisible()
  // In a window too narrow for some 420 px of diff beside the chat (under 1380 px: theme/scm.css) the diff covers the
  // whole stage, the chat too, as before 0.1.11's bar - 14 px in from each side. Under 1200 px the bar closes as a diff
  // opens; opened again, it has the message written in it.
  const stage = page.locator('.stage')
  const coversStage = async () => {
    const [diff, all] = [await workspace.boundingBox(), await stage.boundingBox()]
    expect(Math.abs((diff?.x as number) - (all?.x as number) - 14)).toBeLessThanOrEqual(1)
    expect(Math.abs((diff?.width as number) - ((all?.width as number) - 28))).toBeLessThanOrEqual(1)
  }
  const besideChat = async () => {
    const [diff, chat] = [await workspace.boundingBox(), await page.locator('.chat').boundingBox()]
    expect((diff?.x as number) - ((chat?.x as number) + (chat?.width as number))).toBeGreaterThanOrEqual(0)
    return diff?.width as number
  }
  // (either side of 1380, the bar open beside the page: 420 px or so beside a 420 px chat, else the whole stage)
  await page.setViewportSize({ width: 1380, height: 900 })
  const at1380 = await besideChat()
  expect(at1380).toBeGreaterThanOrEqual(415)
  expect(await composer.evaluate(uncovered)).toBe(true)
  await page.setViewportSize({ width: 1370, height: 900 })
  await coversStage()
  await page.setViewportSize({ width: 1100, height: 900 })
  await stagedHello.click()
  await expect(bar).toHaveCount(0)
  await expect(workspace.locator('.changes-body')).toContainText("print('hi there')", READ)
  await coversStage()
  await page.setViewportSize({ width: 700, height: 800 })
  await coversStage()
  await page.setViewportSize({ width: 1440, height: 900 })
  await strip.getByRole('button', { name: /^Source Control/ }).click()
  await expect(message).toHaveValue('Say hi there')
  expect(await besideChat()).toBeGreaterThan(400)
  // Its ✕ closes it, the focus back on its row; so does Esc in the Workspace, which it closes.
  await workspace.getByRole('button', { name: 'Close the diff' }).click()
  await expect(stagedHello).toBeFocused()
  await expect(stagedHello).not.toHaveAttribute('aria-current')
  await stagedHello.click()
  await openTabs.getByRole('tab', { name: 'hello.py (Staged)' }).focus()
  await page.keyboard.press('Escape')
  await expect(workspace).toBeHidden()
  await expect(stagedHello).toBeFocused()

  // Committed by Ctrl+Enter in the message, as yourself and signed off (ticked, the main button says so); the main
  // button is then Sync Changes.
  await command('More ways to commit', 'Sign off (Signed-off-by)', 'menuitemcheckbox')
  await expect(bar.getByRole('button', { name: 'Commit 1 staged · signed off' })).toBeEnabled()
  await message.press('Control+Enter')
  await expect(staged).toHaveCount(0)
  await expect(message).toHaveValue('')
  expect(git('log', '-1', '--format=%s|%an')).toBe('Say hi there|e2e')
  expect(git('log', '-1', '--format=%B')).toMatch(/^Signed-off-by: e2e <e2e@example\.com>$/m)
  expect(git('show', '--name-only', '--format=', 'HEAD')).toBe('hello.py')
  await expect(bar.getByRole('button', { name: 'Sync Changes ↑1' })).toBeVisible(READ)
  // The Graph, open as the bar is: the branch's last commits, newest first - the one just made on top.
  await expect(bar.getByRole('group', { name: 'Graph' })).toHaveAttribute('open', '')
  const history = bar.getByRole('list', { name: 'The last commits' }).getByRole('listitem')
  await expect(history.first()).toContainText('Say hi there', READ)
  await expect(history.nth(1)).toContainText('first')

  // ▾ beside it: more ways to commit - none can be made with nothing staged but the amend, which wants a message; its
  // rule is in sight under it.
  const ways = bar.getByRole('button', { name: 'More ways to commit' })
  await ways.click()
  const menu = page.getByRole('menu', { name: 'More ways to commit' })
  expect(await menu.getByRole('menuitem').evaluateAll(items => items.map(item => item.ariaLabel))).toEqual([
    'Commit and push',
    'Amend the last commit',
  ])
  await expect(menu.getByRole('menuitem', { name: 'Amend the last commit' })).toContainText(
    'Write the message first. Only while it is on no remote.',
  )
  for (const dark of [false, true]) {
    await page.evaluate(on => document.documentElement.classList.toggle('dark', on), dark)
    expect((await menu.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
  }
  await page.evaluate(() => document.documentElement.classList.remove('dark'))
  await page.keyboard.press('ArrowDown')
  await expect(menu.getByRole('menuitem', { name: 'Commit and push' })).toBeFocused()
  await page.screenshot({ path: path.join(SHOTS, 'menu-light.png') })
  await page.keyboard.press('Escape')
  await expect(menu).toHaveCount(0)
  await expect(ways).toBeFocused()

  // ⋯ in the head: every git command of the bar, by group, from the keyboard - each readable, in both themes.
  const commands = bar.getByRole('button', { name: 'Git commands' })
  await commands.focus()
  await page.keyboard.press('Enter')
  const all = page.getByRole('menu', { name: 'Git commands' })
  await expect(all.locator('.scm-menu-head')).toHaveText(['Pull · Push', 'Commit', 'Changes', 'Branch', 'Stash'])
  await page.keyboard.press('ArrowDown')
  await expect(all.getByRole('menuitem', { name: 'Pull', exact: true })).toBeFocused()
  for (const dark of [false, true]) {
    await page.evaluate(on => document.documentElement.classList.toggle('dark', on), dark)
    expect((await all.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
  }
  await page.evaluate(() => document.documentElement.classList.remove('dark'))
  await page.screenshot({ path: path.join(SHOTS, 'commands-light.png') })
  await page.keyboard.press('Escape')
  await expect(commands).toBeFocused()
  // Ask Orchestrator, beside it: the requests that fit how the repository stands.
  await bar.getByRole('button', { name: 'Ask Orchestrator' }).click()
  const asks = page.getByRole('menu', { name: 'Ask Orchestrator' })
  await expect(asks.getByRole('menuitem', { name: 'Review before I push' })).toBeVisible()
  for (const dark of [false, true]) {
    await page.evaluate(on => document.documentElement.classList.toggle('dark', on), dark)
    expect((await asks.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
  }
  await page.evaluate(() => document.documentElement.classList.remove('dark'))
  await page.screenshot({ path: path.join(SHOTS, 'ask-light.png') })
  await page.keyboard.press('Escape')

  // One commit ahead of origin: ⋯'s Push asks once more before main - not now, and nothing is sent.
  await expect(bar.locator('.scm-branch')).toContainText('↑1 ↓0 · origin/main')
  await command('Git commands', 'Push')
  const toMain = bar.getByRole('alertdialog')
  await expect(toMain).toContainText('Push straight to main on origin?')
  await toMain.getByRole('button', { name: 'Not now' }).click()
  expect(git('rev-parse', 'origin/main')).toBe(git('rev-parse', 'HEAD~1'))
  await command('Git commands', 'Fetch')
  await expect(bar.getByRole('status')).toBeVisible()

  // A discard KOLONİ keeps, and brings back.
  await bar.getByRole('button', { name: 'Discard the changes in notes.md' }).click()
  const discarded = bar.getByRole('region', { name: 'Discarded' })
  await expect(discarded.getByRole('listitem')).toHaveText(['notes.mda new fileBring back'])
  expect(existsSync(path.join(REPO, 'notes.md'))).toBe(false)
  await discarded.getByRole('button', { name: 'Bring back notes.md' }).click()
  await expect(discarded).toHaveCount(0)
  expect(readFileSync(path.join(REPO, 'notes.md'), 'utf8')).toBe('a note\n')
  await expect(changes.getByRole('listitem')).toHaveText(['.envsecret · diff hiddenU', 'notes.mdU'])

  // A secret is asked about before it is staged; left out, it stays out. One that could not be brought back is asked
  // about before it is discarded.
  await bar.getByRole('button', { name: 'Stage .env' }).click()
  const asked = bar.getByRole('alertdialog')
  await expect(asked).toContainText('.env may hold a secret (by its name')
  await asked.getByRole('button', { name: 'Leave out' }).click()
  await expect(bar.getByRole('region', { name: 'Staged changes' })).toHaveCount(0)
  await bar.getByRole('button', { name: 'Discard the changes in .env' }).click()
  await expect(bar.getByRole('alertdialog')).toContainText('KOLONİ cannot bring .env back once discarded')
  await bar.getByRole('alertdialog').getByRole('button', { name: 'Keep' }).click()
  expect(existsSync(path.join(REPO, '.env'))).toBe(true)

  // Undo the commit, from ⋯: its change is staged again.
  await command('Git commands', 'Undo the last commit')
  await expect(bar.getByRole('region', { name: 'Staged changes' }).getByRole('listitem')).toHaveText([/^hello\.pyM/])
  expect(git('log', '-1', '--format=%s')).toBe('first')
  await expect(history.first()).toContainText('first', READ)

  // Sync Changes: made again and one ahead, it pushes - asked once more before main, and sent with the yes.
  await message.fill('Say hi there')
  await message.press('Control+Enter')
  const sync = bar.getByRole('button', { name: 'Sync Changes ↑1' })
  await expect(sync).toBeVisible(READ)
  await page.mouse.move(2, 2)
  await page.screenshot({ path: path.join(SHOTS, 'sync-light.png') })
  await sync.click()
  const syncAsked = bar.getByRole('alertdialog')
  await expect(syncAsked).toContainText('Push straight to main on origin?')
  await syncAsked.getByRole('button', { name: 'Push to main' }).click()
  await expect(bar.getByRole('button', { name: 'Commit 0 staged' })).toBeVisible(READ)
  expect(git('rev-parse', 'origin/main')).toBe(git('rev-parse', 'HEAD'))
  // Nothing staged, nothing to sync: Commit, off - and why, in words, under it (both themes readable).
  await expect(bar.getByRole('button', { name: 'Commit 0 staged' })).toBeDisabled()
  await expect(bar.getByText('Stage what the commit is to hold first.')).toBeVisible()
  for (const dark of [false, true]) {
    await page.evaluate(on => document.documentElement.classList.toggle('dark', on), dark)
    expect((await bar.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
  }
  await page.evaluate(() => document.documentElement.classList.remove('dark'))
  // The remote moves on (another clone pushes): fetched, one behind - Sync pulls it, a plain step forward (Sync does one
  // thing: where the branch were ahead too, the histories would have parted - Pull (rebase) first).
  const other = `${REPO}-other`
  rmSync(other, { recursive: true, force: true })
  const otherGit = (...args: string[]) =>
    execFileSync('git', ['-c', 'user.name=e2e', '-c', 'user.email=e2e@example.com', ...args], {
      cwd: other,
      env: { ...process.env, GIT_CONFIG_GLOBAL: empty, GIT_CONFIG_NOSYSTEM: '1' },
      stdio: 'pipe',
    })
  execFileSync('git', ['clone', '-q', ORIGIN, other], {
    env: { ...process.env, GIT_CONFIG_GLOBAL: empty, GIT_CONFIG_NOSYSTEM: '1' },
    stdio: 'pipe',
  })
  writeFileSync(path.join(other, 'later.md'), 'from elsewhere\n')
  otherGit('add', 'later.md')
  otherGit('commit', '-q', '-m', 'From elsewhere')
  otherGit('push', '-q', 'origin', 'main')
  // (the Graph's ⇣)
  await bar.getByRole('button', { name: 'Fetch' }).click()
  await bar.getByRole('button', { name: 'Sync Changes ↓1' }).click({ timeout: READ.timeout })
  await expect(bar.getByRole('button', { name: 'Commit 0 staged' })).toBeVisible(READ)
  expect(git('log', '-1', '--format=%s')).toBe('From elsewhere')
  expect(existsSync(path.join(REPO, 'later.md'))).toBe(true)
  rmSync(other, { recursive: true, force: true })

  // The bar stays open over a reload; closed, it stays closed.
  await page.reload()
  await expect(page.getByRole('complementary', { name: 'Source control' })).toBeVisible(READ)
  await page.getByRole('button', { name: 'Close Source Control' }).click()
  await expect(page.getByRole('complementary', { name: 'Source control' })).toHaveCount(0)
  await expect(page.getByRole('button', { name: /^Source Control/ })).toHaveAttribute('aria-pressed', 'false')

  // On a laptop with a touch screen - its mouse hovers, a finger cannot: a row's buttons are in sight wherever any
  // pointer is coarse, not only where none hovers, so that a finger never taps one unseen. (Chromium emulates touch
  // with `hover: none` as well, and `any-pointer` not at all apart from it: the page's own rule is read.)
  const always = await page.evaluate(() =>
    Array.from(document.styleSheets)
      .flatMap(sheet => Array.from(sheet.cssRules))
      .filter(rule => rule instanceof CSSMediaRule)
      .filter(rule =>
        Array.from((rule as CSSMediaRule).cssRules).some(
          one => one.cssText.startsWith('.scm-hover .scm-row .scm-act') && one.cssText.includes('opacity: 1'),
        ),
      )
      .map(rule => (rule as CSSMediaRule).conditionText),
  )
  expect(always).toEqual(['(hover: none), (any-pointer: coarse)'])
})

// The bar as the approved draft shows it (taslak 2, screen 2): a repository with a merged branch, a tag, a stash and
// files staged, changed and new - its Graph drawn in lanes, a staged file's diff wide in the Workspace.
const LOOK = `${REPO}-look`
const lookGit = (...args: string[]) =>
  execFileSync('git', args, {
    cwd: LOOK,
    env: { ...process.env, GIT_CONFIG_GLOBAL: empty, GIT_CONFIG_NOSYSTEM: '1' },
    stdio: 'pipe',
  })
    .toString()
    .trim()

test('Source Control as the draft has it: the Graph in lanes with branches and a tag, the stash, the diff wide', async ({
  page,
}) => {
  test.setTimeout(120_000)
  for (const folder of [LOOK, `${LOOK}-origin.git`]) rmSync(folder, { recursive: true, force: true })
  mkdirSync(path.join(LOOK, 'tests'), { recursive: true })
  writeFileSync(empty, '')
  const put = (file: string, text: string) => writeFileSync(path.join(LOOK, file), text)
  put('calc.py', 'def mean(values):\n    return sum(values) / len(values)\n')
  put('README.md', '# calc\n')
  lookGit('init', '-q', '-b', 'main')
  lookGit('config', 'user.name', 'e2e')
  lookGit('config', 'user.email', 'e2e@example.com')
  lookGit('config', 'commit.gpgsign', 'false')
  lookGit('add', '-A')
  lookGit('commit', '-q', '-m', 'Set up the project')
  lookGit('tag', 'v0.1')
  lookGit('switch', '-q', '-c', 'feat/halve')
  put('calc.py', 'def mean(values):\n    return sum(values) / len(values)\n\n\ndef halve(x):\n    pass\n')
  lookGit('commit', '-q', '-am', 'Add halve(x)')
  lookGit('switch', '-q', 'main')
  put('README.md', '# calc\n\nA small library.\n')
  lookGit('commit', '-q', '-am', 'Describe the library')
  lookGit('merge', '-q', '--no-ff', 'feat/halve', '-m', 'Merge feat/halve')
  lookGit('init', '-q', '--bare', '-b', 'main', `${LOOK}-origin.git`)
  lookGit('remote', 'add', 'origin', `${LOOK}-origin.git`)
  lookGit('push', '-q', '-u', 'origin', 'main')
  put('tests/test_calc.py', 'from calc import halve\n\n\ndef test_halve():\n    assert halve(4) == 2\n')
  lookGit('add', 'tests/test_calc.py')
  lookGit('commit', '-q', '-m', 'Add test_halve')
  put('notes.md', 'for later\n')
  lookGit('stash', 'push', '-q', '--include-untracked', '-m', 'for later')
  put('calc.py', 'def mean(values):\n    return sum(values) / len(values)\n\n\ndef halve(x):\n    return x / 2\n')
  put('tests/test_more.py', 'def test_more():\n    assert True\n')
  lookGit('add', 'calc.py', 'tests/test_more.py')
  put('README.md', '# calc\n\nA small library: mean, halve.\n')
  put('notes.md', 'a note\n')
  put('.env', 'TOKEN=made-up-for-the-test\n')

  const made = await page.request.post('/api/projects', { data: { root_path: LOOK }, headers: OWN })
  expect(made.ok()).toBe(true)
  const pid = (await made.json()).id
  expect((await page.request.post('/api/conversations', { data: { project_id: pid }, headers: OWN })).ok()).toBe(true)
  await page.goto('about:blank')
  await page.goto(LINK)
  await page.getByLabel('Message', { exact: true }).waitFor()
  const READ = { timeout: 15_000 }
  const strip = page.getByRole('navigation', { name: 'Side bars' })
  const opener = strip.getByRole('button', { name: /^Source Control/ })
  await expect(opener).toBeVisible(READ)
  if ((await opener.getAttribute('aria-pressed')) !== 'true') await opener.click()
  const bar = page.getByRole('complementary', { name: 'Source control' })
  await expect(bar.getByRole('region', { name: 'Staged changes' }).getByRole('listitem')).toHaveCount(2, READ)
  await expect(bar.locator('.scm-branch')).toContainText('↑1 ↓0 · origin/main')
  // The rows as the draft has them: the name, its folder, the letter.
  await expect(bar.getByRole('region', { name: 'Staged changes' }).getByRole('listitem')).toHaveText([
    'calc.pyM',
    'test_more.pytestsA',
  ])
  // The sections under the lists, in the draft's order; the Graph open: lanes that part and join, the refs.
  await expect(bar.locator('details')).toHaveCount(3, READ)
  expect(await bar.locator('details').evaluateAll(all => all.map(one => one.getAttribute('aria-label')))).toEqual([
    'Branches',
    'Stashes',
    'Graph',
  ])
  await expect(bar.getByRole('group', { name: 'Stashes' }).locator('summary')).toHaveText(
    /^Stashes1On main: for later$/,
  )
  const commits = bar.getByRole('list', { name: 'The last commits' }).getByRole('listitem')
  await expect(commits.locator('.scm-subject')).toHaveText(
    [
      'Add test_halve',
      'Merge feat/halve',
      /^(Describe the library|Add halve\(x\))$/,
      /^(Describe the library|Add halve\(x\))$/,
      'Set up the project',
    ],
    READ,
  )
  await expect(commits.nth(0).locator('.scm-ref-local')).toHaveText('branch main')
  await expect(commits.nth(1).locator('.scm-ref-remote')).toHaveText('remote branch origin/main')
  await expect(commits.nth(4).locator('.scm-ref-tag')).toHaveText('tag v0.1')
  // (two lanes where the merged branch ran: the merge's dot draws its lines into both)
  expect(await commits.nth(1).locator('svg path').count()).toBeGreaterThanOrEqual(3)
  await expect(bar.locator('.scm-ref-local', { hasText: 'feat/halve' })).toHaveCount(1)
  // A staged file's diff, wide, beside the bar.
  await bar
    .getByRole('region', { name: 'Staged changes' })
    .getByRole('button', { name: 'calc.py', exact: true })
    .click()
  const workspace = page.getByRole('region', { name: 'Workspace' })
  await expect(workspace.locator('.changes-body')).toContainText('return x / 2', READ)
  await page.mouse.move(2, 2)
  await bar.screenshot({ path: path.join(SHOTS, 'look-bar.png') })
  // (with a message, the main button is on: as the draft shows it)
  await bar.getByRole('textbox', { name: 'Commit message' }).fill('Add halve(x)')
  await page.screenshot({ path: path.join(SHOTS, 'look-page.png') })
  // Everything in it reads, in both themes - the filled button, the chips, the Graph's rows.
  for (const dark of [false, true]) {
    await page.evaluate(on => document.documentElement.classList.toggle('dark', on), dark)
    const pieces = await bar.evaluate(contrasts)
    expect(pieces.length).toBeGreaterThanOrEqual(20)
    expect(pieces.filter(piece => piece.ratio < 4.5)).toEqual([])
  }
  await page.evaluate(() => document.documentElement.classList.remove('dark'))
  // A commit of the Graph opens in the same place - its row pressed anywhere: the merge, with what it brought.
  await commits.nth(1).locator('.scm-by').click({ force: true })
  await expect(workspace.getByRole('tab', { name: /^[0-9a-f]{7} \(Commit\)$/ })).toBeVisible()
  await expect(workspace.locator('.changes-body summary')).toHaveText(['calc.pymodified'], READ)
  await expect(workspace.locator('.changes-body')).toContainText('def halve(x):', READ)
  for (const dark of [false, true]) {
    await page.evaluate(on => document.documentElement.classList.toggle('dark', on), dark)
    await page.screenshot({ path: path.join(SHOTS, `look-commit-${dark ? 'dark' : 'light'}.png`) })
    expect((await workspace.locator('.scm-commit-files').evaluate(contrasts)).filter(one => one.ratio < 4.5)).toEqual(
      [],
    )
  }
  await page.evaluate(() => document.documentElement.classList.remove('dark'))
  // The first commit, by keyboard: all it holds is new, one file open and the other a press away; ✕ gives the row back.
  const firstCommit = commits.nth(4).getByRole('button')
  await firstCommit.focus()
  await page.keyboard.press('Enter')
  await expect(workspace.locator('.changes-body summary')).toHaveText(['README.mdadded', 'calc.pyadded'], READ)
  await workspace.getByText('calc.py', { exact: true }).click()
  await expect(workspace.locator('.changes-body')).toContainText('def mean(values):', READ)
  await workspace.getByRole('button', { name: 'Close the diff' }).click()
  await expect(firstCommit).toBeFocused()
  // ⋯ open, and Ask Orchestrator open.
  await bar.getByRole('button', { name: 'Git commands' }).click()
  await expect(
    page.getByRole('menu', { name: 'Git commands' }).getByRole('menuitem', { name: 'Pop the newest stash' }),
  ).toBeVisible()
  await page.screenshot({ path: path.join(SHOTS, 'look-commands.png') })
  await page.keyboard.press('Escape')
  await bar.getByRole('button', { name: 'Ask Orchestrator' }).click()
  await expect(page.getByRole('menu', { name: 'Ask Orchestrator' })).toBeVisible()
  await page.screenshot({ path: path.join(SHOTS, 'look-ask.png') })
  await page.keyboard.press('Escape')
  // Long names at a commit - a branch and its remote's twin - are cut short in the Graph: the bar does not scroll
  // sideways; nor does the page at 700 px.
  const long = 'koloni/a-branch-with-a-name-far-longer-than-the-bar-is-wide'
  lookGit('branch', long)
  lookGit('push', '-q', 'origin', long)
  await bar.getByRole('button', { name: 'Read git again' }).click()
  await expect(commits.nth(0).locator('.scm-ref-remote')).toHaveText(`remote branch origin/${long}`, READ)
  const sideways = () =>
    bar.locator('.scm-body').evaluate(body => ({ scroll: body.scrollWidth, client: body.clientWidth }))
  for (const width of [1440, 700]) {
    await page.setViewportSize({ width, height: 800 })
    if ((await opener.getAttribute('aria-pressed')) !== 'true') await opener.click()
    await expect(bar).toBeVisible()
    const { scroll, client } = await sideways()
    expect(scroll).toBeLessThanOrEqual(client)
    expect(await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)).toBe(
      false,
    )
  }
})

// A project last read as a git repository: the strip, and the bar left open, hold their place from the page's first
// paint - before git answers - and nothing in the bar acts until its own read is in.
const PAINT = `${REPO}-paint`

test('Source Control holds its place from the first paint, before git answers; nothing in it acts before', async ({
  page,
}) => {
  test.setTimeout(60_000)
  rmSync(PAINT, { recursive: true, force: true })
  mkdirSync(PAINT, { recursive: true })
  writeFileSync(empty, '')
  const paintGit = (...args: string[]) =>
    execFileSync('git', args, {
      cwd: PAINT,
      env: { ...process.env, GIT_CONFIG_GLOBAL: empty, GIT_CONFIG_NOSYSTEM: '1' },
      stdio: 'pipe',
    })
  writeFileSync(path.join(PAINT, 'hello.py'), "print('hi')\n")
  paintGit('init', '-q', '-b', 'main')
  paintGit('config', 'user.name', 'e2e')
  paintGit('config', 'user.email', 'e2e@example.com')
  paintGit('config', 'commit.gpgsign', 'false')
  paintGit('add', '-A')
  paintGit('commit', '-q', '-m', 'first')
  writeFileSync(path.join(PAINT, 'hello.py'), "print('hi there')\n")
  const made = await page.request.post('/api/projects', { data: { root_path: PAINT }, headers: OWN })
  expect(made.ok()).toBe(true)
  const pid = (await made.json()).id
  expect((await page.request.post('/api/conversations', { data: { project_id: pid }, headers: OWN })).ok()).toBe(true)

  // Once, as it was: git read, the bar opened - and left open.
  await page.goto('about:blank')
  await page.goto(LINK)
  await page.getByLabel('Message', { exact: true }).waitFor()
  const READ = { timeout: 15_000 }
  const strip = page.getByRole('navigation', { name: 'Side bars' })
  await expect(strip.getByRole('button', { name: 'Source Control, 1 changed' })).toBeVisible(READ)
  if ((await strip.getByRole('button').getAttribute('aria-pressed')) !== 'true') await strip.getByRole('button').click()
  const bar = page.getByRole('complementary', { name: 'Source control' })
  const changes = bar.getByRole('region', { name: 'Changes' })
  await expect(changes.getByRole('listitem')).toHaveText(['hello.pyM'], READ)

  // The page opened again with git's two reads - the top bar's and the bar's own - held until the test lets them go.
  const reads = new RegExp(`^/api/projects/${pid}/git(/state)?$`)
  const asked = new Set<string>()
  let release = () => {}
  const released = new Promise<void>(resolve => (release = resolve))
  await page.route(
    url => reads.test(url.pathname),
    async route => {
      asked.add(new URL(route.request().url()).pathname)
      await released
      await route.continue()
    },
  )
  /** Where the message box, the bar and the strip stand. */
  const sides = () =>
    page.evaluate(() => {
      const box = (query: string) => document.querySelector(query)?.getBoundingClientRect()
      const [scm, message, edge] = [box('.scm'), box('[aria-label="Message"]'), box('.scm-strip')]
      return { scm: scm?.left, message: message?.right, strip: edge?.left }
    })
  await page.reload()
  await page.getByLabel('Message', { exact: true }).waitFor()
  // At the first paint: the strip (no count read yet) and the bar's frame, reading - both reads asked at once, the
  // bar's own not after the top bar's. (Waited for while git's reads are held: what comes now came before git answered.)
  await expect(strip).toBeVisible()
  await expect(bar).toBeVisible()
  const before = await sides()
  await expect(strip.getByRole('button', { name: 'Source Control', exact: true })).toHaveAttribute(
    'aria-pressed',
    'true',
  )
  await expect(strip.locator('.scm-count')).toHaveCount(0)
  await expect(bar.getByText('Reading git…')).toBeVisible()
  await expect.poll(() => [...asked].sort()).toEqual([`/api/projects/${pid}/git`, `/api/projects/${pid}/git/state`])
  // Nothing in it to press but its ✕: no file, no Commit, no Sync, no Stage or Discard on what was read before.
  const live = () =>
    bar
      .getByRole('button')
      .evaluateAll(all => all.filter(one => !(one as HTMLButtonElement).disabled).map(one => one.ariaLabel))
  expect(await live()).toEqual(['Close Source Control'])
  await expect(changes).toHaveCount(0)

  // git answers: the lists and the count come in where the frame stood - the page does not narrow.
  release()
  await expect(changes.getByRole('listitem')).toHaveText(['hello.pyM'], READ)
  await expect(strip.getByRole('button', { name: 'Source Control, 1 changed' })).toBeVisible()
  await expect(bar.getByText('Reading git…')).toHaveCount(0)
  expect(await sides()).toEqual(before)
})

// The Orchestrator's git tool, on a repository of its own beside the bar's.
const TOOL_REPO = `${REPO}-tool`
const toolGit = (...args: string[]) =>
  execFileSync('git', args, {
    cwd: TOOL_REPO,
    env: { ...process.env, GIT_CONFIG_GLOBAL: empty, GIT_CONFIG_NOSYSTEM: '1' },
    stdio: 'pipe',
  })
    .toString()
    .trim()

test('the Orchestrator’s git tool: a stage and a commit go at Full auto; a push to main the user’s words do not name is refused, saying why', async ({
  page,
}) => {
  test.setTimeout(120_000)
  for (const folder of [TOOL_REPO, `${TOOL_REPO}-origin.git`]) rmSync(folder, { recursive: true, force: true })
  mkdirSync(TOOL_REPO, { recursive: true })
  writeFileSync(empty, '')
  writeFileSync(path.join(TOOL_REPO, 'hello.py'), "print('hi')\n")
  toolGit('init', '-q', '-b', 'main')
  toolGit('config', 'user.name', 'e2e')
  toolGit('config', 'user.email', 'e2e@example.com')
  toolGit('config', 'commit.gpgsign', 'false')
  toolGit('add', '-A')
  toolGit('commit', '-q', '-m', 'first')
  toolGit('init', '-q', '--bare', '-b', 'main', `${TOOL_REPO}-origin.git`)
  toolGit('remote', 'add', 'origin', `${TOOL_REPO}-origin.git`)
  toolGit('push', '-q', '-u', 'origin', 'main')
  writeFileSync(path.join(TOOL_REPO, 'hello.py'), "print('hi there')\n")

  const made = await page.request.post('/api/projects', { data: { root_path: TOOL_REPO }, headers: OWN })
  expect(made.ok()).toBe(true)
  const pid = (await made.json()).id
  const chatMade = await page.request.post('/api/conversations', { data: { project_id: pid }, headers: OWN })
  const cid = (await chatMade.json()).id
  await leadWritesTiles(page.request, true)
  expect(
    (await page.request.patch(`/api/conversations/${cid}`, { data: { plan_first: false }, headers: OWN })).ok(),
  ).toBe(true)
  // The fake model given the Fast tier: the judge model the push question is asked of (as 109 does), put back after.
  const local = (await (await page.request.get('/api/providers')).json()).find(
    (p: { name: string }) => p.name === 'Local',
  )
  const tiered = local.models.map((m: { name: string; tier: string | null }) =>
    m.name === 'fake-qwen' ? { ...m, tier: 'fast' } : m,
  )
  const withTier = [
    ...tiered,
    ...(tiered.some((m: { name: string }) => m.name === 'fake-qwen') ? [] : [{ name: 'fake-qwen', tier: 'fast' }]),
  ]
  expect(
    (await page.request.patch(`/api/providers/${local.id}`, { headers: OWN, data: { models: withTier } })).ok(),
  ).toBe(true)
  try {
    await page.goto('about:blank')
    await page.goto(LINK)
    await page.getByLabel('Message', { exact: true }).waitFor()
    await page.getByLabel('Message', { exact: true }).fill('k-git-araci: commit what changed and push it')
    await page.getByRole('button', { name: 'Send', exact: true }).click()

    // At Full auto, the one level since 0.2.1, `stage` and `commit` go without a card (ordinary local git).
    const chat = page.getByRole('region', { name: 'Chat' })
    const WAIT = { timeout: 20_000 }
    // The push would go to main: the push question (0.2.1, no card - Full auto's judge's switch does not touch it) is told
    // so, and its judge reads "push it" as no ask for main - refused, its row saying why, with the line KOLONİ wrote.
    // Nothing waits, so the turn ends at once: its calls fold into one line that says what was refused; opened, the rows.
    // (opened until both rows are in sight: a live line is open, and folds as its turn ends)
    const line = chat.getByRole('button', { name: /refused by the judge/ })
    await expect(async () => {
      if ((await line.getAttribute('aria-expanded', { timeout: 1000 })) === 'false') await line.click()
      await expect(chat.getByText("git commit -m 'Say hi there'").first()).toBeVisible({ timeout: 1000 })
      await expect(chat.getByText('git push origin main').first()).toBeVisible({ timeout: 1000 })
    }).toPass(WAIT)
    expect(toolGit('log', '-1', '--format=%s|%an')).toBe('Say hi there|e2e')
    await expect
      .poll(async () => {
        const commands = (await (await page.request.get(`/api/conversations/${cid}`)).json()).commands
        const push = commands.find((one: { command: string }) => one.command === 'git push origin main')
        return push ? `${push.status}: ${push.judged?.why}` : ''
      }, WAIT)
      .toBe("refused: KOLONİ's judge found no sentence of the user's asking for this push")
    await seeRow(chat, chat.getByText('the push to main is yours to decide'))
    expect(
      execFileSync('git', ['rev-parse', 'main'], { cwd: `${TOOL_REPO}-origin.git` })
        .toString()
        .trim(),
    ).toBe(toolGit('rev-parse', 'HEAD~1'))
  } finally {
    expect(
      (await page.request.patch(`/api/providers/${local.id}`, { headers: OWN, data: { models: local.models } })).ok(),
    ).toBe(true)
  }
})
