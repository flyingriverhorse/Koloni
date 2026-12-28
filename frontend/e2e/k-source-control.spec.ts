import { execFileSync } from 'node:child_process'
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import type { Page } from '@playwright/test'
import { expect, test } from './fixtures'
import { contrasts, leadWritesTiles, LINK, OWN, putAppBack, seeRow } from './helpers'
import { APP_PORT } from './paths.mjs'

// (The app's settings outlive the spec - 0.1.11: it opens no fresh chat, so it starts from the defaults too, not from
// what the spec before left; what it changed is put back for the specs after it.)
test.beforeAll(async ({ request }) => putAppBack(request))
test.afterAll(async ({ request }) => putAppBack(request))

test.use({ viewport: { width: 1440, height: 900 } })

// Source control in its two places - the small window beside the canvas and the full page over it -, on repositories of
// its own in a folder of the e2e's outside the checkout (as 70-git has it). Real git, a remote that is a folder on this
// machine; no model is asked anything.
const REPO = path.join(os.tmpdir(), `koloni-e2e-scm-${APP_PORT}`)
const SHOTS = path.join(os.tmpdir(), 'koloni-docs', 'scm-shots')
const empty = `${REPO}.gitconfig`
const ENV = { ...process.env, GIT_CONFIG_GLOBAL: empty, GIT_CONFIG_NOSYSTEM: '1' }
/** git, in a folder. */
const gitIn =
  (cwd: string) =>
  (...args: string[]) =>
    execFileSync('git', args, { cwd, env: ENV, stdio: 'pipe' }).toString().trim()
// (What waits on git's read waits longer: the server gives git up to 5 s.)
const READ = { timeout: 15_000 }

test.beforeAll(() => {
  mkdirSync(SHOTS, { recursive: true })
  writeFileSync(empty, '')
})

/** A repository on main with a first commit of these files - with its own identity: the server's git may know none. */
function repository(folder: string, files: Record<string, string>) {
  rmSync(folder, { recursive: true, force: true })
  mkdirSync(folder, { recursive: true })
  const git = gitIn(folder)
  git('init', '-q', '-b', 'main')
  git('config', 'user.name', 'e2e')
  git('config', 'user.email', 'e2e@example.com')
  git('config', 'commit.gpgsign', 'false')
  put(folder, files)
  git('add', '-A')
  git('commit', '-q', '-m', 'first')
  return git
}

function put(folder: string, files: Record<string, string>) {
  for (const [name, text] of Object.entries(files)) {
    mkdirSync(path.dirname(path.join(folder, name)), { recursive: true })
    writeFileSync(path.join(folder, name), text)
  }
}

/** A bare repository beside it, as its remote `origin`: main sent there, and followed. */
function withOrigin(folder: string) {
  const origin = `${folder}-origin.git`
  rmSync(origin, { recursive: true, force: true })
  const git = gitIn(folder)
  git('init', '-q', '--bare', '-b', 'main', origin)
  git('remote', 'add', 'origin', origin)
  git('push', '-q', '-u', 'origin', 'main')
  return origin
}

/** Somebody else sends a commit to the remote. */
function fromElsewhere(origin: string, file: string, text: string, branch = 'main') {
  const other = `${origin}-other`
  rmSync(other, { recursive: true, force: true })
  execFileSync('git', ['clone', '-q', '-b', branch, origin, other], { env: ENV, stdio: 'pipe' })
  const git = gitIn(other)
  git('config', 'user.name', 'someone')
  git('config', 'user.email', 'someone@example.com')
  git('config', 'commit.gpgsign', 'false')
  put(other, { [file]: text })
  git('add', '-A')
  git('commit', '-q', '-m', 'From elsewhere')
  git('push', '-q', 'origin', branch)
  rmSync(other, { recursive: true, force: true })
}

/** The folder as the newest project with a chat, and the page opened on it. */
async function openProject(page: Page, folder: string) {
  const made = await page.request.post('/api/projects', { data: { root_path: folder }, headers: OWN })
  expect(made.ok()).toBe(true)
  const pid: string = (await made.json()).id
  expect((await page.request.post('/api/conversations', { data: { project_id: pid }, headers: OWN })).ok()).toBe(true)
  await page.goto('about:blank')
  await page.goto(LINK)
  await page.getByLabel('Message', { exact: true }).waitFor()
  return pid
}

/** The Changes button, the small window it opens and the full page. */
const places = (page: Page) => ({
  opener: page.locator('.canvas-row').getByRole('button', { name: /^Changes: Source Control/ }),
  small: page.getByRole('complementary', { name: 'Source control' }),
  full: page.getByRole('region', { name: 'Source control', exact: true }),
  composer: page.getByLabel('Message', { exact: true }),
})

/** The small window, opened if it was left closed. */
async function openSmall(page: Page) {
  const { opener, small } = places(page)
  await expect(opener).toBeVisible(READ)
  if ((await opener.getAttribute('aria-pressed')) !== 'true') await opener.click()
  await expect(small).toBeVisible()
  return small
}

/** Every text in it stands out from what it is on, in both themes (contrast 4.5 or more) - and a picture of each. */
async function readable(page: Page, query: string, name: string) {
  await page.mouse.move(2, 2)
  for (const theme of ['dark', 'light']) {
    await page.evaluate(on => document.documentElement.classList.toggle('dark', on), theme === 'dark')
    const pieces = await page.locator(query).evaluate(contrasts)
    expect(pieces.length, name).toBeGreaterThan(0)
    expect(
      pieces.filter(piece => piece.ratio < 4.5),
      `${name}, ${theme}`,
    ).toEqual([])
    await page.screenshot({ path: path.join(SHOTS, `${name}-${theme}.png`) })
  }
}

/** A line wider than any card: it scrolls in its own box. */
const LONG = 'half of what it is given, and never more than that; '.repeat(5)

/** Nothing scrolls sideways once it is laid out: the page, nor this part of it. What does is named with what reaches out. */
async function fits(page: Page, query: string, at: string) {
  const wide = () =>
    page.evaluate(
      q =>
        [document.documentElement, ...document.querySelectorAll(q)]
          .filter(one => one.scrollWidth > one.clientWidth)
          .map(one => {
            const right = one.getBoundingClientRect().left + one.clientWidth
            const out = [...one.querySelectorAll('*')].filter(part => part.getBoundingClientRect().right > right + 1)
            const named = out.map(
              part => `${part.getAttribute('class') ?? part.tagName} "${part.textContent?.slice(0, 40)}"`,
            )
            return `${one.className || one.tagName}: ${one.scrollWidth} in ${one.clientWidth} - ${named.slice(-3).join(', ')}`
          }),
      query,
    )
  await expect.poll(wide, { message: at, timeout: 3000 }).toEqual([])
}

/** A button that sends takes a press only a moment after its words changed (`SendAct`). */
const turned = (page: Page) => page.waitForTimeout(800)

test('the usual, in the small window: tick, a secret asked about, say, commit, push, and pull what is new there', async ({
  page,
}) => {
  test.setTimeout(120_000)
  const git = repository(REPO, { 'hello.py': "print('hi')\n" })
  const origin = withOrigin(REPO)
  put(REPO, { 'hello.py': "print('hi there')\n", 'notes.md': 'a note\n', '.env': 'TOKEN=made-up-for-the-test\n' })
  const pid = await openProject(page, REPO)
  // A request that does not say it is from the app's own page - a command an agent runs - ticks nothing.
  const unasked = await page.request.post(`/api/projects/${pid}/git/stage`, { data: { paths: ['hello.py'] } })
  expect(unasked.status()).toBe(403)

  // Changes, at the right end of the canvas's row, with how many files changed; by the keyboard, it opens the window.
  const { opener, small, full, composer } = places(page)
  await expect(opener).toHaveAccessibleName('Changes: Source Control, 3 changed', READ)
  await expect(opener).toHaveAttribute('aria-pressed', 'false')
  await opener.focus()
  await page.keyboard.press('Enter')
  await expect(opener).toHaveAttribute('aria-pressed', 'true')
  const files = small.getByRole('region', { name: 'Changed files' })
  const rows = files.getByRole('listitem')
  await expect(rows).toHaveText(['.enva secret: never shownnew', 'hello.pychanged', 'notes.mdnew'], READ)
  await expect(small.getByRole('button', { name: 'main', exact: true })).toBeVisible()
  // Beside the chat, under the row, at the edge: over nothing.
  const box = async (query: string) => (await page.locator(query).boundingBox())!
  const [window, chat, row] = [await box('.scm'), await box('.chat'), await box('.canvas-row')]
  expect(window.x + window.width).toBe(1440)
  expect(window.y).toBeGreaterThanOrEqual(row.y + row.height)
  expect(chat.x + chat.width).toBeLessThanOrEqual(window.x)

  // Tick all leaves the secret out, and says so; ticked alone, it is asked about - and left out, it stays out.
  await small.getByRole('button', { name: 'Tick all' }).click()
  const tick = (file: string) => small.getByRole('checkbox', { name: `${file} in the next commit` })
  await expect(tick('hello.py')).toBeChecked()
  await expect(tick('notes.md')).toBeChecked()
  await expect(tick('.env')).not.toBeChecked()
  await expect(small.getByRole('status')).toContainText('.env')
  await tick('.env').click()
  const asked = small.getByRole('alertdialog')
  await expect(asked).toContainText('.env may hold a secret (by its name')
  await asked.getByRole('button', { name: 'Leave it out' }).click()
  await expect(asked).toHaveCount(0)
  expect(git('diff', '--cached', '--name-only')).toBe('hello.py\nnotes.md')
  await tick('notes.md').click()
  await expect(tick('notes.md')).not.toBeChecked()

  // Committed without a message: the box is asked for. "Write it for me" writes a request into the chat's own box.
  const commit = small.getByRole('button', { name: 'Commit 1 file' })
  const message = small.getByRole('textbox', { name: 'Commit message' })
  await commit.click()
  await expect(message).toBeFocused()
  await expect(small.getByText('Write what the commit is about first.')).toBeVisible()
  await small.getByRole('button', { name: 'Write it for me' }).click()
  await expect(composer).toBeFocused()
  await expect(composer).toHaveValue(/^Look at what is staged and commit it/)
  await expect(small.getByRole('status')).toContainText('Written into the chat’s message box.')
  await composer.fill('')
  await message.fill('Say hi there')
  await expect(small.getByText('Write what the commit is about first.')).toHaveCount(0)
  await readable(page, '.scm', 'small-usual')
  await message.press('Control+Enter')
  await expect(rows).toHaveCount(2, READ)
  await expect(message).toHaveValue('')
  expect(git('log', '-1', '--format=%s|%an')).toBe('Say hi there|e2e')
  expect(git('show', '--name-only', '--format=', 'HEAD')).toBe('hello.py')

  // One waits to be sent: Push, and before main it is asked once more - not now, and nothing is sent.
  const push = small.getByRole('button', { name: 'Push 1 commit' })
  await expect(push).toBeVisible(READ)
  await turned(page)
  await push.click()
  const toMain = small.getByRole('alertdialog')
  await expect(toMain).toContainText('main on origin')
  await toMain.getByRole('button', { name: 'Not now' }).click()
  expect(gitIn(origin)('rev-parse', 'main')).toBe(git('rev-parse', 'HEAD~1'))
  // With something ticked, the big button commits - and Push stands beside it.
  await tick('notes.md').click()
  await expect(small.getByRole('button', { name: 'Commit 1 file' })).toBeVisible()
  await expect(small.getByRole('button', { name: 'Push 1', exact: true })).toBeVisible()
  await tick('notes.md').click()
  await expect(push).toBeVisible(READ)
  await turned(page)
  await push.click()
  // A double click on it, where a file of the list may come to stand under the pointer: not opened, and one push is sent.
  const sent: string[] = []
  page.on('request', one => {
    if (one.url().endsWith('/git/push')) sent.push(one.postData() ?? '')
  })
  const yes = (await small.getByRole('alertdialog').getByRole('button', { name: 'Push to main' }).boundingBox())!
  const [x, y] = [yes.x + yes.width / 2, yes.y + yes.height / 2]
  await page.mouse.dblclick(x, y, { delay: 40 })
  await expect(push).toHaveCount(0, READ)
  await expect(full).toHaveCount(0)
  await expect(small).toBeVisible()
  expect(sent).toHaveLength(1)
  expect(gitIn(origin)('rev-parse', 'main')).toBe(git('rev-parse', 'HEAD'))

  // Somebody else sends one: looked at again, right there, it is Pull - a plain step forward.
  fromElsewhere(origin, 'later.md', 'from elsewhere\n')
  await expect(small).toContainText('origin has everything you committed.')
  await small.getByRole('button', { name: 'Look again' }).click()
  await expect(small).toContainText('1 new commit on origin', READ)
  await readable(page, '.scm', 'small-behind')
  await turned(page)
  await small.getByRole('button', { name: 'Pull 1 commit' }).click()
  await expect(small.getByRole('button', { name: 'Pull 1 commit' })).toHaveCount(0, READ)
  expect(git('log', '-1', '--format=%s')).toBe('From elsewhere')
  expect(existsSync(path.join(REPO, 'later.md'))).toBe(true)

  // It stays open over a reload; closed, it stays closed.
  await page.reload()
  await expect(small).toBeVisible(READ)
  await small.getByRole('button', { name: 'Close Source control' }).click()
  await expect(small).toHaveCount(0)
  await expect(opener).toBeFocused()
  await expect(opener).toHaveAttribute('aria-pressed', 'false')
})

/** Where the pointer goes, and the quick second press in each way a hand makes one: at once, or as the button says its next thing. */
type Presses = (page: Page, at: () => Promise<[number, number]>, changed: () => Promise<unknown>) => Promise<void>
const PRESSES: [string, Presses][] = [
  ['a double click', async (page, at) => page.mouse.dblclick(...(await at()))],
  [
    'a second click as the words change',
    async (page, at, changed) => {
      await page.mouse.click(...(await at()))
      await changed()
      // (where it is now: what stood over it may have gone)
      await page.mouse.click(...(await at()))
    },
  ],
  [
    'Enter twice',
    async page => {
      await page.keyboard.press('Enter')
      await page.keyboard.press('Enter')
    },
  ],
  [
    'Enter again as the words change',
    async (page, _, changed) => {
      await page.keyboard.press('Enter')
      await changed()
      await page.keyboard.press('Enter')
    },
  ],
  [
    'Enter held down',
    async (page, _, changed) => {
      await page.keyboard.down('Enter')
      await changed()
      // (held on well after it, as a key repeats)
      for (let n = 0; n < 40; n++) {
        await page.keyboard.down('Enter')
        await page.waitForTimeout(30)
      }
      await page.keyboard.up('Enter')
    },
  ],
]

/** The big button of each place, and its twin in the strip - there while what is next is no commit. */
const BIG = { 'small window': '.scm-go .scm-main', 'full page': '.scm-go .scm-main', strip: '.scm-next .scm-main' }

for (const [place, query] of Object.entries(BIG))
  test(`a press meant for one thing sends nothing: ${place}`, async ({ page }) => {
    test.setTimeout(180_000)
    // (a folder for each: git may still read the other one's as this one starts)
    const TWICE = `${REPO}-twice-${place.split(' ')[0]}`
    const git = repository(TWICE, { 'a.txt': 'one\n' })
    const origin = withOrigin(TWICE)
    // (a branch no question is asked about: main would hide a push behind one)
    git('switch', '-q', '-c', 'feat')
    git('push', '-q', '-u', 'origin', 'feat')
    await openProject(page, TWICE)
    const small = await openSmall(page)
    if (place !== 'small window') await small.getByRole('button', { name: 'Full page' }).click()
    const big = page.locator(query)
    const there = () => gitIn(origin)('rev-parse', 'feat')
    const says = (words: string) =>
      page.waitForFunction(
        ([query, want]) => document.querySelector(query)?.textContent?.startsWith(want),
        [query, words],
        { polling: 'raf', timeout: 15_000 },
      )
    /** Git moved outside KOLONİ: read again as the user comes back to the page (at most every 2 s), till the button says so. */
    const readAgain = (words: string) =>
      expect(async () => {
        await page.evaluate(() => window.dispatchEvent(new Event('focus')))
        await expect(big).toHaveText(new RegExp(`^${words}`), { timeout: 1000 })
      }).toPass(READ)
    /** The big button pressed twice: once its thing is done it says Push - and the remote has what it had. */
    const twice = async (name: string, presses: Presses) => {
      const first = await big.textContent()
      // (it has just come to say that: a press counts a moment later)
      await page.waitForTimeout(900)
      const had = there()
      const at = async (): Promise<[number, number]> => {
        const box = (await big.boundingBox())!
        return [box.x + box.width / 2, box.y + box.height / 2]
      }
      await big.focus()
      await presses(page, at, () => says('Push'))
      await says('Push')
      // (time for a push to reach a folder on this machine)
      await page.waitForTimeout(1500)
      expect(there(), `${place}: ${first}, ${name}`).toBe(had)
      await expect(big).toContainText('Push')
      expect(Number(git('rev-list', '--count', 'origin/feat..feat'))).toBeGreaterThan(0)
    }
    const sends: string[] = []
    page.on('request', request => {
      if (request.url().endsWith('/git/push')) sends.push(request.url())
    })
    let n = 0
    for (const [name, presses] of place === 'strip' ? [] : PRESSES) {
      put(TWICE, { 'a.txt': `${++n}\n` })
      git('add', '-A')
      await readAgain('Commit 1 file')
      await page.getByRole('textbox', { name: 'Commit message' }).fill(name)
      await twice(name, presses)
      expect(git('log', '-1', '--format=%s')).toBe(name)
    }
    expect(there()).toBe(git('rev-parse', 'main'))
    if (place === 'strip') git('commit', '-q', '--allow-empty', '-m', 'to send')
    // Follow, and Pull with yours put on top: each is Push once it is done, too.
    for (const [name, presses] of [PRESSES[1], PRESSES[3], PRESSES[4]]) {
      git('branch', '--unset-upstream')
      await readAgain('Follow')
      await twice(name, presses)
      fromElsewhere(origin, `${++n}.md`, 'x\n', 'feat')
      git('fetch', '-q')
      await readAgain('Pull')
      await twice(name, presses)
    }
    // Enter held on All commands opens it, and runs none of them: the first one would ask the remote.
    if (place === 'full page') {
      const asked: string[] = []
      page.on('request', request => {
        if (request.method() === 'POST' && request.url().includes('/git/')) asked.push(request.url())
      })
      await page.getByRole('button', { name: 'All commands' }).focus()
      for (let k = 0; k < 40; k++) {
        await page.keyboard.down('Enter')
        await page.waitForTimeout(30)
      }
      await page.keyboard.up('Enter')
      await expect(page.getByRole('dialog', { name: 'All commands' })).toBeVisible()
      await page.keyboard.press('Escape')
      expect(asked).toEqual([])
    }
    expect(sends).toEqual([])
    const before = there()
    // A double click where a question comes: it is asked, and not answered by the click's second half.
    git('config', 'branch.feat.pushRemote', 'fork')
    git('remote', 'add', 'fork', origin)
    await turned(page)
    await big.click()
    const question = page.getByRole('alertdialog')
    await expect(question).toContainText('Push feat to feat on fork?', READ)
    await page.mouse.down({ clickCount: 2 })
    await page.mouse.up({ clickCount: 2 })
    await expect(question).toBeVisible()
    await question.getByRole('button', { name: 'Not now' }).click()
    expect(there()).toBe(before)
    git('config', '--unset', 'branch.feat.pushRemote')
    // One press, a moment later, is what it says: it is sent.
    await turned(page)
    await big.click()
    await expect.poll(there, READ).toBe(git('rev-parse', 'feat'))
  })

test('two set aside by one name: a double click on Bring back brings one', async ({ page }) => {
  const TWO = `${REPO}-two`
  const git = repository(TWO, { 'a.txt': 'one\n', 'b.txt': 'one\n' })
  for (const name of ['a.txt', 'b.txt']) {
    put(TWO, { [name]: 'two\n' })
    git('stash', 'push', '-q', '-m', 'the same')
  }
  await openProject(page, TWO)
  await (await openSmall(page)).getByRole('button', { name: 'Take back' }).click()
  const rows = places(page).full.getByRole('region', { name: 'Set aside' }).getByRole('listitem')
  await expect(rows).toHaveCount(2, READ)
  const back = rows.first().getByRole('button', { name: /^Bring back .*the same”$/ })
  await back.click()
  await expect(rows).toHaveCount(1, READ)
  // (as slow as a double click may be: its second half lands on the other row, moved up by then)
  await back.hover()
  await page.mouse.down({ clickCount: 2 })
  await page.mouse.up({ clickCount: 2 })
  await page.waitForTimeout(1500)
  await expect(rows).toHaveCount(1)
  expect(git('stash', 'list').split('\n')).toHaveLength(1)
})

test('a yes to a push sends what was asked about: a commit made elsewhere meanwhile is asked about first', async ({
  page,
}) => {
  const MOVED = `${REPO}-moved`
  const git = repository(MOVED, { 'a.txt': 'one\n' })
  const origin = withOrigin(MOVED)
  const there = (branch = 'main') => gitIn(origin)('rev-parse', branch)
  const more = (name: string) => git('commit', '-q', '--allow-empty', '-m', name)
  const was = there()
  more('one')
  await openProject(page, MOVED)
  const small = await openSmall(page)
  await small.getByRole('button', { name: 'Push 1 commit' }).click(READ)
  const asked = small.getByRole('alertdialog')
  await expect(asked).toContainText('Push 1 commit straight to main on origin?', READ)
  more('two')
  await asked.getByRole('button', { name: 'Push to main' }).click()
  await expect(asked).toContainText('nothing was sent. Push 2 commits straight to main on origin?', READ)
  expect(there()).toBe(was)
  await page.screenshot({ path: path.join(SHOTS, 'small-push-moved.png') })
  await asked.getByRole('button', { name: 'Push to main' }).click()
  await expect(small).toContainText('origin has everything you committed.', READ)
  expect(there()).toBe(git('rev-parse', 'main'))

  // A branch whose push asks nothing: the button said 1, there are 2 by now.
  git('switch', '-q', '-c', 'feat')
  git('push', '-q', '-u', 'origin', 'feat')
  more('three')
  await page.reload()
  const push = small.getByRole('button', { name: 'Push 1 commit' })
  await expect(push).toBeVisible(READ)
  await turned(page)
  more('four')
  await push.click()
  await expect(asked).toContainText('nothing was sent. Push 2 commits to feat on origin?', READ)
  expect(there('feat')).toBe(git('rev-parse', 'main'))
  await asked.getByRole('button', { name: 'Push', exact: true }).click()
  await expect(small).toContainText('origin has everything you committed.', READ)
  expect(there('feat')).toBe(git('rev-parse', 'feat'))
})

test('a commit made elsewhere between the tick and the press is not the one changed', async ({ page }) => {
  const NEWER = `${REPO}-newer`
  const git = repository(NEWER, { 'a.txt': 'one\n' })
  await openProject(page, NEWER)
  await (await openSmall(page)).getByRole('button', { name: 'Full page' }).click()
  const { full } = places(page)
  await full.getByRole('button', { name: 'Options' }).click()
  await page.getByRole('menuitemcheckbox', { name: 'Change the last commit instead' }).click()
  await page.keyboard.press('Escape')
  await full.getByRole('textbox', { name: 'Commit message' }).fill('Better words')
  git('commit', '-q', '--allow-empty', '-m', 'From outside')
  await full.getByRole('button', { name: 'Change the last commit', exact: true }).click()
  await expect(full.getByRole('alert')).toContainText('a newer commit came, “From outside”', READ)
  await expect(full.getByRole('button', { name: 'Change the last commit', exact: true })).toHaveCount(0, READ)
  expect(git('log', '--format=%s')).toBe('From outside\nfirst')
  await full.getByRole('tab', { name: 'History' }).click()
  await expect(full.getByRole('region', { name: 'The last commits' })).toContainText('From outside', READ)
})

// A repository with a merged branch, a tag, a stash and files ticked, changed and new, one commit ahead of its remote.
const LOOK = `${REPO}-look`

test('the full page: the way of a change, its lines, the history in lanes, branches, take back and every command', async ({
  page,
}) => {
  test.setTimeout(180_000)
  const git = repository(LOOK, {
    'calc.py': 'def mean(values):\n    return sum(values) / len(values)\n',
    'README.md': '# calc\n',
  })
  git('tag', 'v0.1')
  git('switch', '-q', '-c', 'feat/halve')
  put(LOOK, {
    'calc.py': `def mean(values):\n    return sum(values) / len(values)\n\n\ndef halve(x):  # ${LONG}\n    pass\n`,
  })
  git('commit', '-q', '-am', 'Add halve(x)')
  git('switch', '-q', 'main')
  put(LOOK, { 'README.md': '# calc\n\nA small library.\n' })
  git('commit', '-q', '-am', 'Describe the library')
  git('merge', '-q', '--no-ff', 'feat/halve', '-m', 'Merge feat/halve')
  withOrigin(LOOK)
  const long = 'koloni/a-branch-with-a-name-far-longer-than-the-small-window-is-wide'
  git('branch', long)
  git('push', '-q', 'origin', long)
  put(LOOK, { 'tests/test_calc.py': 'from calc import halve\n\n\ndef test_halve():\n    assert halve(4) == 2\n' })
  git('add', 'tests/test_calc.py')
  git('commit', '-q', '-m', 'Add test_halve')
  put(LOOK, { 'draft.md': 'for later\n' })
  git('stash', 'push', '-q', '--include-untracked', '-m', 'for later')
  put(LOOK, {
    'calc.py': `def mean(values):\n    return sum(values) / len(values)\n\n\ndef halve(x):  # ${LONG}\n    return x / 2\n`,
    'tests/test_more.py': 'def test_more():\n    assert True\n',
    'README.md': '# calc\n\nA small library: mean, halve.\n',
    'notes.md': 'a note\n',
    '.env': 'TOKEN=made-up-for-the-test\n',
  })
  git('add', 'calc.py', 'tests/test_more.py')
  await openProject(page, LOOK)
  const small = await openSmall(page)
  const { full, composer } = places(page)

  // From a file's name: its tab beside the canvas, on what changed in it - the small window still beside it.
  await small.getByRole('textbox', { name: 'Commit message' }).fill('Add halve(x)')
  await small.getByRole('button', { name: 'calc.py', exact: true }).click(READ)
  const viewer = page.getByRole('region', { name: 'Workspace' })
  await expect(viewer.locator('.diff-add').first()).toContainText('return x / 2', READ)
  await expect(small).toBeVisible()
  // From there, its lines to tick: the page over the canvas, on that file, the focus in the page.
  await viewer.getByRole('button', { name: 'More' }).click()
  await page.getByRole('menuitem', { name: /^Tick its lines for a commit/ }).click()
  await expect(full.getByRole('heading', { name: 'Source control' })).toBeFocused()
  await expect(small).toHaveCount(0)
  await expect(composer).toBeHidden()
  const file = (name: string) => full.getByRole('region', { name, exact: true })
  await expect(file('calc.py')).toContainText('return x / 2', READ)
  // The message and the ticks are the same ones; the way it goes, and what is next.
  const message = full.getByRole('textbox', { name: 'Commit message' })
  await expect(message).toHaveValue('Add halve(x)')
  const way = full.getByRole('region', { name: 'Where your work stands' })
  await expect(way.locator('.scm-station')).toHaveText([
    '5In your folder5 files changed',
    '2In the next commit2 of 5 files',
    '1Committed, not sent1 only on this computer',
    /^On originorigin\/main$/,
  ])
  await expect(way).toContainText('Next: commit what is ticked.')
  await expect(way.getByRole('button', { name: 'Push 1 commit' })).toBeVisible()
  // No agent changed any of it, as far as KOLONİ has on record: said, not guessed.
  await expect(full.getByRole('heading', { name: 'Not by an agent, as far as KOLONİ knows' })).toBeVisible()
  await readable(page, '.scm-page', 'page-changes')
  // One column, or side by side - and kept.
  await file('calc.py').getByRole('button', { name: 'One column' }).click()
  await expect(file('calc.py').getByRole('button', { name: 'Side by side' })).toBeVisible()
  await page.screenshot({ path: path.join(SHOTS, 'page-changes-one-column.png') })
  // (a view's button is free: pressed again and again, with no pointer, each counts at once)
  const view = file('calc.py').getByRole('button', { name: /^(One column|Side by side)$/ })
  const said = await view.evaluate(async (button: HTMLElement) => {
    const words: (string | null)[] = []
    for (let n = 0; n < 3; n++) {
      button.click()
      await new Promise(requestAnimationFrame)
      words.push(button.textContent)
    }
    return words
  })
  expect(said).toEqual(['One column', 'Side by side', 'One column'])
  // A secret's lines are never shown, nor asked for.
  const reads: string[] = []
  page.on('request', request => reads.push(request.url()))
  await full.getByRole('button', { name: '.env', exact: true }).click()
  await expect(file('.env')).toContainText('KOLONİ never shows a secret')
  await expect(page.getByText('made-up-for-the-test')).toHaveCount(0)
  expect(reads.filter(url => url.includes('.env'))).toEqual([])

  // Thrown away: asked first where it cannot be brought back; else kept, and brought back under Take back.
  await file('.env').getByRole('button', { name: 'Throw away .env' }).click()
  const asked = full.getByRole('alertdialog')
  await expect(asked).toContainText('.env')
  await asked.getByRole('button', { name: 'Keep' }).click()
  expect(existsSync(path.join(LOOK, '.env'))).toBe(true)
  await full.getByRole('button', { name: 'notes.md', exact: true }).click()
  await file('notes.md').getByRole('button', { name: 'Throw away notes.md' }).click()
  await expect(full.getByRole('button', { name: 'notes.md', exact: true })).toHaveCount(0, READ)
  expect(existsSync(path.join(LOOK, 'notes.md'))).toBe(false)
  const tab = (name: string) => full.getByRole('tab', { name })
  await tab('Take back').click()
  await expect(full.getByRole('region', { name: 'Set aside' }).getByRole('listitem')).toContainText('for later', READ)
  await readable(page, '.scm-page', 'page-back')
  await full.getByRole('button', { name: 'Bring back notes.md' }).click()
  await expect(full.getByRole('region', { name: 'Thrown away' })).toContainText('Nothing was thrown away.', READ)
  expect(readFileSync(path.join(LOOK, 'notes.md'), 'utf8')).toBe('a note\n')
  // Set aside, and back: git's own stash.
  await full.getByRole('button', { name: 'Set my changes aside' }).click()
  const aside = full.getByRole('region', { name: 'Set aside' }).getByRole('listitem')
  await expect(aside).toHaveCount(2, READ)
  expect(readFileSync(path.join(LOOK, 'README.md'), 'utf8')).not.toContain('halve')
  await aside
    .first()
    .getByRole('button', { name: /^Bring back “.*”$/ })
    .click()
  await expect(aside).toHaveCount(1, READ)
  expect(readFileSync(path.join(LOOK, 'README.md'), 'utf8')).toContain('halve')

  // History: by day, newest first, in lanes that part and join, with the branches and tags at them; the one not sent says so.
  await tab('History').click()
  const commits = full.getByRole('region', { name: 'The last commits' }).getByRole('listitem')
  await expect(commits.locator('b')).toHaveText(
    [
      'Add test_halve',
      'Merge feat/halve',
      /^(Describe the library|Add halve\(x\))$/,
      /^(Describe the library|Add halve\(x\))$/,
      'first',
    ],
    READ,
  )
  await expect(commits.nth(0)).toContainText('not sent yet')
  await expect(commits.nth(1)).not.toContainText('not sent yet')
  await expect(commits.nth(0).locator('.scm-ref-here')).toHaveText('the branch you are on main')
  await expect(commits.nth(1).locator('.scm-ref-remote').first()).toContainText('remote branch origin/')
  await expect(commits.nth(4).locator('.scm-ref-tag')).toHaveText('tag v0.1')
  expect(await commits.nth(1).locator('svg path').count()).toBeGreaterThanOrEqual(3)
  await commits.nth(1).getByRole('button').click()
  const commit = full.getByRole('region', { name: 'The chosen commit' })
  await expect(commit).toContainText('def halve(x):', READ)
  await readable(page, '.scm-page', 'page-history')

  // Branches: where each stands; one looked at on the canvas, read only, and one switched to is refused, with the reason.
  await tab('Branches').click()
  await full.getByRole('button', { name: /^feat\/halve/ }).click(READ)
  const branch = full.getByRole('region', { name: 'The chosen branch' })
  await expect(branch).toContainText('Everything in it is in main')
  await expect(branch.getByRole('button', { name: 'Switch to it' })).toBeDisabled()
  await expect(branch).toContainText('To switch:')
  await readable(page, '.scm-page', 'page-branches')

  // Every command, found by git's word or yours, from the keyboard; one that is off says why; Esc gives the focus back.
  const all = full.getByRole('button', { name: 'All commands' })
  await all.click()
  const dialog = page.getByRole('dialog', { name: 'All commands' })
  await expect(dialog.getByRole('combobox', { name: 'Find a command' })).toBeFocused()
  await readable(page, '.scm-commands', 'page-commands')
  await expect(dialog.getByRole('option', { name: /^Pull, then put yours on top/ })).toHaveAttribute(
    'aria-disabled',
    'true',
  )
  await page.keyboard.type('stash drop')
  await expect(dialog.getByRole('option')).toHaveCount(1)
  await page.keyboard.press('Enter')
  await expect(dialog).toHaveCount(0)
  await full.getByRole('alertdialog').getByRole('button', { name: 'Keep' }).click()
  expect(git('stash', 'list')).toContain('for later')
  await all.click()
  await page.keyboard.press('Escape')
  await expect(all).toBeFocused()

  // Both places at every width, in all four parts: nothing goes sideways.
  for (const width of [390, 700, 1024, 1280, 1440, 1920, 2540]) {
    await page.setViewportSize({ width, height: 900 })
    for (const name of ['Changes', 'History', 'Branches', 'Take back']) {
      await tab(name).click()
      await expect(full.getByRole('tabpanel', { name })).not.toContainText('Reading')
      if (name === 'History') await expect(commit).toContainText('def halve(x):', READ) // (its lines come after)
      await fits(page, '.scm-page, .scm-card, .scm-way, .scm-next', `${name} at ${width}`)
      if (width === 390 || width === 2540) await readable(page, '.scm-page', `page-${name.split(' ')[0]}-${width}`)
    }
  }
  await page.setViewportSize({ width: 1440, height: 900 })
  // Back to the chat: as it was left - the small window with the same words, the focus on the menu the page came from.
  await tab('Changes').click()
  await message.fill('Add halve(x), and its test')
  await full.getByRole('button', { name: 'Back to the chat' }).click()
  await expect(full).toHaveCount(0)
  await expect(composer).toBeVisible()
  await expect(small.getByRole('textbox', { name: 'Commit message' })).toHaveValue('Add halve(x), and its test')
  await expect(viewer.getByRole('button', { name: 'More' })).toBeFocused()
  for (const width of [390, 700, 1024, 1280, 2540]) {
    await page.setViewportSize({ width, height: 900 })
    await expect(small).toBeVisible()
    await fits(page, '.scm-body, .scm-foot, .scm-head', `the small window at ${width}`)
    if (width === 390) await readable(page, '.scm', 'small-390')
  }
  await page.setViewportSize({ width: 1440, height: 900 })

  // Committed from the page and undone again there: its changes ticked, as they were.
  await small.getByRole('button', { name: 'Full page' }).click()
  // (set aside and brought back, only the file that was new to git is still ticked: git's own way)
  await full.getByRole('button', { name: 'Commit 1 file' }).click(READ)
  await expect(way).toContainText('2Committed, not sent', READ)
  await tab('Take back').click()
  await full.getByRole('button', { name: 'Undo this commit' }).click()
  await expect(way).toContainText('1In the next commit', READ)
  expect(git('log', '-1', '--format=%s')).toBe('Add test_halve')
})

const CLASH = `${REPO}-clash`
const PLAIN = `${REPO}-plain`

test('both sides changed a file, and a folder with no git: each in words, with what can be done', async ({ page }) => {
  test.setTimeout(120_000)
  const git = repository(CLASH, { 'hello.py': "print('hi')\n", 'other.py': 'x = 1\n' })
  git('switch', '-q', '-c', 'theirs')
  put(CLASH, { 'hello.py': "print('hello')\n" })
  git('commit', '-q', '-am', 'Say hello')
  git('switch', '-q', 'main')
  put(CLASH, { 'hello.py': "print('hey')\n" })
  git('commit', '-q', '-am', 'Say hey')
  expect(() => git('merge', 'theirs')).toThrow()
  await openProject(page, CLASH)
  const small = await openSmall(page)
  const { full, composer } = places(page)
  await expect(small).toContainText('1 file to settle.', READ)
  await expect(small.getByRole('listitem')).toHaveText(['hello.pyin conflict'])
  await expect(small.getByRole('checkbox')).toHaveCount(0)
  await readable(page, '.scm', 'small-conflict')
  await small.getByRole('button', { name: 'Ask the Orchestrator to settle it' }).click()
  await expect(composer).toHaveValue(/"hello\.py" is in conflict/)
  await composer.fill('')
  await small.getByRole('button', { name: 'Settle it', exact: true }).click()
  await expect(full).toContainText('Next: settle 1 file in conflict.')
  await readable(page, '.scm-page', 'page-conflict')
  // Said to be settled with git's marks still in the file: asked about, not taken.
  const settled = full.getByRole('button', { name: /^It is settled/ })
  await settled.click()
  const marks = full.getByRole('alertdialog')
  await expect(marks).toContainText('hello.py still has conflict marks (<<<<<<<)', READ)
  await marks.getByRole('button', { name: 'Not yet' }).click()
  expect(git('ls-files', '--unmerged')).toContain('hello.py')
  put(CLASH, { 'hello.py': "print('hey, hello')\n" })
  await settled.click()
  // git's own message for the merge is in the box, without its comment lines.
  await expect(full.getByRole('textbox', { name: 'Commit message' })).toHaveValue(
    /^Merge branch 'theirs'( into main)?$/,
  )
  await full.getByRole('button', { name: 'Finish the merge' }).click(READ)
  await expect(full).toContainText('Nothing changed', READ)
  expect(git('log', '-1', '--format=%B')).toMatch(/^Merge branch 'theirs'( into main)?$/)
  expect(git('log', '-1', '--format=%P').split(' ')).toHaveLength(2)
  await full.getByRole('button', { name: 'Back to the chat' }).click()

  // A folder in no git - KOLONİ makes one as it opens a project, so it is taken away again: the button is there all the
  // same, and the way to start git.
  rmSync(PLAIN, { recursive: true, force: true })
  put(PLAIN, { 'hello.py': "print('hi')\n" })
  await openProject(page, PLAIN)
  rmSync(path.join(PLAIN, '.git'), { recursive: true, force: true })
  await page.reload()
  await openSmall(page)
  const start = small.getByRole('button', { name: 'Make this a git repository' })
  await expect(start).toBeVisible(READ)
  await expect(small.getByRole('button', { name: 'Full page' })).toHaveCount(0)
  await readable(page, '.scm', 'small-nogit')
  await start.click()
  await expect(small).toContainText('Nothing changed', READ)
  expect(gitIn(PLAIN)('ls-files')).toContain('hello.py')
})

// A project last read as a git repository: the button, and the window left open, hold their place from the page's first
// paint - before git answers - and nothing in the window acts until its own read is in.
const PAINT = `${REPO}-paint`

test('the small window holds its place from the first paint, before git answers; nothing in it acts before', async ({
  page,
}) => {
  test.setTimeout(60_000)
  repository(PAINT, { 'hello.py': "print('hi')\n" })
  put(PAINT, { 'hello.py': "print('hi there')\n" })
  const pid = await openProject(page, PAINT)
  const { opener } = places(page)
  const small = await openSmall(page)
  const files = small.getByRole('region', { name: 'Changed files' })
  await expect(files.getByRole('listitem')).toHaveText(['hello.pychanged'], READ)

  // The page opened again with git's two reads - the top bar's and the window's own - held until the test lets them go.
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
  /** Where the message box, the window and the row stand. */
  const sides = () =>
    page.evaluate(() => {
      const box = (query: string) => document.querySelector(query)?.getBoundingClientRect()
      const [scm, message, edge] = [box('.scm'), box('[aria-label="Message"]'), box('.canvas-row')]
      return { scm: scm?.left, message: message?.right, row: edge?.bottom }
    })
  await page.reload()
  await page.getByLabel('Message', { exact: true }).waitFor()
  // At the first paint: the button (no count read yet) and the window's frame, reading - both reads asked at once.
  await expect(small).toBeVisible()
  const before = await sides()
  await expect(opener).toHaveAccessibleName('Changes: Source Control')
  await expect(opener).toHaveAttribute('aria-pressed', 'true')
  await expect(small.getByText('Reading git…')).toBeVisible()
  await expect.poll(() => [...asked].sort()).toEqual([`/api/projects/${pid}/git`, `/api/projects/${pid}/git/state`])
  // Nothing in it to press but its ✕.
  expect(await small.getByRole('button').evaluateAll(all => all.map(one => one.ariaLabel))).toEqual([
    'Close Source control',
  ])
  await expect(files).toHaveCount(0)

  // git answers: the list and the count come in where the frame stood - the page does not narrow.
  release()
  await expect(files.getByRole('listitem')).toHaveText(['hello.pychanged'], READ)
  await expect(opener).toHaveAccessibleName('Changes: Source Control, 1 changed')
  expect(await sides()).toEqual(before)
})

// The Orchestrator's git tool, on a repository of its own beside the window's.
const TOOL_REPO = `${REPO}-tool`
const toolGit = gitIn(TOOL_REPO)

test('the Orchestrator’s git tool: a stage and a commit go at Full auto; a push to main the user’s words do not name is refused, saying why', async ({
  page,
}) => {
  test.setTimeout(120_000)
  repository(TOOL_REPO, { 'hello.py': "print('hi')\n" })
  withOrigin(TOOL_REPO)
  put(TOOL_REPO, { 'hello.py': "print('hi there')\n" })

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
