import { writeFileSync } from 'node:fs'
import path from 'node:path'
import { expect, test, type APIRequestContext, type Locator, type Page } from './fixtures'
import { contrasts, openFreshConversation, OWN, rail, shot } from './helpers'
import { READY } from '../src/tools/ready'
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
    const ids = new Set<string>(
      [...memory.proposals, ...memory.core, ...memory.journal].map((r: { id: string }) => r.id),
    )
    for (const id of ids) await request.post(`/api/memory/${id}/reject`, { headers: OWN })
    await request.put(`/api/projects/${project.id}/rules`, { headers: OWN, data: { rules: '' } })
  }
}

for (const theme of ['light', 'dark'] as const) {
  test(`the Tools page with no server: an empty meadow and the ready ones; one that needs a key asks for it in place (${theme})`, async ({
    page,
  }) => {
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await openFreshConversation(page)
    await rail(page, 'Tools').click()
    const servers = page.getByRole('tabpanel', { name: /^Servers/ })
    const adds = servers.getByRole('button', { name: /^Add / })
    await expect(adds).toHaveCount(8)
    await expect(servers.getByText('Nothing planted yet')).toBeVisible()
    // two beside each other, not a column of them
    const [first, second] = [await adds.nth(0).boundingBox(), await adds.nth(1).boundingBox()]
    expect(first!.y).toBe(second!.y)
    // the title, the search and "Add your own" on one row
    const [title, add] = [
      await page.getByRole('heading', { name: 'Tools', exact: true }).boundingBox(),
      await page.getByRole('button', { name: 'Add your own' }).boundingBox(),
    ]
    expect(Math.abs(title!.y + title!.height / 2 - (add!.y + add!.height / 2))).toBeLessThan(4)
    await expect(page.locator('.composer-warning')).toHaveCount(0)
    await shot(page, `60c-tools-${theme}`)
    // the line's ⓘ opened, so that what is behind it is measured too
    await servers.locator('.tools-lead').getByRole('button', { name: 'About this' }).click()
    await readable(page, page.locator('.tools-page'))
    await page.keyboard.press('Escape')

    // The search is by what one does; the key is asked for in place, and nothing is added, started or downloaded.
    await page.getByRole('searchbox', { name: 'Search what your agents could do' }).fill('supabase')
    await expect(adds).toHaveCount(1)
    await adds.click()
    await expect(page.getByLabel('Supabase access token')).toBeFocused()
    expect(await (await page.request.get('/api/mcp-servers')).json()).toEqual([])
    await readable(page, page.locator('.tools-page'), 12)
    // as narrow as a phone, nothing scrolls sideways
    await page.setViewportSize({ width: 420, height: 900 })
    expect(await page.locator('.tools-page').evaluate(sideways)).toBe(false)
  })

  test(`the meadow: a ready server added with one press asks before it starts; thirty servers stand in rows (${theme})`, async ({
    page,
    request,
  }) => {
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    try {
      await openFreshConversation(page)
      await rail(page, 'Tools').click()
      await page.getByRole('button', { name: 'Add Context7' }).click()
      const ask = page.getByRole('region', { name: 'Read its tools?' })
      await expect(ask).toContainText(
        'from the internet before it starts. The server runs on this machine with your rights.',
      )
      await expect(ask).toContainText(/npx -y @upstash\/context7-mcp@[\d.]+/)
      await expect(ask).toContainText('Licence MIT.')
      await expect(ask).toBeFocused()
      const flowers = page.getByRole('list', { name: 'Servers' }).getByRole('button')
      await expect(flowers).toHaveText('Context7 Not started yet')
      // nothing was started by adding it
      expect(await (await request.get('/api/mcp-servers')).json()).toMatchObject([{ read_at: null, tools: [] }])
      await readable(page, page.locator('.tools-page'))
      // each of the others is one KOLONİ takes, as its Add sends it
      for (const { name, command, env, ask: value } of READY.slice(1)) {
        const sent = { name, command, env: { ...env, ...(value && { [value.variable]: 'not-a-real-key' }) } }
        expect((await request.post('/api/mcp-servers', { headers: OWN, data: sent })).status(), name).toBe(201)
      }
      for (let n = READY.length; n < 30; n++)
        await request.post('/api/mcp-servers', { headers: OWN, data: { name: `one-${n}`, command: ['one', `${n}`] } })
      await page.reload()
      await rail(page, 'Tools').click()
      await expect(flowers).toHaveCount(30)
      // in rows in a box of their own: what else there is stays in reach under them
      expect((await page.locator('.meadow').boundingBox())!.height).toBeLessThanOrEqual(500)
      await flowers.last().click()
      await expect(flowers.last()).toBeInViewport()
      await shot(page, `60c-meadow-${theme}`)
      for (const width of [1440, 420]) {
        await page.setViewportSize({ width, height: 900 })
        expect(await page.locator('.tools-page').evaluate(sideways)).toBe(false)
      }
    } finally {
      for (const { id } of (await (await request.get('/api/mcp-servers')).json()) as { id: string }[])
        await request.delete(`/api/mcp-servers/${id}`, { headers: OWN })
    }
  })

  test(`the Memory page as cells: the search and the three ways on top, the two parts' tabs, what waits in one box, the core and the journal beside your words (${theme})`, async ({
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
      // The lead puts a note forward for the core.
      await page.getByLabel('Message', { exact: true }).fill('note the port')
      await page.getByRole('button', { name: 'Send', exact: true }).click()
      await expect(
        page.getByRole('region', { name: 'Chat' }).getByText('Noted where the port is set. It waits for you.'),
      ).toBeVisible({ timeout: 15_000 })

      await rail(page, 'Memory').click()
      // The first part is open, its tab saying what waits in it; History holds what the specs before put away too.
      // (The note would take the place of the fact on the port: it waits, and is not in the journal.)
      const memory = await (await request.get(`/api/projects/${project.id}/memory`)).json()
      expect(memory.past.length).toBeGreaterThan(0)
      const tabs = page.getByRole('tablist', { name: 'Memory’s parts' }).getByRole('tab')
      await expect(tabs.first()).toHaveText('What the project knows 1 waits for your word')
      await expect(tabs.first()).toHaveAttribute('aria-selected', 'true')
      await expect(page.locator('.memory-history > summary')).toHaveText(
        `History ${memory.decisions.length + memory.past.length}`,
      )
      await expect(page.getByRole('region', { name: 'Facts', exact: true }).getByRole('article')).toHaveCount(2)
      // The search over everything first, then the three ways, the tabs, what waits in its box; the core at the left
      // of your words.
      const box = (name: string) => page.getByRole('region', { name, exact: true }).boundingBox()
      const search = (await box('Search'))!
      const ways = (await page.getByRole('list', { name: 'How memory reaches an agent' }).boundingBox())!
      const tablist = (await page.getByRole('tablist', { name: 'Memory’s parts' }).boundingBox())!
      const waits = (await box('Waits for you'))!
      const facts = (await box('Facts'))!
      const words = (await box('Your words'))!
      expect(search.y).toBeLessThan(ways.y)
      expect(ways.y).toBeLessThan(tablist.y)
      expect(tablist.y).toBeLessThan(waits.y)
      expect(waits.y).toBeLessThan(facts.y)
      expect(facts.x + facts.width).toBeLessThanOrEqual(words.x)
      // In sight at once: what waits, with its Approve and Reject.
      await expect(
        page.getByRole('region', { name: 'Waits for you' }).getByRole('button', { name: 'Approve', exact: true }),
      ).toBeVisible()
      await shot(page, `60c-memory-${theme}`)
      await page.getByRole('button', { name: '＋ Add a fact' }).click()
      await page.getByRole('region', { name: 'Add a fact' }).getByText('Subject, file and lines').click()
      const rules = page.getByRole('region', { name: 'This project’s rules' }).getByLabel('Rules')
      await expect(rules).toHaveValue('Sign every commit.')
      await readable(page, page.locator('.memory-page'))
      // History unfolded, and the sources part, read as well, in both widths.
      await page.locator('.memory-history > summary').click()
      await readable(page, page.locator('.memory-page'))
      // (a draft typed in one part is there when you come back from the other: the page is not made anew)
      await rules.fill('Sign every commit. Not saved yet.')
      await tabs.last().click()
      await expect(page.locator('.knowledge-page')).toBeVisible()
      // (this project's sources may be only the two offered: fewer pieces of text)
      await readable(page, page.locator('.memory-page'), 8)
      await tabs.first().click()
      await expect(rules).toHaveValue('Sign every commit. Not saved yet.')
      await expect(page.locator('.memory-history')).toHaveAttribute('open', '')
    } finally {
      await clearMemory(request)
    }
  })
}
