import { writeFileSync } from 'node:fs'
import path from 'node:path'
import { expect, test, type APIRequestContext, type Locator, type Page } from './fixtures'
import { contrasts, openFreshConversation, OWN, rail, shot } from './helpers'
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

  test(`the Memory page: a comb over one list, a cell and its row one thing, one click to remove and to undo (${theme})`, async ({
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
      expect((await write({ text: 'Commits are signed off.', about: 'commits' })).status()).toBe(201)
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
      const comb = page.getByRole('group', { name: /^The comb/ })
      const rows = page.getByRole('list', { name: 'What the project learned' }).getByRole('listitem')
      const cell = (name: string) => comb.getByRole('button', { name })
      const say = (name: string) => rows.getByRole('button', { name })
      await expect(comb.getByRole('button')).toHaveCount(3)
      await expect(rows).toHaveCount(3)
      // (the comb leaves the list in sight)
      expect((await rows.last().boundingBox())!.y).toBeLessThan(900)
      await shot(page, `60c-memory-${theme}`)

      // By keyboard: one stop in the comb, an arrow to the next cell, Enter to its row.
      await cell('Commits are signed off.').focus()
      await page.keyboard.press('ArrowRight')
      await page.keyboard.press('Enter')
      const open = rows.locator('[aria-expanded="true"].sentence-say')
      await expect(open).toHaveCount(1)
      await expect(open).toBeFocused()
      // Two rest on the same file: opened, one names the other and why, and the rest of the comb dims.
      await say('The service listens on port 8123.').click()
      const near = rows.locator('.sentence-connected')
      await expect(near).toHaveText('port, both about settings.txt')
      await expect(comb.locator('.comb-off')).toHaveCount(1)
      await near.getByRole('button', { name: 'port' }).click()
      await expect(say('The service listens on port 8000.')).toBeFocused()
      await expect(say('The service listens on port 8000.')).toHaveAttribute('aria-expanded', 'true')
      await cell('Commits are signed off.').click()
      await expect(say('Commits are signed off.')).toHaveAttribute('aria-expanded', 'true')
      await expect(open).toHaveCount(1)

      // Removed, its cell goes too; undone, both are back.
      const commits = rows.filter({ hasText: 'Commits are signed off.' })
      await commits.getByRole('button', { name: 'Remove' }).click()
      await expect(rows).toHaveCount(2)
      await expect(comb.getByRole('button')).toHaveCount(2)
      await page.getByRole('button', { name: 'Undo', exact: true }).click()
      await expect(rows).toHaveCount(3)
      await expect(cell('Commits are signed off.')).toBeVisible()

      // The file changes: the sentences on it are looked at first, and Still true is one click.
      writeFileSync(path.join(PROJECT_DIR, 'settings.txt'), '# settings, moved\nThe service listens on port 9000.\n')
      await page.getByRole('button', { name: 'More', exact: true }).click()
      await page.getByRole('menuitem', { name: 'Look at the sources again' }).click()
      await expect(rows.last()).toContainText('Commits are signed off.')
      await readable(page, page.locator('.memory-page'), 12)
      const port = rows.filter({ hasText: 'The service listens on port 8000.' })
      await port.getByRole('button', { name: 'Still true' }).click()
      await expect(port).toContainText('still true, you said today')
      await expect(port.getByRole('button', { name: 'Still true' })).toHaveCount(0)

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
    }
  })
}
