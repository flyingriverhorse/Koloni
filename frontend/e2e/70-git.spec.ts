import { execFileSync } from 'node:child_process'
import { mkdirSync, rmSync, writeFileSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import type { Locator, Page } from '@playwright/test'
import { expect, test } from './fixtures'
import { contrasts, LINK, OWN, putAppBack } from './helpers'
import { APP_PORT } from './paths.mjs'

// (The app's settings outlive the spec - 0.1.11: it opens no fresh chat, so it starts from the defaults too, not from
// what the spec before left; what it changed is put back for the specs after it.)
test.beforeAll(async ({ request }) => putAppBack(request))
test.afterAll(async ({ request }) => putAppBack(request))

test.use({ viewport: { width: 1440, height: 900 } })

// A project that is a git repository of its own (slice 70), in a folder of the e2e's outside the checkout: a project
// may not be in KOLONİ's own code (as OUTSIDE_DIR in paths.mjs).
const REPO = path.join(os.tmpdir(), `koloni-e2e-git70-${APP_PORT}`)
const SHOTS = path.join(os.tmpdir(), 'koloni-docs', 'g70-shots')
// (Nothing of the user's own git settings - a signing key, a hook - in these commits.)
const empty = `${REPO}.gitconfig`
const git = (...args: string[]) =>
  execFileSync(
    'git',
    ['-c', 'user.email=e2e@example.com', '-c', 'user.name=e2e', '-c', 'commit.gpgsign=false', ...args],
    {
      cwd: REPO,
      env: { ...process.env, GIT_CONFIG_GLOBAL: empty, GIT_CONFIG_NOSYSTEM: '1' },
      stdio: 'pipe',
    },
  ).toString()

test.beforeAll(() => {
  rmSync(REPO, { recursive: true, force: true })
  mkdirSync(REPO, { recursive: true })
  writeFileSync(empty, '')
  writeFileSync(path.join(REPO, 'hello.py'), "print('hi')\n")
  git('init', '-q', '-b', 'main')
  git('add', '-A')
  git('commit', '-q', '-m', 'first')
  // A branch already in main, and one with a save of its own.
  git('branch', 'docs')
  git('switch', '-q', '-c', 'spike')
  writeFileSync(path.join(REPO, 'spike.txt'), 'spike\n')
  git('add', 'spike.txt')
  git('commit', '-q', '-m', 'spike')
  git('switch', '-q', 'main')
  writeFileSync(path.join(REPO, 'hello.py'), "print('hi there')\n") // changed, not committed
  mkdirSync(SHOTS, { recursive: true })
})

/** Light and dark, as the theme button sets them (`applyTheme`) - without a click, which would close an open map. */
async function both(page: Page, target: Locator | Page, name: string) {
  await target.screenshot({ path: path.join(SHOTS, `${name}-light.png`) })
  await page.evaluate(() => document.documentElement.classList.add('dark'))
  await target.screenshot({ path: path.join(SHOTS, `${name}-dark.png`) })
  await page.evaluate(() => document.documentElement.classList.remove('dark'))
}

test('the project’s git in the top bar, its branch picker, where the work is in the Source Control bar, a copy’s way back to main, and a branch switched in a turn', async ({
  page,
}) => {
  test.setTimeout(120_000)
  const made = await page.request.post('/api/projects', { data: { root_path: REPO }, headers: OWN })
  expect(made.ok()).toBe(true)
  const pid = (await made.json()).id
  const conversation = await page.request.post('/api/conversations', { data: { project_id: pid }, headers: OWN })
  const cid = (await conversation.json()).id
  // (The Lead writes itself: the project's, every chat's - tek-ev. A touch makes this chat the one opened.)
  expect(
    (
      await page.request.patch('/api/settings', {
        data: { lead_work: 'itself', spawn_approval: 'always' },
        headers: OWN,
      })
    ).ok(),
  ).toBe(true)
  expect(
    (await page.request.patch(`/api/conversations/${cid}`, { data: { plan_first: false }, headers: OWN })).ok(),
  ).toBe(true)
  await page.goto('about:blank')
  await page.goto(LINK)
  await page.getByLabel('Message', { exact: true }).waitFor()

  // The top bar: the branch and what is not committed, read with git.
  // (What waits on git's read waits longer: the server gives git up to 5 s, LOOK_SECONDS - under load one read took 4.7 s
  // - and an open map reads again 3 s after each answer.)
  const READ = { timeout: 15_000 }
  const bar = page.locator('.topbar')
  const status = page.getByRole('button', { name: '⑂ main · 1 changed' })
  await expect(status).toBeVisible(READ)

  await page.getByLabel('Message', { exact: true }).fill('two coders in their own copies, in git')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  const chat = page.getByRole('region', { name: 'Chat' })
  for (const _ of [1, 2]) await chat.getByRole('button', { name: 'Open agent' }).first().click()
  // Coder 2 is done and its card waits; Coder is still at work on its branch (0.1.14: each on a branch of its own).
  await expect(chat.getByText(/^Merge koloni\/coder-2-[0-9a-f]{6} into main\? · 1 file$/)).toBeVisible({
    timeout: 15_000,
  })

  // Where the work is, in the Source Control bar (0.1.11; it was the top bar's map): the agents' copies of this chat
  // and the other branches, each a section folded until asked for - with its count and a line - and in words once opened.
  await page
    .getByRole('navigation', { name: 'Side bars' })
    .getByRole('button', { name: 'Source Control, 1 changed' })
    .click()
  const map = page.getByRole('complementary', { name: 'Source control' })
  await expect(map).toBeVisible()
  const copies = map.getByRole('group', { name: 'Agents’ copies' })
  const others = map.getByRole('group', { name: 'Branches' })
  // (0.1.14: a finished agent's copy is kept on its card at once - "kept", with Look to its card.)
  await expect(copies.locator('summary')).toHaveText(/^Agents’ copies2Coder · working · Coder 2 · kept/, READ)
  // (either order: the two branches' commits may share a second, and then their order is not the test's to say)
  // (and the two Coders' own, koloni/… - 0.1.14: each works on a branch of its own)
  await expect(others.locator('summary')).toHaveText(/^Branches4/)
  for (const one of ['docs', 'spike', 'koloni/coder-2-', 'koloni/coder-'])
    await expect(others.locator('summary')).toContainText(one)
  await expect(map.locator('.git-row').first()).toBeHidden()
  await copies.locator('summary').click()
  await others.locator('summary').click()
  const row = (what: string | RegExp) => map.locator('.git-row', { hasText: what })
  await expect(row(/^Coder · working/)).toContainText('1 file so far')
  await expect(row(/^Coder · /)).toContainText('waits on its card when it finishes')
  await expect(row(/^Coder 2 · /)).toContainText('kept')
  await expect(row(/^Coder 2 · /)).toContainText('goes in only once it is taken in')
  await expect(row(/^Coder 2 · /).getByRole('button', { name: 'Look' })).toBeVisible()
  await expect(row('Branch spike')).toContainText('not joined')
  await expect(row('Branch spike')).toContainText('1 commit ahead of main')
  await expect(row('Branch spike')).toContainText('nobody said where it goes')
  await expect(row('Branch docs')).toContainText('joined ✓')
  await expect(map.getByRole('region', { name: 'Changes' }).getByRole('listitem')).toHaveText(['hello.pyM'])
  // K-dallar: each branch with its last commit; no switch while a coder works in the project.
  await expect(row('Branch spike')).toContainText(/[0-9a-f]{7} spike · /)
  await expect(others).toContainText("Can't switch branches now: Coder is at work — wait for the answer to end.", READ)
  await expect(row('Branch spike').getByRole('button', { name: 'Switch to' })).toBeDisabled()
  await both(page, map, 'map')
  // Every word of it stands out from what it is on, light and dark (contrast 4.5 or more).
  for (const dark of [false, true]) {
    await page.evaluate(on => document.documentElement.classList.toggle('dark', on), dark)
    await expect.poll(async () => (await map.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
  }
  await page.evaluate(() => document.documentElement.classList.remove('dark'))
  await both(page, bar, 'top-bar')

  // The top bar's git button opens the branch picker alone: a field, New branch, the local branches - the one the
  // project is on marked; no switch while a coder works in the project, and each row says why.
  await status.click()
  const picker = page.getByRole('dialog', { name: 'Switch to a branch' })
  await expect(picker.getByRole('combobox', { name: 'Switch to a branch' })).toBeFocused()
  // (The other two as the server lists them, the latest committed to first: spike, or - their commits in one second -
  // docs, by name; either order, as Branches above, and each of them once.)
  const DOCS = /^docs[0-9a-f]{7} · .* ago$/
  const SPIKE = /^spike1 ahead · [0-9a-f]{7} · .* ago$/
  const either = new RegExp(`${DOCS.source}|${SPIKE.source}`)
  // (and the two Coders' own koloni/… branches, 0.1.14)
  const KOLONI = /^koloni\/coder-/
  await expect(picker.getByRole('option')).toHaveText([
    '+ New branch…',
    /^main[0-9a-f]{7} · .* ago · 1 changed$/,
    new RegExp(`${either.source}|${KOLONI.source}`),
    new RegExp(`${either.source}|${KOLONI.source}`),
    new RegExp(`${either.source}|${KOLONI.source}`),
    new RegExp(`${either.source}|${KOLONI.source}`),
  ])
  await expect(picker.getByRole('option').filter({ hasText: KOLONI })).toHaveCount(2)
  for (const one of [DOCS, SPIKE]) await expect(picker.getByRole('option').filter({ hasText: one })).toHaveCount(1)
  await expect(picker.getByRole('option', { name: /^main/ })).toHaveAttribute('aria-current', 'true')
  await expect(picker).toContainText("Can't switch branches now: Coder is at work — wait for the answer to end.", READ)
  for (const name of [/New branch/, /^spike/]) {
    await expect(picker.getByRole('option', { name })).toHaveAttribute('aria-disabled', 'true')
    await expect(picker.getByRole('option', { name })).toHaveAttribute(
      'title',
      'Coder is at work — wait for the answer to end',
    )
  }
  await expect(picker.getByRole('button')).toHaveCount(0)
  await expect(page.getByText('Where the work is')).toHaveCount(0)
  // The arrows move among its rows, typing filters them; Enter on one that cannot be switched to does nothing.
  await page.keyboard.type('sp')
  await expect(picker.getByRole('option')).toHaveText([/^spike/])
  await expect(picker.getByRole('option', { name: /^spike/ })).toHaveAttribute('aria-selected', 'true')
  await page.keyboard.press('Enter')
  await expect(picker).toBeVisible()
  await both(page, picker, 'picker')
  for (const dark of [false, true]) {
    await page.evaluate(on => document.documentElement.classList.toggle('dark', on), dark)
    await expect.poll(async () => (await picker.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
  }
  await page.evaluate(() => document.documentElement.classList.remove('dark'))
  await page.keyboard.press('Escape')
  await expect(picker).toBeHidden()
  await expect(status).toBeFocused()
  // In a narrow window the bar lies over the page: Look in it closes it first - the inspector it opens is in sight.
  const inspector = page.getByRole('complementary', { name: 'Inspector' })
  await page.setViewportSize({ width: 1100, height: 900 })
  await row(/^Coder 2 · /)
    .getByRole('button', { name: 'Look' })
    .click()
  await expect(map).toBeHidden()
  await expect(inspector).toBeVisible()
  await expect(inspector).toContainText('Coder 2')
  // (the focus on the strip's button, not lost with the bar)
  await expect(page.getByRole('navigation', { name: 'Side bars' }).getByRole('button')).toBeFocused()
  await page.setViewportSize({ width: 1440, height: 900 })

  // The agent window: its working copy so far, its diff in the Workspace.
  await page
    .locator('.react-flow__node-agent')
    .filter({ has: page.locator('.node-title', { hasText: /^Coder$/ }) })
    .locator('.node-head')
    .click()
  // (each Coder's file, in its own copy - its window says)
  for (const name of [/^Coder$/, /^Coder 2$/])
    await expect(
      page.locator('.react-flow__node-agent').filter({ has: page.locator('.node-title', { hasText: name }) }),
    ).toContainText('1 file')
  // In a narrow window the inspector lies over the page - beside Source Control's strip, not over it: the strip's
  // button can still be pressed.
  await page.setViewportSize({ width: 1100, height: 900 })
  // (Polled: the inspector slides in - 160 ms - and is measured where it comes to rest.)
  await expect
    .poll(() =>
      page.evaluate(() => {
        const box = (query: string) => document.querySelector(query)?.getBoundingClientRect()
        const [over, strip] = [box('.inspector'), box('.scm-strip')]
        const position = getComputedStyle(document.querySelector('.inspector') as Element).position
        return { position, beside: over?.right === strip?.left, edge: strip?.right }
      }),
    )
    .toEqual({ position: 'absolute', beside: true, edge: 1100 })
  const stripButton = page
    .getByRole('navigation', { name: 'Side bars' })
    .getByRole('button', { name: /^Source Control/ })
  await stripButton.click()
  await expect(stripButton).toHaveAttribute('aria-pressed', 'true')
  await stripButton.click()
  await expect(stripButton).toHaveAttribute('aria-pressed', 'false')
  await page.setViewportSize({ width: 1440, height: 900 })
  await inspector.getByRole('button', { name: 'Open window' }).click()
  const own = page.getByRole('region', { name: 'Agent window' })
  const copy = own.locator('.working-copy')
  await expect(copy).toContainText('Working copy: 1 file changed +1 −0')
  await both(page, own, 'agent-window')
  await copy.getByRole('button', { name: 'See changes' }).click()
  const files = page.getByRole('region', { name: 'Workspace' })
  await expect(files.getByRole('tab', { name: /Coder's copy/ })).toBeVisible()
  await expect(files.getByRole('region', { name: 'alpha.txt' })).toContainText('alpha')
  await files.getByRole('button', { name: 'Close workspace' }).click()

  // A branch switched while the turn works is said in the chat at its end, with the way to the map.
  git('switch', '-q', '-c', 'fix-login')
  // (Each Coder's branch was made from main, and its card merges into main: both are discarded here.)
  await chat.getByRole('button', { name: 'Discard' }).click()
  await expect(chat.getByText(/^Merge koloni\/coder-[0-9a-f]{6} into main\? · 1 file$/)).toBeVisible({
    timeout: 40_000,
  })
  await chat.getByRole('button', { name: 'Discard' }).click()
  const said = chat.locator('.git-said')
  await expect(said).toContainText(
    'The project was switched to branch fix-login during this answer (it was on main). Not reported.',
    { timeout: 15_000 },
  )
  await both(page, said, 'chat-warning')
  // (Show git: the Source Control bar opens, where the work is)
  await said.getByRole('button', { name: 'Show git' }).click()
  await expect(map).toBeVisible()
  await expect(page.getByRole('button', { name: /^⑂ fix-login/ })).toBeVisible(READ)
  await expect(map.locator('.scm-branch')).toContainText('fix-login', READ)
  await others.locator('summary').click()
  await expect(row('Branch main')).toContainText('joined ✓', READ)
  // K-dallar: what is not committed keeps the branch where it is; Look reads another one read only, from git.
  await expect(others).toContainText(/Can't switch branches now: \d+ files? changed, not saved in git/, READ)
  await row('Branch spike').getByRole('button', { name: 'Look' }).click()
  const looked = page.getByRole('region', { name: 'Workspace' })
  // (Beside the open bar the Workspace is narrow, and a narrow one folds its tree - where the branch is said - behind
  // Show files: the bar closed, it has its room.)
  await map.getByRole('button', { name: 'Close Source Control' }).click()
  await expect(looked).toContainText('spike · read only')
  await looked.getByRole('treeitem', { name: 'spike.txt' }).click()
  await expect(looked.locator('.diff-text').first()).toHaveText('spike')
  await looked.getByRole('button', { name: 'Back to the project' }).click()
  await expect(looked.getByRole('treeitem', { name: 'spike.txt' })).toBeHidden()
  git('switch', '-q', 'main')
})
