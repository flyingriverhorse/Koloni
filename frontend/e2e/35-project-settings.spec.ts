import { expect, test, type APIRequestContext, type Page } from './fixtures'
import {
  OWN,
  appSettings,
  contrasts,
  openFreshConversation,
  projectPage,
  rail,
  rarelyNeeded,
  settingsSaved,
  shot,
} from './helpers'

test.use({ viewport: { width: 1440, height: 900 } })

const SECTIONS = ['How agents work', 'When you’re asked', 'Limits and money', 'Memory and web', 'Voice', 'Your data']

// What this spec changes starts and ends as a fresh project has it: the backend is shared with the other specs.
async function putBack({ request }: { request: APIRequestContext }) {
  const [project] = await (await request.get('/api/projects')).json()
  if (project) await request.patch(`/api/projects/${project.id}`, { headers: OWN, data: { measure_command: '' } })
  // (the app's: every project's since 0.1.11)
  await request.patch('/api/settings', {
    headers: OWN,
    data: { canary: true, search_order: 'builtin', turn_token_limit: null, new_chat_mode: 'full_auto' },
  })
  await request.put('/api/answer-in', { headers: OWN, data: { answer_in: null } })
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
  await expect(page.getByRole('region', { name: 'How agents work', exact: true })).toBeVisible()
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
  await expect(page.getByRole('region', { name: 'How agents work', exact: true })).toBeVisible()
  await page.waitForTimeout(400) // (a move would take 200 ms)
  expect(await viewport(page)).toBe(before)
  await gear.click()
  await settled(page)
  expect(await viewport(page)).toBe(before)
  expect(await lead.boundingBox()).toEqual(where)
})

test('a test key is planted until it is switched off, and off it stays so', async ({ page }) => {
  await openFreshConversation(page)
  // (When you’re asked, rarely needed; every project’s since 0.1.11)
  const settings = await appSettings(page, 'When you’re asked')
  const planted = settings.getByRole('switch', { name: /^Planted test key/ })
  await rarelyNeeded(settings)
  await expect(planted).toBeChecked()
  await planted.uncheck()
  await settingsSaved(page)
  await page.reload()
  await appSettings(page, 'When you’re asked')
  // (Yours now: the fold says so before it is opened.)
  await expect(settings.getByRole('button', { name: /^Rarely needed/ })).toHaveAccessibleName(
    'Rarely needed (2) Yours: Planted test key (canary), off',
  )
  await rarelyNeeded(settings)
  await expect(planted).not.toBeChecked()
})

test('Full access asks first: Esc and the no leave the page as it was, and nothing is sent', async ({ page }) => {
  await openFreshConversation(page)
  const sent: string[] = []
  page.on('request', r => r.method() === 'PATCH' && sent.push(r.url()))
  const settings = await appSettings(page, 'How agents work')
  const question = settings.getByRole('alertdialog', { name: 'Use Full access in every chat you start?' })
  // (In the browser itself: its scrollIntoView gives a promise, which once emptied the whole page as the question went.)
  await settings.getByRole('radio', { name: 'Full access' }).click()
  await expect(question.getByRole('button', { name: 'Keep Full auto' })).toBeFocused()
  for (const dark of [true, false]) {
    await page.evaluate(on => document.documentElement.classList.toggle('dark', on), dark)
    await expect
      .poll(async () => (await question.evaluate(contrasts)).filter(piece => piece.ratio < 4.5), `dark: ${dark}`)
      .toEqual([])
  }
  await page.keyboard.press('Escape')
  await expect(question).toHaveCount(0)
  await expect(settings.getByRole('radio', { name: 'Full auto' })).toBeFocused()
  await settings.getByRole('radio', { name: 'Full access' }).click()
  await question.getByRole('button', { name: 'Keep Full auto' }).click()
  await expect(question).toHaveCount(0)
  await expect(settings.getByRole('radio', { name: 'Full auto' })).toBeChecked()
  expect(sent).toEqual([])
})

test('a double click on Full access never answers its question, wherever the row stands in a low window', async ({
  page,
}) => {
  await openFreshConversation(page)
  const settings = await appSettings(page, 'How agents work')
  const full = settings.getByRole('radio', { name: 'Full access' })
  const question = settings.getByRole('alertdialog')
  await page.setViewportSize({ width: 700, height: 240 })
  // (The question comes into view as it opens, and the page moves under the pointer: at one of these places
  // "Use Full access" is where the second press is.)
  for (let top = 72; top < 216; top += 12) {
    const at = await full.evaluate((radio, y) => {
      const label = radio.closest('label')!
      document.querySelector('.st-page')!.scrollTop += label.getBoundingClientRect().top - y
      const box = label.getBoundingClientRect()
      return { x: box.x + 12, y: box.y + box.height / 2 }
    }, top)
    await page.mouse.dblclick(at.x, at.y)
    await expect(question, `the row at ${top}`).toBeVisible()
    await expect(full).not.toBeChecked()
    await question.getByRole('button', { name: 'Keep Full auto' }).click()
    await expect(question).toHaveCount(0)
  }
})

test('what is typed in one field and the Undo or the yes pressed next both hold', async ({ page }) => {
  await openFreshConversation(page)
  const sent: unknown[] = []
  page.on('request', r => {
    if (r.method() === 'PATCH' && /\/api\/settings$/.test(r.url())) sent.push(r.postDataJSON())
  })
  await appSettings(page, 'Memory and web')
  const settings = page.getByRole('region', { name: 'Settings', exact: true })
  await settings.getByRole('radio', { name: 'A CLI first' }).click()
  await settingsSaved(page)
  await settings.getByRole('button', { name: 'Voice', exact: true }).click()
  await rarelyNeeded(settings)
  // (This browser's own: saved, and said, before the click is through - unlike what goes to the server.)
  const speaks = settings.getByLabel('How the Orchestrator speaks')
  await speaks.fill('short')
  await settings.getByRole('button', { name: 'Undo' }).click()
  await expect.poll(() => sent).toEqual([{ search_order: 'cli' }, { search_order: 'builtin' }])
  await expect(speaks).toHaveValue('short')

  await settings.getByRole('button', { name: 'How agents work', exact: true }).click()
  await settings.getByRole('radio', { name: 'Full access' }).click()
  const language = settings.getByLabel('Answer in')
  await language.fill('Turkish')
  await settings.getByRole('button', { name: 'Use Full access' }).click()
  await expect.poll(() => sent.at(-1)).toEqual({ new_chat_mode: 'full_access' })
  await settingsSaved(page)
  await expect(language).toHaveValue('Turkish')
  await expect(settings.getByRole('radio', { name: 'Full access' })).toBeChecked()
})

for (const theme of ['light', 'dark'] as const) {
  test(`Settings is a page of sections, one list, opened and closed by ⚙ on the rail, each change saved at once (${theme})`, async ({
    page,
  }) => {
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await openFreshConversation(page)
    const gear = page.getByRole('navigation', { name: 'Main' }).getByRole('button', { name: 'Settings' })
    const settings = page.getByRole('region', { name: 'Settings', exact: true })
    const section = (name: string) => settings.getByRole('button', { name, exact: true })
    // A message being typed is still there when the page closes: the canvas was only hidden under it.
    await page.getByLabel('Message', { exact: true }).fill('a message not sent yet')

    await gear.click()
    await expect(settings).toBeVisible()
    await expect(page.getByLabel('Message', { exact: true })).toBeHidden()
    for (const name of SECTIONS) {
      const row = section(name)
      await row.click()
      await expect(row).toHaveAttribute('aria-current', 'true')
      await shot(page, `35-settings-${name.toLowerCase().replace(/’/g, '').replace(/ /g, '-')}-${theme}`)
    }

    // A short explanation behind ⓘ opens from its button over the page, inside the window however narrow it is; Esc closes it alone.
    await section('Limits and money').click()
    await rarelyNeeded(settings)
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

    // Each change is sent alone, at once: a field as it is left for another section, then the control pressed there.
    const sent: unknown[] = []
    page.on('request', r => {
      if (r.method() === 'PATCH' && /\/api\/settings$/.test(r.url())) sent.push(r.postDataJSON())
    })
    const tokens = settings.getByLabel('Tokens one message’s work may take')
    await tokens.fill('5000')
    await section('Memory and web').click()
    await settings.getByRole('radio', { name: 'A CLI first' }).click()
    await expect.poll(() => sent).toEqual([{ turn_token_limit: 5000 }, { search_order: 'cli' }])
    await settingsSaved(page)
    await expect(settings.getByRole('button', { name: 'Save', exact: true })).toHaveCount(0)
    const toast = await settings.locator('.st-toast').evaluate(contrasts)
    expect(toast.length).toBeGreaterThan(0)
    expect(toast.filter(piece => piece.ratio < 4.5)).toEqual([])
    // Undo takes back the last one alone.
    await settings.getByRole('button', { name: 'Undo' }).click()
    await expect(settings.getByRole('radio', { name: 'The built-in first' })).toBeChecked()
    await expect.poll(() => sent.at(-1)).toEqual({ search_order: 'builtin' })
    // What cannot be saved is not sent: its row says the rule, its section that something waits.
    await section('Limits and money').click()
    await expect(tokens).toHaveValue(/^5,?000$/)
    await tokens.fill('lots')
    await page.keyboard.press('Enter')
    await expect(settings.getByText('Not saved. A whole number above zero, or empty for no limit.')).toBeVisible()
    await expect(section('Limits and money')).toHaveAccessibleDescription('Something is not saved')
    expect(sent).toHaveLength(3)
    await shot(page, `35-settings-not-saved-${theme}`)

    // Every piece of text of the page - the list, each section with what is folded in it, its picture - reads at 4.5 or
    // more, in both themes.
    for (const name of SECTIONS) {
      await section(name).click()
      const fold = settings.locator('.st-fold[aria-expanded="false"]')
      if (await fold.count()) await fold.click()
      await settings
        .locator('.hint-bubble')
        .evaluateAll(hints => hints.forEach(hint => ((hint as HTMLElement).hidden = false)))
      await settled(page)
      await expect
        .poll(async () => (await settings.evaluate(contrasts)).filter(piece => piece.ratio < 4.5), name)
        .toEqual([])
    }

    // The keyboard goes down the list, and where it is shows.
    await section('Limits and money').click()
    await page.keyboard.press('Tab')
    const next = section('Memory and web')
    await expect(next).toBeFocused()
    expect(await next.evaluate(row => getComputedStyle(row).outlineStyle)).toBe('solid')

    // The same ⚙ closes it, a field being typed in saved as it is left; the message is still being typed.
    await tokens.fill('6000')
    await gear.click()
    await expect(settings).toHaveCount(0)
    await expect(page.getByLabel('Message', { exact: true })).toHaveValue('a message not sent yet')
    await expect.poll(() => sent.at(-1)).toEqual({ turn_token_limit: 6000 })
    await gear.click()
    await section('Limits and money').click()
    await expect(tokens).toHaveValue(/^6,?000$/)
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
  test(`the Project page opens in a window over the chat from ⚙ beside the folder button and from the Chats page, and its one Save sends what changed (${theme})`, async ({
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
    await expect(page.getByRole('region', { name: 'Settings', exact: true })).toHaveCount(0)
    for (const group of ['Commands', 'Tests and git', 'New chats here start with', 'Memory', 'Runs without asking'])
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
    // From the Chats page: the open project's, over the list, the chat left open; Settings' list is not shown.
    await rail(page, 'Chats').click()
    const chats = page.locator('.conv-page')
    const heading = chats.getByRole('button', { name: 'Project page of project', exact: true })
    await expect(heading).toHaveAttribute('title', 'Project page of project')
    // (At 420 px its row wraps: the button in view, nothing of the page scrolls sideways.)
    await page.setViewportSize({ width: 420, height: 900 })
    await expect
      .poll(async () => {
        const box = (await heading.boundingBox())!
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
  })
