import { expect, test, type APIRequestContext, type Page } from './fixtures'
import { OWN, appSettings, contrasts, openFreshConversation, projectPage, rail, shot } from './helpers'

test.use({ viewport: { width: 1440, height: 900 } })

// (0.1.11: the sections that were This project's - in Settings' one list after How agents work and When you’re asked)
const SECTIONS = ['When the work is done', 'Limits and money', 'Memory and web', 'Notifications']

// What this spec changes starts and ends as a fresh project has it: the backend is shared with the other specs.
async function putBack({ request }: { request: APIRequestContext }) {
  const [project] = await (await request.get('/api/projects')).json()
  if (project) await request.patch(`/api/projects/${project.id}`, { headers: OWN, data: { measure_command: '' } })
  // (the app's: every project's since 0.1.11)
  await request.patch('/api/settings', {
    headers: OWN,
    data: { hide_secrets: true, search_order: 'builtin', turn_token_limit: null },
  })
}
test.beforeEach(putBack)
test.afterEach(putBack)

/** Where the canvas is and how near: React Flow's own transform of it. */
const viewport = (page: Page) =>
  page.locator('.react-flow__viewport').evaluate(el => (el as HTMLElement).style.transform)

/** Waits until the canvas has stopped moving. */
async function settled(page: Page) {
  let last = ''
  await expect
    .poll(
      async () => {
        const [was, now] = [last, await viewport(page)]
        last = now
        return was === now
      },
      { intervals: [300] },
    )
    .toBe(true)
}

test('the canvas under the settings: new work that came meanwhile is in view when they close, and a selected node has not moved', async ({
  page,
}) => {
  await openFreshConversation(page)
  const gear = page.getByRole('navigation', { name: 'Main' }).getByRole('button', { name: 'Settings' })
  const stage = page.locator('.react-flow')
  const agents = page.locator('.react-flow__node-agent')
  const inView = async () => {
    const around = (await stage.boundingBox())!
    const boxes = await Promise.all((await agents.all()).map(node => node.boundingBox()))
    return boxes.every(
      box =>
        box &&
        box.x >= around.x &&
        box.y >= around.y &&
        box.x + box.width <= around.x + around.width &&
        box.y + box.height <= around.y + around.height,
    )
  }

  // The lead takes a moment before it starts its two reviewers: by then the settings are open over the canvas.
  await page.getByLabel('Message', { exact: true }).fill('have both files reviewed slowly')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await gear.click()
  await expect(page.getByRole('form', { name: 'How agents work' })).toBeVisible()
  await expect(agents).toHaveCount(3, { timeout: 15_000 })
  await expect(page.getByText('DONE', { exact: true })).toBeVisible({ timeout: 20_000 })
  await gear.click()
  await settled(page)
  await expect.poll(inView).toBe(true)
  // ... and fitted, as new work is on a canvas in view: the canvas's own Fit View changes nothing.
  // (Fitted against the hidden stage of no size, the turn was drawn at the smallest zoom.)
  const shown = await viewport(page)
  await page.getByRole('button', { name: 'Fit View' }).click()
  await settled(page)
  expect(await viewport(page)).toBe(shown)

  // A node selected stays where it is, while the settings are open and after.
  const lead = agents.first()
  await lead.click()
  await settled(page)
  const [before, where] = [await viewport(page), await lead.boundingBox()]
  await gear.click()
  await expect(page.getByRole('form', { name: 'How agents work' })).toBeVisible()
  await page.waitForTimeout(400) // (a move would take 200 ms)
  expect(await viewport(page)).toBe(before)
  await gear.click()
  await settled(page)
  expect(await viewport(page)).toBe(before)
  expect(await lead.boundingBox()).toEqual(where)
})

test('secret files are hidden from commands until the box is cleared, and cleared it stays so', async ({ page }) => {
  await openFreshConversation(page)
  // (When you’re asked › More since 0.1.10; every project’s since 0.1.11)
  const settings = await appSettings(page, 'When you’re asked')
  const hide = settings.getByLabel(/^Hide secret files from commands/)
  await settings.getByRole('button', { name: /^More ·/ }).click()
  await expect(hide).toBeChecked()
  await hide.uncheck()
  await settings.getByRole('button', { name: 'Save' }).click()
  await expect(settings.getByRole('status')).toHaveText('Saved')
  await page.reload()
  await appSettings(page, 'When you’re asked')
  // (Yours now: More says so before it is opened.)
  await expect(settings.getByRole('button', { name: /^More ·/ })).toHaveAccessibleName(
    'More · 5 settings, 1 yours: secret files are not hidden from commands',
  )
  await settings.getByRole('button', { name: /^More ·/ }).click()
  await expect(hide).not.toBeChecked()
})

for (const theme of ['light', 'dark'] as const) {
  test(`Settings is a page of sections, one list, opened and closed by ⚙ on the rail - This project's four in it now (${theme})`, async ({
    page,
  }) => {
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await openFreshConversation(page)
    const gear = page.getByRole('navigation', { name: 'Main' }).getByRole('button', { name: 'Settings' })
    // (0.1.11: the list of sections and the one shown, each with a Save of its own)
    const settings = page.getByRole('region', { name: 'Settings' })
    // A message being typed is still there when the page closes: the canvas was only hidden under it.
    await page.getByLabel('Message', { exact: true }).fill('a message not sent yet')

    await gear.click()
    await expect(settings).toBeVisible()
    await expect(page.getByLabel('Message', { exact: true })).toBeHidden()
    for (const section of SECTIONS) {
      const row = settings.getByRole('button', { name: new RegExp(`^${section}`) })
      await row.click()
      await expect(row).toHaveAttribute('aria-current', 'true')
      await shot(page, `35-settings-${section.toLowerCase().replace(/’/g, '').replace(/ /g, '-')}-${theme}`)
    }

    // A short explanation behind ⓘ opens from its button over the page, inside the window however narrow it is; Esc closes it alone.
    await settings.getByRole('button', { name: /^Limits and money/ }).click()
    // (Its row is under More limits since 0.1.10, closed until opened.)
    await settings
      .getByRole('form', { name: 'Limits and money' })
      .getByText(/^More limits/)
      .click()
    const hint = settings.locator('.hint', { hasText: /waits for a slot/ })
    const bubble = hint.locator('.hint-bubble')
    await hint.getByRole('button', { name: 'About this' }).click()
    await expect(bubble).toBeVisible()
    await shot(page, `35-settings-hint-${theme}`)
    await page.setViewportSize({ width: 420, height: 900 })
    await expect
      .poll(async () => {
        const box = (await bubble.boundingBox())!
        return box.x >= 0 && box.x + box.width <= 420
      })
      .toBe(true)
    await page.keyboard.press('Escape')
    await expect(bubble).toBeHidden()
    await expect(settings).toBeVisible()
    await expect(hint.getByRole('button', { name: 'About this' })).toBeFocused()
    await page.setViewportSize({ width: 1440, height: 900 })

    // A section's Save sends that section alone; another's change waits, marked.
    await settings.getByRole('button', { name: /^Limits and money/ }).click()
    await settings.getByLabel('Stop the work on a message over this many tokens').fill('5000')
    await settings.getByRole('button', { name: /^Memory and web/ }).click()
    await settings.getByLabel('Otherwise search with').selectOption('cli')
    const sent = page.waitForRequest(r => r.method() === 'PATCH' && /\/api\/settings$/.test(r.url()))
    await settings.getByRole('button', { name: 'Save' }).click()
    expect((await sent).postDataJSON()).toEqual({ search_order: 'cli' })
    await expect(settings.getByRole('button', { name: /^Memory and web/ })).toHaveText('Memory and web')
    await expect(settings.getByRole('status')).toHaveText('Saved')
    // (Nothing changed in it now: no save bar.)
    await expect(settings.getByRole('button', { name: 'Save', exact: true })).toHaveCount(0)
    await expect(settings.getByRole('button', { name: /^Limits and money/ })).toHaveText('Limits and moneynot saved')
    // (a state the row is described by, not a word of its name: "not saved" would be found as a Save button)
    await expect(settings.getByRole('button', { name: /^Limits and money/ })).toHaveAccessibleName('Limits and money')
    await expect(settings.getByRole('button', { name: /^Limits and money/ })).toHaveAccessibleDescription('not saved')
    await shot(page, `35-settings-not-saved-${theme}`)

    if (theme === 'dark') {
      // Every piece of text of the page - the list with its marks, and each section - reads at 4.5 or more.
      for (const section of SECTIONS) {
        await settings.getByRole('button', { name: new RegExp(`^${section}`) }).click()
        // (what is folded under More too)
        await settings
          .locator('.set-more-rows')
          .evaluateAll(rows => rows.forEach(row => ((row as HTMLElement).hidden = false)))
        await settings
          .locator('.hint-bubble')
          .evaluateAll(hints => hints.forEach(hint => ((hint as HTMLElement).hidden = false)))
        const pieces = await settings.evaluate(contrasts)
        expect(pieces.filter(piece => piece.ratio < 4.5)).toEqual([])
      }
    }

    // The keyboard goes down the list, and where it is shows.
    await settings.getByRole('button', { name: /^When the work is done/ }).click()
    await page.keyboard.press('Tab')
    const next = settings.getByRole('button', { name: /^Limits and money/ })
    await expect(next).toBeFocused()
    expect(await next.evaluate(row => getComputedStyle(row).outlineStyle)).toBe('solid')

    // The same ⚙ closes it, throwing away what was not saved; the message is still being typed.
    await gear.click()
    await expect(settings).toHaveCount(0)
    await expect(page.getByLabel('Message', { exact: true })).toHaveValue('a message not sent yet')
    await gear.click()
    await settings.getByRole('button', { name: /^Limits and money/ }).click()
    await expect(settings.getByLabel('Stop the work on a message over this many tokens')).toHaveValue('')
    // A page chosen on the rail closes it too.
    await rail(page, 'Work').click()
    await expect(settings).toHaveCount(0)
    await expect(page.getByRole('heading', { name: 'Work', exact: true })).toBeVisible()
  })
}

test('the Project page’s header reads at a narrow window: the title shows and the path is not a one-letter column', async ({
  page,
}) => {
  await page.setViewportSize({ width: 420, height: 800 })
  await openFreshConversation(page)
  await projectPage(page)
  const region = page.getByRole('dialog', { name: /^Project · / })
  const title = region.getByRole('heading', { level: 2 })
  await expect(title).toBeVisible()
  const path = region.locator('.settings-order')
  await expect(path).toBeVisible()
  const [t, p] = [await title.boundingBox(), await path.boundingBox()]
  expect(t && t.y >= 0 && t.y + t.height <= 800 && t.x >= 0 && t.x + t.width <= 420, 'the title is in view').toBe(true)
  expect(p?.width ?? 0, 'the path is wider than one letter').toBeGreaterThanOrEqual(150)
})

for (const theme of ['light', 'dark'] as const)
  test(`the Project page opens in a window over the chat from ⚙ beside the folder button, the Chats page’s folder heading and a chat’s row, and its one Save sends what changed (${theme})`, async ({
    page,
  }) => {
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await openFreshConversation(page)
    const form = await projectPage(page)
    const region = page.getByRole('dialog', { name: /^Project · / })
    await expect(form).toBeVisible()
    await expect(region).toHaveAttribute('aria-modal', 'true')
    // (The chat stays as it is behind it; Settings is not opened.)
    await expect(page.getByLabel('Message', { exact: true })).toBeVisible()
    await expect(page.getByRole('form', { name: 'How agents work' })).toHaveCount(0)
    for (const group of [
      'Commands',
      'Tests and git',
      'New chats here start with',
      'Memory',
      'Limits',
      'Runs without asking',
    ])
      await expect(form.getByRole('heading', { name: group, exact: true })).toBeVisible()
    await expect(form.getByRole('table', { name: 'Parts of this folder' })).toBeVisible()
    await expect(region.getByRole('region', { name: 'Delete project' })).toBeVisible()
    // One Save, of what changed alone.
    const sent = page.waitForRequest(r => r.method() === 'PATCH' && /\/api\/projects\/[^/]+$/.test(r.url()))
    await form.getByLabel('Measure command').fill('python measure.py')
    await form.getByRole('button', { name: 'Save' }).click()
    expect((await sent).postDataJSON()).toEqual({ measure_command: 'python measure.py' })
    await expect(form.getByRole('status').last()).toHaveText('Saved')
    await shot(page, `35-project-page-${theme}`)
    if (theme === 'dark') expect((await region.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    // Esc closes it, the focus back on ⚙.
    await page.keyboard.press('Escape')
    await expect(region).toHaveCount(0)
    await expect(page.getByRole('banner').getByRole('button', { name: 'Project page', exact: true })).toBeFocused()
    // From the Chats page: the open chat's folder's heading, the chat left open; Settings' list is not shown.
    await rail(page, 'Chats').click()
    const chats = page.locator('.conv-page')
    const heading = chats.getByRole('button', { name: 'Project page of project', exact: true })
    await expect(heading).toHaveAttribute('title', 'Project page of project')
    // Each chat of the folder has its own, beside Archive (0.1.11).
    const row = chats.getByRole('button', { name: /^Project page of project, from / }).first()
    // (At 420 px the heading's row wraps: its button and a chat's in view, nothing of the page scrolls sideways.)
    await page.setViewportSize({ width: 420, height: 900 })
    for (const button of [heading, row])
      await expect
        .poll(async () => {
          const box = (await button.boundingBox())!
          return box.x >= 0 && box.x + box.width <= 420
        })
        .toBe(true)
    expect(await chats.evaluate(root => root.scrollWidth <= root.clientWidth)).toBe(true)
    await page.setViewportSize({ width: 1440, height: 900 })
    await heading.click()
    await expect(form.getByLabel('Measure command')).toHaveValue('python measure.py')
    // (Over Chats, which stays as it is behind it.)
    await expect(chats).toBeVisible()
    await expect(page.getByRole('navigation', { name: 'Settings sections' })).toHaveCount(0)
    await region.getByRole('button', { name: 'Close the project page' }).click()
    await expect(region).toHaveCount(0)
    await row.click()
    await expect(form).toBeVisible()
    await page.keyboard.press('Escape')
    await expect(region).toHaveCount(0)
    await expect(row).toBeFocused()
  })
