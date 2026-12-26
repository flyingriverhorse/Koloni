import { mkdirSync, rmSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { expect, test, type APIRequestContext, type Locator, type Page } from './fixtures'
import { asACard, contrasts, openFreshConversation, OWN, rail, shot } from './helpers'
import { PROJECT_DIR } from './paths.mjs'

// Slice 60c: the Tools and Memory pages read at a glance - in both themes, every text at a
// contrast of 4.5 or more, and neither scrolls sideways in a window 1024 px wide.
test.use({ viewport: { width: 1440, height: 900 } })

const sideways = (root: Element) =>
  root.scrollWidth > root.clientWidth || document.documentElement.scrollWidth > window.innerWidth

async function readable(page: Page, root: Locator, least = 15) {
  const all = await root.evaluate(contrasts)
  expect(all.length).toBeGreaterThan(least)
  expect(all.filter(piece => piece.ratio < 4.5)).toEqual([])
  await page.setViewportSize({ width: 1024, height: 900 })
  expect(await root.evaluate(sideways)).toBe(false)
  await page.setViewportSize({ width: 1440, height: 900 })
}

/** Everything in effect or waiting goes to Past, and the rules are emptied: the specs after start from an empty memory. */
async function clearMemory(request: APIRequestContext) {
  for (const project of (await (await request.get('/api/projects')).json()) as { id: string }[]) {
    const memory = await (await request.get(`/api/projects/${project.id}/memory`)).json()
    const ids = new Set<string>([...memory.core, ...memory.journal].map((r: { id: string }) => r.id))
    for (const id of ids) await request.post(`/api/memory/${id}/reject`, { headers: OWN })
    await request.put(`/api/projects/${project.id}/rules`, { headers: OWN, data: { rules: '' } })
  }
}

for (const theme of ['light', 'dark'] as const) {
  test(`the Tools page with no server offers common servers, and a card only fills the form (${theme})`, async ({
    page,
  }) => {
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await openFreshConversation(page)
    await rail(page, 'Tools').click()
    const cards = page.getByRole('region', { name: 'Start from a common server' }).getByRole('button')
    await expect(cards).toHaveCount(8)
    await expect(page.locator('form.tools-editor')).toBeHidden()
    // side by side, not a column of them
    const [first, second] = [await cards.nth(0).boundingBox(), await cards.nth(1).boundingBox()]
    expect(first!.y).toBe(second!.y)
    await expect(cards.first()).toContainText('May download @modelcontextprotocol/server-filesystem when it starts')
    // As its mockup (0.1.0-ui, layout A): across the page, the title and its Add menu on one row, the Servers tab's one line over the cards.
    const [title, add] = [
      await page.getByRole('heading', { name: 'Tools' }).boundingBox(),
      await page.getByRole('button', { name: 'Add', exact: true }).boundingBox(),
    ]
    expect(Math.abs(title!.y + title!.height / 2 - (add!.y + add!.height / 2))).toBeLessThan(4)
    expect((await page.locator('.tools-cards .tools-cards-grid').boundingBox())!.width).toBeGreaterThan(800)
    const lead = page.locator('#tools-panel-servers .tools-lead')
    expect((await lead.boundingBox())!.y).toBeLessThan((await cards.first().boundingBox())!.y)
    await expect(page.locator('.composer-warning')).toHaveCount(0)
    await shot(page, `60c-tools-${theme}`)
    // the line's ⓘ opened, so that what is behind it is measured too
    await lead.getByRole('button', { name: 'About this' }).click()
    await readable(page, page.locator('.tools-page'))

    // A card fills the form, and the token is left to you: nothing is added, started or downloaded.
    await page.getByRole('button', { name: /^GitHub/ }).click()
    await expect(page.getByLabel('Name', { exact: true })).toHaveValue('github')
    await expect(page.getByLabel('Value 1', { exact: true })).toHaveValue('')
    await expect(page.getByLabel('Value 1', { exact: true })).toBeFocused()
    expect(await (await page.request.get('/api/mcp-servers')).json()).toEqual([])
    await readable(page, page.locator('.tools-page'))
  })

  test(`the Memory page: a cell for each folder, one thing read beside it, one click to remove and to undo (${theme})`, async ({
    page,
    request,
  }) => {
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await clearMemory(request)
    writeFileSync(path.join(PROJECT_DIR, 'settings.txt'), '# settings\nThe service listens on port 8123.\n')
    await openFreshConversation(page)
    const [project]: { id: string }[] = await (await request.get('/api/projects')).json()
    const write = (data: object) => request.post(`/api/projects/${project.id}/memory`, { headers: OWN, data })
    try {
      expect(
        (
          await write({ text: 'The service listens on port 8000.', about: 'port', file: 'settings.txt', start_line: 1 })
        ).status(),
      ).toBe(201)
      mkdirSync(path.join(PROJECT_DIR, 'ci'), { recursive: true })
      writeFileSync(path.join(PROJECT_DIR, 'ci', 'rules.txt'), 'signed off\n')
      expect(
        (
          await write({ text: 'Commits are signed off.', about: 'commits', file: 'ci/rules.txt', start_line: 1 })
        ).status(),
      ).toBe(201)
      const gone = await write({ text: 'The host is example.', about: 'host' })
      await request.post(`/api/memory/${(await gone.json()).id}/reject`, { headers: OWN })
      await request.put(`/api/projects/${project.id}/rules`, { headers: OWN, data: { rules: 'Sign every commit.' } })
      // The lead writes down what it learned.
      await page.getByLabel('Message', { exact: true }).fill('note the port')
      await page.getByRole('button', { name: 'Send', exact: true }).click()
      await expect(page.getByRole('region', { name: 'Chat' }).getByText('Noted where the port is set.')).toBeVisible({
        timeout: 15_000,
      })

      await rail(page, 'Memory').click()
      const tabs = page.getByRole('tablist', { name: 'Memory’s parts' }).getByRole('tab')
      await expect(tabs.first()).toHaveText('Learned 3')
      await expect(tabs.first()).toHaveAttribute('aria-selected', 'true')
      const hive = page.getByRole('group', { name: /^The hive/ })
      const read = page.getByRole('region', { name: 'Read' })
      const rows = page.getByRole('list', { name: 'What the project learned' }).getByRole('listitem')
      const cell = (name: string) => hive.getByRole('button', { name })
      const row = (name: string) => rows.getByRole('button', { name })
      const title = read.getByRole('heading', { level: 3 })
      await expect(cell('Whole project: 2 sentences')).toBeVisible()
      await expect(cell('ci: 1 sentence')).toBeVisible()
      await expect(rows).toHaveCount(3)
      // (no graphics card where this runs, or one the page takes for none: the flat comb)
      await expect(hive).toHaveClass(/hive-flat/)
      await shot(page, `60c-memory-${theme}`)
      // The page itself stands still, whatever is read: only the part beside the hive scrolls.
      for (const height of [900, 620]) {
        await page.setViewportSize({ width: 1280, height })
        const page_ = page.locator('.memory-page')
        expect(await page_.evaluate(it => it.scrollHeight - it.clientHeight)).toBeLessThanOrEqual(0)
        const [box, all] = [(await read.boundingBox())!, (await page_.boundingBox())!]
        expect(box.y + box.height).toBeLessThanOrEqual(all.y + all.height)
      }

      // By keyboard: a folder is a button, and its sentences are in the list beside it.
      await cell('ci: 1 sentence').focus()
      await page.keyboard.press('Enter')
      await expect(title).toHaveText('ci')
      await expect(rows).toHaveCount(1)
      await row('Commits are signed off.').press('Enter')
      await expect(title).toHaveText('Commits are signed off.')
      await expect(title).toBeFocused()
      await read.getByRole('button', { name: '‹ ci' }).click()
      await read.getByRole('button', { name: '‹ All folders' }).click()

      // Two rest on the same file: one read, it names the other and why, a line goes there, and the rest dims.
      await row('The service listens on port 8123.').click()
      const near = read.getByRole('list', { name: 'Goes with' })
      await expect(near).toContainText('both about settings.txt')
      await expect(hive.locator('.comb-thread')).toHaveCount(1)
      await expect(hive.locator('.comb-light.comb-dim')).toHaveCount(1)
      await near.getByRole('button', { name: 'The service listens on port 8000.' }).click()
      await expect(title).toHaveText('The service listens on port 8000.')
      await expect(title).toBeFocused()

      // Removed, its light goes and the cell stays, dark; undone, both are back.
      await hive.locator('.hive-light').last().click()
      await expect(title).toHaveText('Commits are signed off.')
      await read.getByRole('button', { name: 'Remove' }).click()
      await expect(title).toHaveText('2 sentences')
      await expect(cell('ci: no sentences')).toBeVisible()
      await expect(rows.locator('button:focus')).toHaveCount(1)
      await page.getByRole('button', { name: 'Undo', exact: true }).click()
      await expect(cell('ci: 1 sentence')).toBeVisible()
      await expect(rows).toHaveCount(3)

      // Corrected, it is yours, and it is read on.
      await row('Commits are signed off.').click()
      await read.getByRole('button', { name: 'Correct' }).click()
      await read.getByRole('textbox', { name: 'Sentence' }).fill('Commits are signed off by you.')
      await read.getByRole('button', { name: 'Save' }).click()
      await expect(title).toHaveText('Commits are signed off by you.')
      await read.getByRole('button', { name: /^‹ / }).click()

      // The file changes: the sentences on it are looked at first, and Still true is one click.
      writeFileSync(path.join(PROJECT_DIR, 'settings.txt'), '# settings, moved\nThe service listens on port 9000.\n')
      await page.getByRole('button', { name: 'More', exact: true }).click()
      await page.getByRole('menuitem', { name: 'Look at the sources again' }).click()
      await expect(rows.last()).toContainText('Commits are signed off by you.')
      await readable(page, page.locator('.memory-page'), 12)
      const port = rows.filter({ hasText: 'The service listens on port 8000.' })
      await port.getByRole('button', { name: 'Still true' }).click()
      await expect(port.getByRole('button', { name: 'Still true' })).toHaveCount(0)
      await port.getByRole('button').click()
      await expect(read).toContainText('still true, you said today')

      // The search sifts the list and says where else the word stands.
      const box = page.getByLabel('Search what KOLONİ knows here')
      await box.fill('sign')
      await expect(rows).toHaveCount(1)
      await page.getByRole('button', { name: '1 in Your rules' }).click()
      const rules = page.getByRole('region', { name: 'This project’s rules' }).getByLabel('Rules')
      await expect(rules).toBeFocused()
      await readable(page, page.locator('.memory-page'), 12)
      // (a draft typed in one tab is there when you come back from the other)
      await rules.fill('Sign every commit. Not saved yet.')
      await tabs.last().click()
      await expect(page.locator('.knowledge-page')).toBeVisible()
      await readable(page, page.locator('.memory-page'), 8)
      await tabs.nth(1).click()
      await expect(rules).toHaveValue('Sign every commit. Not saved yet.')

      // On a phone nothing scrolls sideways, in any tab.
      await page.setViewportSize({ width: 390, height: 844 })
      for (const tab of await tabs.all()) {
        await tab.click()
        expect(await page.locator('.memory-page').evaluate(sideways)).toBe(false)
      }
    } finally {
      await clearMemory(request)
      rmSync(path.join(PROJECT_DIR, 'ci'), { recursive: true, force: true })
    }
  })
}

/** The Memory page with one sentence, its hive drawn as with a graphics card. */
async function openHive(page: Page, request: APIRequestContext) {
  const wrong: string[] = []
  page.on('pageerror', error => wrong.push(String(error)))
  await asACard(page)
  await clearMemory(request)
  await openFreshConversation(page)
  const webgl = await page.evaluate(() => !!document.createElement('canvas').getContext('webgl2'))
  // (GitHub's Linux job is to have it: skipped there, nobody would see that the hive is not tried.)
  test.skip(!webgl && !(process.env.CI && process.platform === 'linux'), 'no WebGL in this browser')
  expect(webgl).toBe(true)
  const [project]: { id: string }[] = await (await request.get('/api/projects')).json()
  const made = await request.post(`/api/projects/${project.id}/memory`, {
    headers: OWN,
    data: { text: 'The host is example.', about: 'host' },
  })
  expect(made.status()).toBe(201)
  await rail(page, 'Memory').click()
  const hive = page.getByRole('group', { name: /^The hive/ })
  const cell = hive.getByRole('button', { name: 'Whole project: 1 sentence' })
  return { hive, cell, wrong, title: page.getByRole('region', { name: 'Read' }).getByRole('heading', { level: 3 }) }
}

/** Takes the hive by the middle of a cell and pulls it aside. */
async function drag(page: Page, cell: Locator) {
  const { x, y, width, height } = (await cell.boundingBox())!
  const [cx, cy] = [x + width / 2, y + height / 2]
  await page.mouse.move(cx, cy)
  await page.mouse.down()
  await page.mouse.move(cx + 90, cy, { steps: 3 })
  await page.mouse.up()
}

test('the hive in three dimensions: turned by hand and looked at closer, chosen from, and nothing of it left behind', async ({
  page,
  request,
}) => {
  test.setTimeout(180_000)
  try {
    await page.emulateMedia({ reducedMotion: 'reduce' })
    const { hive, cell, wrong, title } = await openHive(page, request)
    const place = () => cell.evaluate(it => it.style.transform)
    const wide = () => cell.evaluate(it => it.offsetWidth)
    const slow = { timeout: 30_000 }
    /** Does something, and waits until the hive stands otherwise. */
    const turns = async (act: () => Promise<unknown>) => {
      const before = await place()
      await act()
      await expect.poll(place, slow).not.toBe(before)
    }
    await expect(hive).toHaveClass(/hive-solid/)
    await expect.poll(place, { timeout: 60_000 }).not.toBe('')
    await turns(() => hive.getByRole('button', { name: 'Turn the hive right' }).click())
    await turns(() => hive.getByRole('button', { name: 'Turn the hive left' }).click())
    await turns(() => drag(page, cell))
    await expect(cell).toHaveAttribute('aria-pressed', 'false')
    await expect(title).toHaveText('1 sentence')
    await cell.focus()
    await turns(() => page.keyboard.press('ArrowRight'))
    let before = await wide()
    await cell.hover()
    await page.mouse.wheel(0, -200)
    await expect.poll(wide, slow).toBeGreaterThan(before)
    before = await wide()
    await hive.getByRole('button', { name: 'Closer' }).click()
    await expect.poll(wide, slow).toBeGreaterThan(before)
    await page.getByRole('button', { name: 'The host is example.' }).click()
    await expect(cell).toHaveAttribute('aria-pressed', 'true')
    // Another theme lights it anew; what is read stays.
    const dark = () => page.evaluate(() => document.documentElement.classList.contains('dark'))
    const was = await dark()
    await page.getByRole('button', { name: /^Theme: / }).click()
    expect(await dark()).toBe(!was)
    await expect(hive.getByRole('button', { name: 'Further' })).toBeDisabled(slow)
    await expect(hive.getByRole('button', { name: 'Closer' })).toBeEnabled(slow)
    await expect(hive).toHaveClass(/hive-solid/)
    await expect(page.locator('canvas.hive-canvas')).toHaveCount(1)
    await expect(title).toHaveText('The host is example.')
    // The context lost, the same page goes on with the flat comb.
    await page.evaluate(() => {
      const canvas = document.querySelector<HTMLCanvasElement>('canvas.hive-canvas')!
      canvas.getContext('webgl2')!.getExtension('WEBGL_lose_context')!.loseContext()
    })
    await expect(hive).toHaveClass(/hive-flat/, slow)
    await expect(page.locator('canvas.hive-canvas')).toHaveCount(0)
    await expect(cell).toHaveAttribute('aria-pressed', 'true')
    expect(wrong).toEqual([])
  } finally {
    await clearMemory(request)
  }
})

test('without the code that draws the hive the page has its flat comb', async ({ page, request }) => {
  try {
    let refused = 0
    await page.route('**/assets/solid-*.js', route => {
      refused++
      return route.abort()
    })
    const { hive, cell, wrong, title } = await openHive(page, request)
    await expect(hive).toHaveClass(/hive-flat/, { timeout: 15_000 })
    await cell.click()
    await expect(title).toHaveText('Whole project')
    expect(refused).toBeGreaterThan(0)
    expect(wrong).toEqual([])
  } finally {
    await clearMemory(request)
  }
})

test('where the hive is drawn too slowly the page goes on with the flat comb, and stays with it', async ({
  page,
  request,
}) => {
  test.setTimeout(180_000)
  try {
    // (each frame is told that twenty times as long went by)
    await page.addInitScript(() => {
      const real = window.requestAnimationFrame
      window.requestAnimationFrame = done => real(now => done(now * 20))
    })
    const { hive, cell, wrong } = await openHive(page, request)
    await expect(hive.getByRole('button', { name: 'Closer' })).toBeEnabled({ timeout: 60_000 })
    await expect(async () => {
      if (/hive-solid/.test((await hive.getAttribute('class'))!)) await drag(page, cell)
      await expect(hive).toHaveClass(/hive-flat/, { timeout: 5_000 })
    }).toPass({ timeout: 90_000 })
    await rail(page, 'Usage').click()
    await rail(page, 'Memory').click()
    await expect(hive).toHaveClass(/hive-flat/)
    await expect(page.locator('canvas.hive-canvas')).toHaveCount(0)
    expect(wrong).toEqual([])
  } finally {
    await clearMemory(request)
  }
})
