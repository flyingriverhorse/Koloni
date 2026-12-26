import { readFileSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { expect, test, type APIRequestContext, type Locator, type Page } from './fixtures'
import { contrasts, openFreshConversation, openAgentFold } from './helpers'
import { APP_URL, PROJECT_DIR, REPO_ROOT } from './paths.mjs'

const FACT = 'The service listens on port 8123.'
const SETTINGS = '# settings\nThe service listens on port 8123.\n'
const settings = path.join(PROJECT_DIR, 'settings.txt')
// What changes memory is taken only from the app's own page, which says where it is from.
const OWN = { Origin: APP_URL }

const rail = (page: Page, name: 'Memory' | 'Canvas') =>
  page.getByRole('navigation', { name: 'Main' }).getByRole('button', { name, exact: true })

async function openWindowOf(page: Page, name: RegExp) {
  await page
    .locator('.react-flow__node-agent')
    .filter({ has: page.locator('.node-title', { hasText: name }) })
    .last()
    .locator('.node-title')
    .click()
  await page.getByRole('complementary', { name: 'Inspector' }).getByRole('button', { name: 'Open window' }).click()
  return page.getByRole('region', { name: 'Agent window' })
}

/** Everything in effect or waiting goes to Past, so that each test (and the specs after) starts from an empty memory. */
async function clearMemory(request: APIRequestContext) {
  const projects: { id: string }[] = await (await request.get('/api/projects')).json()
  for (const project of projects) {
    const memory = await (await request.get(`/api/projects/${project.id}/memory`)).json()
    const ids = new Set<string>([...memory.core, ...memory.journal].map((r: { id: string }) => r.id))
    for (const id of ids) await request.post(`/api/memory/${id}/reject`, { headers: OWN })
  }
}

/** The lead reads settings.txt and puts what line 2 says forward for the core. */
async function noteThePort(page: Page) {
  await page.getByLabel('Message', { exact: true }).fill('note the port')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(page.getByRole('region', { name: 'Chat' }).getByText('Noted where the port is set.')).toBeVisible({
    timeout: 15_000,
  })
}

test.beforeEach(async ({ request }) => {
  await clearMemory(request)
  // Written before any turn of the test: a file that changed during a turn cannot back a fact.
  writeFileSync(settings, SETTINGS)
})

test.afterEach(async ({ request }) => {
  await clearMemory(request)
  writeFileSync(settings, SETTINGS)
})

test('an agent’s sentence corrected is refused beside it when your own are full, and stays the agent’s', async ({
  page,
  request,
}) => {
  await openFreshConversation(page)
  await noteThePort(page)
  const [project]: { id: string }[] = await (await request.get('/api/projects')).json()
  for (let n = 0; n < 8; n++) {
    const made = await request.post(`/api/projects/${project.id}/memory`, {
      headers: OWN,
      data: { text: `${n} ${'y'.repeat(496)}`, about: `filler ${n}` },
    })
    expect(made.status()).toBe(201)
  }
  await rail(page, 'Memory').click()
  await page.getByRole('list', { name: 'What the project learned' }).getByRole('button', { name: FACT }).click()
  const row = page.getByRole('region', { name: 'Read' })
  await expect(row).toContainText('Orchestrator learned this')
  await row.getByRole('button', { name: 'Correct' }).click()
  await row.getByRole('textbox', { name: 'Sentence' }).fill('The service listens on port 8123, everywhere.')
  await row.getByRole('button', { name: 'Save' }).click()
  await expect(row.getByRole('alert')).toContainText('your own sentences hold at most 4000 characters and have 3984')
  await row.getByRole('button', { name: 'Cancel' }).click()
  await expect(row).toContainText(FACT)
})

test('the Memory page takes every colour from the theme: its styles name none of their own', () => {
  const css = ['memory.css', 'hive.css']
    .map(file => readFileSync(path.join(REPO_ROOT, 'frontend', 'src', 'theme', file), 'utf8'))
    .join('\n')
    .replace(/\/\*[\s\S]*?\*\//g, '')
  expect(css).toContain('var(--surface)')
  // No hex, no rgb()/hsl()/color(), no colour by name: a fixed colour is right in one theme at most.
  expect(css.match(/#[0-9a-f]{3,8}\b|\b(rgba?|hsla?|oklch|oklab|color|color-mix)\(/gi)).toBeNull()
  const values = Array.from(
    css.matchAll(/(?:^|[\s;{])(?:color|background(?:-color)?|border(?:-color)?|box-shadow|outline)\s*:\s*([^;}]+)/g),
  ).map(m => m[1])
  expect(values.length).toBeGreaterThan(10)
  for (const value of values) {
    expect(value.replace(/var\(--[\w-]+\)/g, '')).not.toMatch(
      /\b(white|black|gr[ae]y|red|green|blue|yellow|orange|purple|silver)\b/,
    )
  }
})

test('in the dark theme every text of the Memory page stands out from what it is on (contrast 4.5 or more)', async ({
  page,
  request,
}, testInfo) => {
  await page.addInitScript(() => localStorage.setItem('koloni-theme', 'dark'))
  await openFreshConversation(page)
  await expect(page.locator('html')).toHaveClass(/\bdark\b/)
  // Something in every part of the page: a fact, one removed, rules, and what an
  // agent learned.
  const [project]: { id: string }[] = await (await request.get('/api/projects')).json()
  const write = (data: object) => request.post(`/api/projects/${project.id}/memory`, { headers: OWN, data })
  expect(
    (
      await write({ text: 'The service listens on port 8000.', about: 'port', file: 'settings.txt', start_line: 1 })
    ).status(),
  ).toBe(201)
  const gone = await write({ text: 'The host is example.', about: 'host' })
  await request.post(`/api/memory/${(await gone.json()).id}/reject`, { headers: OWN })
  await request.put(`/api/projects/${project.id}/rules`, { headers: OWN, data: { rules: 'Sign every commit.' } })
  try {
    await noteThePort(page)
    await rail(page, 'Memory').click()
    const memory = page.locator('.memory-page')
    const learned = page.getByRole('list', { name: 'What the project learned' })
    await learned.getByRole('button', { name: FACT }).click()
    // No colour is on its way from one theme to the other.
    await expect(page.locator('html')).not.toHaveClass(/theme-switching/)

    const shot = testInfo.outputPath('memory-dark.png')
    await memory.screenshot({ path: shot })
    await testInfo.attach('the Memory page in the dark theme', { path: shot, contentType: 'image/png' })

    // Each tab, and History in the hive's place.
    const all: ReturnType<typeof contrasts> = await memory.evaluate(contrasts)
    const measured = async (shown: Locator) => {
      await expect(shown).toBeVisible()
      all.push(...(await memory.evaluate(contrasts)))
    }
    await page.getByRole('button', { name: 'More', exact: true }).click()
    await page.getByRole('menuitem', { name: /^History/ }).click()
    await expect(page.getByRole('region', { name: 'Recent decisions' }).getByRole('listitem')).not.toHaveCount(0)
    await measured(page.getByRole('region', { name: 'Removed or replaced' }).getByRole('article').first())
    await page.getByRole('tab', { name: /^Your rules/ }).click()
    await measured(page.getByRole('textbox', { name: 'Rules' }))
    await page.getByRole('tab', { name: /^Sources/ }).click()
    await measured(page.locator('.knowledge-page'))
    // The sentences themselves, the plain line under each, and the page's muted words are among them.
    for (const cls of [/\bsentence-say\b/, /\bsentence-facts\b/, /\bmuted\b/, /\bmemory-text\b/])
      expect(all.filter(piece => cls.test(piece.cls)).length, String(cls)).toBeGreaterThan(0)
    expect(all.length).toBeGreaterThan(40)
    expect(all.filter(piece => piece.ratio < 4.5)).toEqual([])
    // And they are the theme's dark colours, not the light ones under another name.
    expect(all.find(piece => /\bsentence-say\b/.test(piece.cls))?.color).toBe('228,230,234')
  } finally {
    await request.put(`/api/projects/${project.id}/rules`, { headers: OWN, data: { rules: '' } })
  }
})

test('what an agent was given says how its source stands now, read again when its window opens', async ({ page }) => {
  await openFreshConversation(page)
  await noteThePort(page)
  // The request and the Reviewer's task name the fact's subject, so the Reviewer is given it.
  await page.getByLabel('Message', { exact: true }).fill('review the port of hello.py')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(page.getByRole('region', { name: 'Chat' }).getByText('The reviewer found no problems.')).toBeVisible({
    timeout: 15_000,
  })

  let own = await openWindowOf(page, /^Reviewer$/)
  // (at the head of its steps)
  await openAgentFold(own, 'Every step as recorded')
  const given = own.getByRole('group', { name: 'Given from memory' })
  await expect(given).toContainText(FACT)
  await expect(given).toContainText('settings.txt:2-2 · now: source unchanged since noted')
  await own.getByRole('button', { name: 'Close agent window' }).click()

  // The file changes on disk. Nothing tells the page; it looks again when the window opens.
  writeFileSync(settings, '# settings\nThe service listens on port 9000.\n')
  own = await openWindowOf(page, /^Reviewer$/)
  await openAgentFold(own, 'Every step as recorded')
  await expect(own.getByRole('group', { name: 'Given from memory' })).toContainText(
    'settings.txt:2-2 · now: source changed since noted: check again',
  )
})
