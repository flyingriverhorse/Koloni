// The top bar (0.2.3): a thin strip on every page - the plans, the state in words, Stop, the bell, Help - and over the canvas
// the open projects' tabs and the canvas's own row, whose Changes button opens Source Control. Each is one line at every
// width, and Stop (or Resume) is in reach in every state.
import { mkdirSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { expect, type Page, test } from './fixtures'
import { answerAsk, contrasts, e2eProject, openFreshConversation, OWN, rail, repoProject, shot } from './helpers'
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
      unknown: used === null ? 'not run yet' : null,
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
  const boxes = await page.locator(`${row} button`).evaluateAll(all =>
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
      .getByRole('button', { name: /^Close / })
      .first()
      .click()
    await expect(more).toHaveAccessibleName(new RegExp(`^${before - 1} more`))
    await page.keyboard.press('Escape')
    await expect(more).toBeFocused()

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
    await page.getByRole('dialog', { name: 'This answer' }).getByRole('button', { name: 'Go to it' }).click()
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
  const panel = page.getByRole('dialog', { name: 'This answer' })
  const idleStop = panel.getByRole('button', { name: 'Stop everything' })
  for (const width of [...WIDTHS, 1440]) {
    await page.setViewportSize({ width, height: 900 })
    await expect(idleStop).toBeInViewport({ ratio: 1 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
  }
  await panel.getByRole('button', { name: 'Stop everything' }).click()
  await expect(panel).toContainText('Nothing is running now.')
  await panel.getByRole('button', { name: 'Stop everything' }).click()
  await expect(panel).toContainText('Everything is held')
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
    await shot(page, 'bar-held-390')
    await resume.click()
    await page.getByRole('dialog', { name: 'Everything is held' }).getByRole('button', { name: 'Resume' }).click()
    // The button goes as nothing is held or runs: the focus is on the state, which has Stop everything now.
    await expect(resume).toHaveCount(0)
    await expect(state(page)).toBeFocused()
  } finally {
    expect((await page.request.post('/api/hold/resume', { headers: OWN })).ok()).toBe(true)
  }

  // Changes: today's Source Control bar, under the canvas's row; its count is in its name.
  await page.setViewportSize({ width: 1440, height: 900 })
  const changes = page.getByRole('button', { name: /^Changes: Source Control/ })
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
