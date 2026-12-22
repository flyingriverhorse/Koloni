import http from 'node:http'
import type { AddressInfo } from 'node:net'
import { expect, type Page, test } from './fixtures'
import { e2eProject, openFreshConversation, OWN, shot } from './helpers'

// K-tarayici-disari: the agent's browser opens outside sites the user allows. A site is a name of a test's own (*.test)
// for a server of this spec's on loopback: the stand-in browser (KOLONI_BROWSER_FAKE) takes it there, and the backend
// asks no DNS of it (KOLONI_E2E_NAMES). Nothing leaves the machine.
const DOCS = '<!doctype html><html><head><title>Docs page</title></head><body><h1>Docs</h1></body></html>'
const ORDER =
  '<!doctype html><html><head><title>Order</title></head><body><form method="post" action="/order"><button>Send order</button></form></body></html>'

let server: http.Server
let port = 0

test.beforeAll(async () => {
  server = http.createServer((asked, answer) => {
    answer.writeHead(200, { 'Content-Type': 'text/html' })
    answer.end(asked.url === '/order' ? ORDER : DOCS)
  })
  await new Promise<void>(done => server.listen(0, '127.0.0.1', done))
  port = (server.address() as AddressInfo).port
})

test.afterAll(() => new Promise<void>(done => server.close(() => done())))

// The sites are the project's, which every spec shares: none is left for the next.
test.afterEach(async ({ page }) => {
  const sites = await page.request.get(`/api/projects/${await e2eProject(page)}/sites`, { headers: OWN })
  for (const site of await sites.json()) await page.request.delete(`/api/allowed-web/${site.id}`, { headers: OWN })
})

async function level(page: Page, id: string, mode: 'full_auto') {
  const set = await page.request.patch(`/api/conversations/${id}`, { data: { permission_mode: mode }, headers: OWN })
  expect((await set.json()).permission_mode).toBe(mode)
}

test('at Full auto an unlisted site opens unasked, and sending its form goes to Full auto’s judge - no card', async ({
  page,
}) => {
  const id = await openFreshConversation(page)
  await level(page, id, 'full_auto')
  await page.getByLabel('Message', { exact: true }).fill(`k-tarayici-disari order http://shop.test:${port}/order`)
  await page.getByRole('button', { name: 'Send', exact: true }).click()

  const chat = page.getByRole('region', { name: 'Chat' })
  await expect(chat.getByText('The order was not sent.')).toBeVisible({ timeout: 20_000 })
  await expect(chat.locator('.cmd-approval')).toHaveCount(0)
  // its row says what KOLONİ saw, and how it ended - the stand-in judge's fine, or its switch off as the e2e app
  // starts (the turn's steps unfolded)
  await chat.getByRole('button', { name: /^Tried the page in 2 steps/ }).click()
  const saw = chat.getByText(/^KOLONİ saw: on the site \["shop\.test"\] it would "send a form/)
  await expect(saw).toContainText('Send order')
  await expect(saw).toContainText(/KOLONİ's judge let it through|not judged: Full auto's judge is off/)
  await shot(page, 'k-tarayici-disari-form-judged')
  // (Full auto's open put nothing on the list.)
  const sites = await page.request.get(`/api/projects/${await e2eProject(page)}/sites`, { headers: OWN })
  expect(await sites.json()).toEqual([])
})
