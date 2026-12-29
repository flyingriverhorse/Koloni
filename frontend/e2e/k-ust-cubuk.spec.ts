// The top bar (0.2.3): a thin strip on every page - the plans, the state in words, Stop, the bell, Help - and over the canvas
// the open projects' tabs and the canvas's own row, whose Changes button opens Source Control. Each is one line at every
// width, and Stop (or Resume) is in reach in every state.
import { mkdirSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { expect, type Locator, type Page, test } from './fixtures'
import {
  answerAsk,
  contrasts,
  e2eProject,
  openFreshConversation,
  OWN,
  projectTab,
  rail,
  repoProject,
  shot,
} from './helpers'
import { OUTSIDE_DIR } from './paths.mjs'

const bar = (page: Page) => page.locator('.topbar')
const state = (page: Page) => bar(page).locator('.now')
const plans = (page: Page) => bar(page).getByRole('button', { name: /^Left on your plans/ })

/** The plans of three CLIs, as their last readings say; none of them is run. A fourth was never read. */
async function threePlans(page: Page) {
  const real = await (await page.request.get('/api/providers')).json()
  const plan = (name: string, used: number | null, credits: object | null = null) => ({
    name,
    provider: {
      ...real[0],
      id: `bar-${name.replaceAll(' ', '-')}`,
      name,
      kind: 'codex_cli',
      is_default: false,
      models: [],
    },
    limits: {
      unknown: used === null ? 'not read yet' : null,
      read_at: new Date().toISOString(),
      source: null,
      plan: null,
      windows: used === null ? [] : [{ name: null, minutes: 10080, used_percent: used, resets_at: null, stale: false }],
      credits,
    },
  })
  const all = [
    plan('Claude Code', 18),
    plan('Codex', 100, { has_credits: true, unlimited: false, balance: '15476.37' }),
    plan('Copilot', 89),
    plan('Never read', null),
  ]
  await page.route('**/api/providers', route => route.fulfill({ json: [...real, ...all.map(one => one.provider)] }))
  for (const { provider, limits } of all)
    await page.route(
      url => url.pathname === `/api/providers/${provider.id}/limits`,
      route => route.fulfill({ json: limits }),
    )
}

/** Open projects with long names, remembered as open; a chat waits in the last one. */
async function manyProjects(page: Page, count: number) {
  const ids: string[] = []
  const stamp = Date.now()
  for (let n = 1; n <= count; n++) {
    const at = path.join(OUTSIDE_DIR, `bar-${n}-${stamp}-a-name-far-too-long-for-its-tab`)
    mkdirSync(at, { recursive: true })
    const made = await page.request.post('/api/projects', { data: { root_path: at }, headers: OWN })
    expect(made.ok()).toBe(true)
    ids.push((await made.json()).id as string)
  }
  const last = await page.request.post('/api/conversations', { data: { project_id: ids.at(-1) }, headers: OWN })
  const id = (await last.json()).id as string
  await page.route('**/api/board', async route => {
    const read = await (await route.fetch()).json()
    const waits = {
      conversation_id: id,
      title: 'Address book',
      agents: [],
      merges_pending: 1,
      turn: null,
      project_id: ids.at(-1),
    }
    // (it alone: what earlier specs left waiting is not this one's)
    await route.fulfill({ json: { ...read, conversations: [waits] } })
  })
  await page.addInitScript(
    remembered => localStorage.setItem('koloni-open-chats', JSON.stringify(remembered)),
    [await e2eProject(page), ...ids],
  )
}

/** Every piece drawn in `row` is on its one line, inside the window. */
async function oneLine(page: Page, row: string, height: number) {
  const width = page.viewportSize()!.width
  const at = (await page.locator(row).boundingBox())!
  expect(at.height, row).toBe(height)
  const past = await page.locator(`${row} :is(button, b, svg, .cell)`).evaluateAll(
    (all, [top, bottom, right]) =>
      all
        .map(el => [`${el.className || el.tagName} ${el.textContent}`, el.getBoundingClientRect()] as const)
        .filter(
          ([, box]) => box.width > 0 && (box.top < top || box.bottom > bottom || box.right > right || box.left < 0),
        )
        .map(([name]) => name),
    [at.y - 1, at.y + height + 1, width] as const,
  )
  expect(past, `${row} at ${width}`).toEqual([])
}

/** No two buttons of a row lie over each other. */
async function apart(page: Page, row: string) {
  const boxes = await page.locator(`${row} button:not(.open-chat-close)`).evaluateAll(all =>
    all
      .map(el => el.getBoundingClientRect())
      .filter(box => box.width > 0)
      .map(box => [box.left, box.right])
      .sort(([a], [b]) => a - b),
  )
  for (let n = 1; n < boxes.length; n++)
    expect(boxes[n][0], `${row}: ${JSON.stringify(boxes)}`).toBeGreaterThanOrEqual(boxes[n - 1][1] - 1)
}

const WIDTHS = [390, 700, 1000, 1210, 1800, 2540]

for (const theme of ['light', 'dark'] as const)
  test(`many projects, long names, three plans, a turn that waits: one line each at every width, Stop in reach on every page (${theme})`, async ({
    page,
  }) => {
    test.setTimeout(120_000)
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await page.setViewportSize({ width: 1440, height: 900 })
    await manyProjects(page, 9)
    await threePlans(page)
    await openFreshConversation(page)
    await page.getByLabel('Message', { exact: true }).fill('flip the agents file, bar of many projects slowly')
    await page.getByRole('button', { name: 'Send', exact: true }).click()
    await expect(state(page)).toHaveAccessibleName(/waits for you/, { timeout: 15_000 })
    // (a plan that was never read shows nothing)
    await expect(plans(page)).toHaveAccessibleName(
      'Left on your plans: Claude Code 82% left this week; Codex 0% left this week, on credits: 15,476.37 left; Copilot 11% left this week',
    )
    const stop = bar(page).getByRole('button', { name: 'Stop everything' })
    const more = page.getByRole('button', { name: /more open projects?/ })
    for (const width of WIDTHS) {
      await page.setViewportSize({ width, height: 900 })
      await expect(stop).toBeInViewport({ ratio: 1 })
      await expect(state(page).locator('b:visible')).toContainText(/waits for you/i)
      await expect(async () => {
        for (const [row, height] of [
          ['.topbar', 40],
          ['.open-chats', 44],
          ['.canvas-row', 40],
        ] as const)
          await oneLine(page, row, height)
        await apart(page, '.topbar')
        await apart(page, '.open-chats')
      }).toPass({ timeout: 10_000 })
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
      // (the chat's name gives way before the project's, which is short: whole)
      const project = page.locator('.open-chat-open .open-chat-title')
      expect(await project.evaluate(el => el.scrollWidth - el.clientWidth), `the project's name at ${width}`).toBe(0)
      await expect(page.getByRole('button', { name: 'Open another project' })).toBeInViewport({ ratio: 1 })
      await shot(page, `bar-many-${width}-${theme}`)
    }
    await page.setViewportSize({ width: 1210, height: 900 })
    // The one that waits has no room: "+N" says it, in words.
    await expect(more).toHaveAccessibleName(/^\d+ more open projects, 1 waiting$/)
    await expect(more).toContainText('1 waits')
    for (const row of ['.topbar', '.open-chats', '.canvas-row'])
      expect((await page.locator(row).evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])

    // Closed from the list: a tab less, its chats left as they are.
    const before = Number((await more.innerText()).match(/\d+/)![0])
    await more.click()
    const list = page.getByRole('dialog', { name: 'More open projects' })
    expect((await list.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    await shot(page, `bar-more-${theme}`)
    await list
      .getByRole('listitem')
      .first()
      .getByRole('button', { name: /^Close / })
      .click()
    await expect(more).toHaveAccessibleName(new RegExp(`^${before - 1} more`))
    await page.keyboard.press('Escape')
    await expect(more).toBeFocused()

    // "Close the others": the tab in front stays, with the focus; what waits in another chat is still said (below).
    await more.click()
    await list.getByRole('button', { name: 'Close the others' }).click()
    await expect(list).toHaveCount(0)
    await expect(more).toHaveCount(0)
    const left = page.getByRole('tablist', { name: 'Open projects' }).getByRole('tab')
    await expect(left).toHaveCount(1)
    await expect(left).toBeFocused()

    // On another page there are no tabs; the strip, with Stop, is there.
    await rail(page, 'Usage').click()
    await expect(page.locator('.open-chats')).toHaveCount(0)
    for (const width of WIDTHS) {
      await page.setViewportSize({ width, height: 900 })
      await expect(stop).toBeInViewport({ ratio: 1 })
      await expect(async () => oneLine(page, '.topbar', 40)).toPass({ timeout: 10_000 })
    }
    await page.setViewportSize({ width: 1440, height: 900 })
    await shot(page, `bar-usage-${theme}`)
    // "Go to it": the chat that asks, on the canvas.
    await state(page).click()
    await page.getByRole('dialog', { name: 'What is going on' }).getByRole('button', { name: 'Go to it' }).click()
    await answerAsk(page.getByRole('region', { name: 'Chat' }))
    await expect(page.getByText('Okay, I left AGENTS.md unchanged.')).toBeVisible()
    // Never Done while a chat elsewhere waits: whose it is, is said.
    await expect(state(page)).toHaveAccessibleName('Changes wait for you, in “Address book”', { timeout: 15_000 })
    // The open chat's own work comes first, counted.
    await page.getByLabel('Message', { exact: true }).fill('have both files reviewed')
    await page.getByRole('button', { name: 'Send', exact: true }).click()
    await expect(state(page)).toHaveAccessibleName(/^2 agents at work/, { timeout: 15_000 })
    await shot(page, `bar-work-${theme}`)
    await bar(page)
      .getByRole('button', { name: /^Notifications/ })
      .click()
    await expect(page.getByRole('dialog', { name: 'Recent notifications' })).toBeVisible()
    await shot(page, `bar-panel-bell-${theme}`)
    // (over before the next test, which would be told of it)
    await expect(page.locator('[data-run="completed"]')).toBeVisible({ timeout: 20_000 })
    // (a read of the board on its way as the page closes)
    await page.unrouteAll({ behavior: 'ignoreErrors' })
  })

test('the state’s panel holds Stop everything while nothing runs; held, Resume is on the strip at 390 px; the connection lost is said', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 })
  const root = repoProject('bar-git')
  writeFileSync(path.join(root, 'new.txt'), 'a file git does not know\n')
  await threePlans(page)
  // (Only this chat: what earlier specs left waiting is not this one's.)
  await page.route('**/api/board', async route => {
    const read = await (await route.fetch()).json()
    await route.fulfill({ json: { ...read, conversations: [] } })
  })
  await page.route('**/api/hold', async route => {
    if (route.request().method() !== 'GET') return route.fallback()
    const read = await (await route.fetch()).json()
    await route.fulfill({ json: { ...read, running: 0 } })
  })
  await openFreshConversation(page, { root })
  await expect(state(page)).toHaveAccessibleName('Nothing at work')
  await shot(page, 'bar-first')
  await page.getByLabel('Message', { exact: true }).fill('what can you do here, bar')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(state(page)).toHaveAccessibleName(/^Done, .+context/, { timeout: 20_000 })
  await expect(bar(page).locator('.stop-button')).toHaveCount(0)
  await shot(page, 'bar-done')
  for (const [name, open] of [
    ['plans', plans(page)],
    ['project', page.getByRole('tablist', { name: 'Open projects' }).getByRole('tab', { selected: true })],
    ['chat', page.getByRole('button', { name: /^Chat: / })],
    ['add', page.getByRole('button', { name: 'Open another project' })],
    ['help', bar(page).getByRole('button', { name: 'Help' })],
    ['state', state(page)],
  ] as const) {
    await open.click()
    const panel = page.locator('.allow-list-panel')
    await expect(panel).toBeVisible()
    expect((await panel.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    await shot(page, `bar-panel-${name}`)
    // Escape closes it, the focus back on what opened it.
    if (name !== 'state') {
      await page.keyboard.press('Escape')
      await expect(panel).toHaveCount(0)
      await expect(open).toBeFocused()
    }
  }
  const panel = page.getByRole('dialog', { name: 'What is going on' })
  const idleStop = panel.getByRole('button', { name: 'Stop everything' })
  for (const width of [...WIDTHS, 1440]) {
    await page.setViewportSize({ width, height: 900 })
    await expect(idleStop).toBeInViewport({ ratio: 1 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
  }
  // The one that stops does not come under the pointer of the press that asked for it.
  const first = (await idleStop.boundingBox())!
  await idleStop.click()
  const asks = page.getByRole('dialog', { name: 'Stop everything' })
  await expect(asks).toContainText('Nothing is running now.')
  const second = (await asks.getByRole('button', { name: 'Stop everything' }).boundingBox())!
  // (side by side, however long what stands over either is)
  expect(second.x + second.width).toBeLessThan(first.x)
  await shot(page, 'bar-panel-stop')
  await asks.getByRole('button', { name: 'Stop everything' }).click()
  await expect(page.getByRole('dialog', { name: 'Everything is held' })).toBeVisible()
  try {
    await page.keyboard.press('Escape')
    await expect(state(page)).toHaveAccessibleName(/^Held/)
    const resume = bar(page).getByRole('button', { name: 'Held · Resume' })
    await shot(page, 'bar-held')
    for (const width of WIDTHS) {
      await page.setViewportSize({ width, height: 900 })
      await expect(resume).toBeInViewport({ ratio: 1 })
      await expect(async () => oneLine(page, '.topbar', 40)).toPass({ timeout: 10_000 })
    }
    await page.setViewportSize({ width: 390, height: 844 })
    // (held is always in words: the state's, and Resume's)
    await expect(resume.getByText('Resume')).toBeInViewport({ ratio: 1 })
    await expect(state(page).getByText('Held').last()).toBeInViewport({ ratio: 1 })
    await shot(page, 'bar-held-390')
    await resume.click()
    await page.getByRole('dialog', { name: 'Everything is held' }).getByRole('button', { name: 'Resume' }).click()
    // The button goes as nothing is held or runs: the focus is on the state, which has Stop everything now.
    await expect(resume).toHaveCount(0)
    await expect(state(page)).toBeFocused()
  } finally {
    expect((await page.request.post('/api/hold/resume', { headers: OWN })).ok()).toBe(true)
  }

  // Changes: Source control's small window, under the canvas's row; its count is in its name.
  await page.setViewportSize({ width: 1440, height: 900 })
  const changes = page.getByRole('button', { name: /^Changes: Source Control/ })
  await expect(page.locator('.canvas-branch')).toHaveText('main')
  await changes.click()
  await expect(changes).toHaveAttribute('aria-pressed', 'true')
  const scm = (await page.locator('.scm').boundingBox())!
  const row = (await page.locator('.canvas-row').boundingBox())!
  expect(scm.y).toBeGreaterThanOrEqual(row.y + row.height - 1)
  expect(scm.x + scm.width).toBe(1440)
  await expect(page.locator('.scm')).toContainText('new.txt', { timeout: 20_000 })
  await page.getByRole('button', { name: 'Fit View' }).click()
  await shot(page, 'bar-changes')
  await changes.click()
  await expect(page.locator('.scm')).toHaveCount(0)

  // The server gone: said in place of the state, Stop everything still where it was.
  await page.route('**/api/conversations/*/events*', route => route.abort())
  await page.reload()
  await expect(state(page)).toHaveAccessibleName('Reconnecting…', { timeout: 20_000 })
  await state(page).click()
  await expect(panel).toContainText('KOLONİ does not answer.')
  await shot(page, 'bar-lost')
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 })
    await expect(idleStop).toBeInViewport({ ratio: 1 })
  }
  await page.unrouteAll({ behavior: 'ignoreErrors' })
})

test('a tab keeps its words whole and inside it - waits, Full access, the chat’s other folders -, and has its × on hover without growing', async ({
  page,
}) => {
  test.setTimeout(90_000)
  await page.setViewportSize({ width: 1440, height: 900 })
  await manyProjects(page, 6)
  // (On the page only: a chat of every project runs at Full access, the open one too - then only others.)
  let own = true
  let id = ''
  await page.route('**/api/conversations', async route => {
    if (route.request().method() !== 'GET') return route.fallback()
    const read = await (await route.fetch()).json()
    const level = (one: { id: string }) => (own || one.id !== id ? 'full_access' : 'full_auto')
    await route.fulfill({ json: read.map((one: { id: string }) => ({ ...one, permission_mode: level(one) })) })
  })
  const second = { project_id: await e2eProject(page) }
  expect((await page.request.post('/api/conversations', { headers: OWN, data: second })).ok()).toBe(true)
  id = await openFreshConversation(page)
  const changed = await page.request.patch(`/api/conversations/${id}`, {
    headers: OWN,
    data: { read_in: [OUTSIDE_DIR] },
  })
  expect(changed.ok(), await changed.text()).toBe(true)
  await page.reload()
  const tab = projectTab(page)
  await expect(tab).toHaveAccessibleName(/, and 1 more folder in this chat$/, { timeout: 20_000 })
  const last = page.locator('[role="tab"]', { hasText: 'waits' })
  for (const [mine, said, short] of [
    [true, 'Full access', 'Full'],
    [false, /^\d+ chats? at Full access$/, /^\d+ at Full$/],
  ] as const) {
    own = mine
    await page.reload()
    for (const width of [...WIDTHS].reverse()) {
      await page.setViewportSize({ width, height: 900 })
      await expect(tab.locator('.level-full-access')).toBeInViewport({ ratio: 1 })
      await expect(tab.locator('.level-full-access')).toHaveText(width > 560 ? said : short, { useInnerText: true })
      if (width > 560)
        expect(await tab.locator('.open-chat-title').evaluate(el => el.scrollWidth - el.clientWidth), `${width}`).toBe(
          0,
        )
      // (on a phone the count of folders goes: it is in the tab's name and its panel)
      await expect(tab.getByText('+1')).toBeVisible({ visible: width > 560 })
      await expect(async () => {
        await oneLine(page, '.open-chats', 44)
        // Each word of a tab ends inside the tab, and no tab lies over the next.
        const past = await page.locator('.open-chat').evaluateAll(all =>
          all.flatMap(one => {
            const box = one.getBoundingClientRect()
            const next = one.nextElementSibling?.getBoundingClientRect().left ?? Infinity
            const name = one.querySelector('.chat-name')?.getBoundingClientRect().left ?? Infinity
            return [...one.querySelectorAll('[role="tab"] > :not(.open-chat-title)')]
              .map(el => [el.textContent, el.getBoundingClientRect()] as const)
              .filter(([, at]) => at.width > 0 && at.right > Math.min(box.right, next, name) + 0.5)
              .map(([text, at]) => `${text}: ${at.right} past ${box.right}, ${next}, ${name}`)
          }),
        )
        expect(past, `at ${width}`).toEqual([])
      }).toPass({ timeout: 10_000 })
      await shot(page, `bar-tags-${own ? 'own' : 'others'}-${width}`)
      if (width === 2540) await expect(last).toContainText('1 chat at Full access')
    }
  }

  // × on hover, and while the tab has the focus: the tab as wide as before; on one that is not open alone.
  await page.setViewportSize({ width: 1440, height: 900 })
  const other = page.locator('.open-chat:not(.open-chat-open)').first()
  const close = other.locator('.open-chat-close')
  await expect(close).toBeHidden()
  const wide = (await other.boundingBox())!.width
  await other.hover()
  await expect(close).toBeVisible()
  await shot(page, 'bar-tab-close')
  // (its words, the × and the count of folders read in both themes)
  for (const dark of [false, true]) {
    await page.evaluate(on => document.documentElement.classList.toggle('dark', on), dark)
    const pieces = await page.locator('.open-chats').evaluate(contrasts)
    expect(pieces.filter(piece => piece.ratio < 4.5)).toEqual([])
    if (dark) await shot(page, 'bar-tab-close-dark')
  }
  await page.evaluate(() => document.documentElement.classList.remove('dark'))
  expect((await other.boundingBox())!.width).toBe(wide)
  await page.mouse.move(700, 600)
  await expect(close).toBeHidden()
  await tab.focus()
  await page.keyboard.press('ArrowRight')
  await expect(close).toBeVisible()
  await expect(page.locator('.open-chat-open .open-chat-close')).toHaveCount(0)
  const name = await other.getByRole('tab').getAttribute('aria-label')
  await other.hover()
  await close.click()
  await expect(page.getByRole('tab', { name: name!, exact: true })).toHaveCount(0)
  await expect(tab).toBeFocused()
  await page.unrouteAll({ behavior: 'ignoreErrors' })
})

test('while the page loads, slowly, no tab of no project is shown', async ({ page }) => {
  await openFreshConversation(page)
  await expect(projectTab(page)).toHaveAccessibleName(/^project/)
  // Every tab ever drawn, from the page's first moment.
  await page.addInitScript(() => {
    const seen = new Set<string>()
    Object.assign(window, { tabsSeen: seen })
    new MutationObserver(() => {
      for (const one of document.querySelectorAll('.open-chats [role="tab"]')) seen.add(one.getAttribute('aria-label')!)
    }).observe(document, { childList: true, subtree: true, attributes: true })
  })
  await page.route(/\/api\/(projects|conversations)/, async route => {
    await new Promise(done => setTimeout(done, 400))
    await route.fallback()
  })
  await page.reload()
  await expect(projectTab(page)).toHaveAccessibleName(/^project/, { timeout: 20_000 })
  const seen = await page.evaluate(() => [...(window as unknown as { tabsSeen: Set<string> }).tabsSeen])
  expect(seen.filter(name => name.startsWith('No folder') || name.startsWith('A folder'))).toEqual([])
  await page.unrouteAll({ behavior: 'ignoreErrors' })
})

/** Which corner or middle of what `of` finds lies outside the window or under something else. */
const covered = (of: Locator) =>
  of.evaluate(el => {
    const at = el.getBoundingClientRect()
    const [left, right, top, bottom] = [at.left + 3, at.right - 3, at.top + 6, at.bottom - 6]
    return [
      [left, top],
      [right, top],
      [left, bottom],
      [right, bottom],
      [(left + right) / 2, (top + bottom) / 2],
    ].flatMap(([x, y]) => {
      const over = document.elementFromPoint(x, y)
      return el.contains(over) ? [] : [`${Math.round(x)},${Math.round(y)}: ${over?.className ?? 'nothing'}`]
    })
  })

test('the open chat and the canvas’s row stand side by side: neither hides the other, at any width of the chat and of the window', async ({
  page,
}) => {
  test.setTimeout(120_000)
  await openFreshConversation(page, { root: repoProject('bar-row') })
  await page.getByLabel('Message', { exact: true }).fill('review the greeting')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  const chat = page.getByRole('region', { name: 'Chat' })
  await expect(chat.getByText('The reviewer found no problems.')).toBeVisible({ timeout: 20_000 })
  const recent = page.locator('.work-row-canvas button')
  const first = page.locator('.work-row .view-tab').first()
  const changes = page.getByRole('button', { name: /^Changes: Source Control/ })
  for (const beside of [false, true])
    for (const kept of ['340', '760']) {
      await page.setViewportSize({ width: 1800, height: 700 })
      await page.evaluate(px => localStorage.setItem('koloni-chat-width', px), kept)
      await page.reload()
      await expect(recent).toBeVisible({ timeout: 20_000 })
      if (beside) {
        // The inspector and Source Control, both beside the stage: the least room there is for it.
        await page.locator('.react-flow__node-agent').first().click()
        await expect(page.getByRole('complementary', { name: 'Inspector' })).toBeVisible()
        if ((await page.locator('.scm').count()) === 0) await changes.click()
        await expect(page.locator('.scm')).toBeVisible()
      }
      for (const width of [1800, 1366, 1210, 1200, 1199, 1000, 800, 761, 760, 390]) {
        await page.setViewportSize({ width, height: 700 })
        // (Under 1200 px the two lie over the page, on a phone over the chat too: that is theirs.)
        const seen = [
          width > 800 ? recent : first,
          changes,
          ...(beside && width < 1200 ? [] : [chat.locator('.chat-top')]),
        ]
        await expect(async () => {
          for (const one of seen) expect(await covered(one), `at ${width}, the chat ${kept}`).toEqual([])
        }).toPass({ timeout: 10_000 })
      }
    }
})

test('no page is wider than a phone’s window, with a chat that waits and with everything held; the strip whole on each', async ({
  page,
}) => {
  test.setTimeout(150_000)
  await threePlans(page)
  await openFreshConversation(page)
  await expect(plans(page)).toBeVisible({ timeout: 20_000 })
  await page.getByLabel('Message', { exact: true }).fill('flip the agents file, a chat with a very long name indeed')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(page.locator('.now-wait')).toBeVisible({ timeout: 20_000 })
  const pages = ['Canvas', 'Chats', 'Work', 'Agents', 'Models', 'Tools', 'Memory', 'Usage', 'Settings'] as const
  const narrow = async (what: string) => {
    for (const name of pages) {
      await page.setViewportSize({ width: 1440, height: 900 })
      await rail(page, name).click()
      await page.setViewportSize({ width: 390, height: 900 })
      // (At once, not only once the strip was measured again.)
      const wide = () => page.evaluate(() => document.documentElement.scrollWidth)
      expect(await wide(), `${name}, ${what}`).toBeLessThanOrEqual(390)
      const whole = [state(page), bar(page).locator('.stop-button'), bar(page).getByRole('button', { name: 'Help' })]
      for (const one of whole) await expect(one, `${name}, ${what}`).toBeInViewport({ ratio: 1 })
      expect(await wide(), `${name}, ${what}`).toBeLessThanOrEqual(390)
    }
  }
  await narrow('a chat that waits')
  await shot(page, 'bar-settings-390')
  try {
    expect((await page.request.post('/api/hold', { headers: OWN })).ok()).toBe(true)
    await expect(bar(page).getByRole('button', { name: 'Held · Resume' })).toBeVisible({ timeout: 20_000 })
    await narrow('held')
  } finally {
    expect((await page.request.post('/api/hold/resume', { headers: OWN })).ok()).toBe(true)
  }
  await page.unrouteAll({ behavior: 'ignoreErrors' })
})
