import { execFileSync } from 'node:child_process'
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { expect, test } from './fixtures'
import { contrasts, level, LINK, OWN } from './helpers'
import { APP_PORT } from './paths.mjs'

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

  // Stash: what changed is set aside - listed under Stashes with what git says of it - and Pop brings it back.
  // (the bar sends no message of its own: git's "WIP on main: …" is the one listed)
  await bar.locator('.scm-commit summary').click()
  await bar.getByRole('button', { name: 'Stash changes' }).click()
  const stashes = bar.getByRole('region', { name: 'Stashes' })
  await expect(stashes.getByRole('listitem')).toHaveText([/^WIP on main: [0-9a-f]{7,} first/], READ)
  await expect(changes.getByRole('listitem')).toHaveText(['.envsecret · diff hiddenU', 'notes.mdU'])
  // (as the last commit has it - in the line endings the server's git writes on this machine)
  expect(readFileSync(path.join(REPO, 'hello.py'), 'utf8')).toMatch(/^print\('hi'\)\r?\n$/)
  await stashes.getByRole('button', { name: /^Pop the stash/ }).click()
  await expect(changes.getByRole('listitem')).toHaveText(['.envsecret · diff hiddenU', 'hello.pyM', 'notes.mdU'], READ)
  await expect(stashes).toHaveCount(0)
  expect(git('stash', 'list')).toBe('')
  expect(readFileSync(path.join(REPO, 'hello.py'), 'utf8')).toMatch(/^print\('hi there'\)\r?\n$/)
  // (More folded again, as it was)
  await bar.locator('.scm-commit summary').click()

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
  const [diffBox, barBox] = [await workspace.boundingBox(), await bar.boundingBox()]
  expect(diffBox?.width).toBeGreaterThan(barBox?.width as number)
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
  await bar.locator('.scm-commit summary').click()
  await bar.getByRole('checkbox', { name: 'Sign off (Signed-off-by)' }).check()
  await bar.locator('.scm-commit summary').click()
  await expect(bar.getByRole('button', { name: 'Commit 1 staged · signed off' })).toBeEnabled()
  await message.press('Control+Enter')
  await expect(staged).toHaveCount(0)
  await expect(message).toHaveValue('')
  expect(git('log', '-1', '--format=%s|%an')).toBe('Say hi there|e2e')
  expect(git('log', '-1', '--format=%B')).toMatch(/^Signed-off-by: e2e <e2e@example\.com>$/m)
  expect(git('show', '--name-only', '--format=', 'HEAD')).toBe('hello.py')
  await expect(bar.getByRole('button', { name: 'Sync Changes ↑1 ↓0' })).toBeVisible(READ)
  // History, opened: the branch's last commits, newest first - the one just made on top.
  await bar.locator('.scm-history summary').click()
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

  // One commit ahead of origin: Push, under More, says so, and asks once more before main - not now, nothing is sent.
  await expect(bar.locator('.scm-branch')).toContainText('↑1 ↓0 · origin/main')
  await bar.locator('.scm-commit summary').click()
  await bar.getByRole('button', { name: 'Push ↑1' }).click()
  const toMain = bar.getByRole('alertdialog')
  await expect(toMain).toContainText('Push straight to main on origin?')
  await toMain.getByRole('button', { name: 'Not now' }).click()
  expect(git('rev-parse', 'origin/main')).toBe(git('rev-parse', 'HEAD~1'))
  await bar.getByRole('button', { name: 'Fetch' }).click()
  await expect(bar.getByRole('status')).toBeVisible()
  await bar.locator('.scm-commit summary').click()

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

  // Undo the commit: its change is staged again.
  await bar.getByText('More').click()
  await bar.getByRole('button', { name: 'Undo last commit' }).click()
  await expect(bar.getByRole('region', { name: 'Staged changes' }).getByRole('listitem')).toHaveText([/^hello\.pyM/])
  expect(git('log', '-1', '--format=%s')).toBe('first')
  await expect(history.first()).toContainText('first', READ)
  await bar.getByText('More').click()

  // Sync Changes: made again and one ahead, it pushes - asked once more before main, and sent with the yes.
  await message.fill('Say hi there')
  await message.press('Control+Enter')
  const sync = bar.getByRole('button', { name: 'Sync Changes ↑1 ↓0' })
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
  // The remote moves on (another clone pushes): fetched, one behind - Sync pulls it, a plain step forward.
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
  await bar.getByText('More').click()
  await bar.getByRole('button', { name: 'Fetch' }).click()
  await bar.getByText('More').click()
  await bar.getByRole('button', { name: 'Sync Changes ↑0 ↓1' }).click({ timeout: READ.timeout })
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

test('the Orchestrator’s git tool: each action a card with the line KOLONİ wrote; a push to main is yours to refuse', async ({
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
  expect((await page.request.patch(`/api/projects/${pid}`, { data: { lead_work: 'itself' }, headers: OWN })).ok()).toBe(
    true,
  )
  expect(
    (await page.request.patch(`/api/conversations/${cid}`, { data: { plan_first: false }, headers: OWN })).ok(),
  ).toBe(true)
  await page.goto('about:blank')
  await page.goto(LINK)
  await page.getByLabel('Message', { exact: true }).waitFor()
  await level(page, 'ask')
  await page.getByLabel('Message', { exact: true }).fill('k-git-araci: commit what changed and push it')
  await page.getByRole('button', { name: 'Send', exact: true }).click()

  // At Ask each action that changes something waits on a card, with the command line KOLONİ wrote for it.
  const chat = page.getByRole('region', { name: 'Chat' })
  const WAIT = { timeout: 20_000 }
  await expect(chat.getByText('git add -- hello.py').first()).toBeVisible(WAIT)
  expect(toolGit('diff', '--cached', '--name-only')).toBe('') // (nothing is done before the yes)
  await chat.getByRole('button', { name: 'Run once' }).click()
  await expect(chat.getByText("git commit -m 'Say hi there'").first()).toBeVisible(WAIT)
  await chat.getByRole('button', { name: 'Run once' }).click()
  // The push would go to main: asked about, and refused here.
  await expect(chat.getByText('git push origin main').first()).toBeVisible(WAIT)
  expect(toolGit('log', '-1', '--format=%s|%an')).toBe('Say hi there|e2e')
  await chat.getByRole('button', { name: 'Reject' }).click()
  await expect(chat.getByText('the push to main is yours to decide')).toBeVisible(WAIT)
  expect(toolGit('rev-parse', 'origin/main')).toBe(toolGit('rev-parse', 'HEAD~1'))
  expect(
    execFileSync('git', ['rev-parse', 'main'], { cwd: `${TOOL_REPO}-origin.git` })
      .toString()
      .trim(),
  ).toBe(toolGit('rev-parse', 'HEAD~1'))
})
