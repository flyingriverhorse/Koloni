import { expect, test } from './fixtures'
import { openFreshConversation, OWN, rail } from './helpers'

let added = ''
// (Also after a failure: the specs after this one know nothing of it.)
test.afterEach(async ({ request }) => void (await request.delete(`/api/providers/${added}`, { headers: OWN })))

test('models.md is read and edited on the page, and a research shows its way, its Stop and what it found', async ({
  page,
  request,
}) => {
  const url = '/api/models/web/file'
  const { text: was } = await (await request.get(url)).json()
  await openFreshConversation(page)
  const name = 'fake-looked-up'
  const made = await request.post('/api/providers', {
    headers: OWN,
    data: { name: 'Looked up', kind: 'openai_compat', base_url: 'http://127.0.0.1:9/v1', models: [{ name }] },
  })
  added = (await made.json()).id
  await rail(page, 'Models').click()

  // The file itself: written on the page, kept by KOLONİ.
  await page.getByRole('button', { name: 'Read or edit it all' }).click()
  const file = page.getByLabel('models.md')
  await expect(file).toBeEnabled()
  await file.fill('# My notes\n')
  await page.getByRole('button', { name: 'Save', exact: true }).click()
  await expect(page.getByText('Saved.')).toBeVisible()
  expect(await (await request.get(url)).json()).toEqual({ text: '# My notes\n' })
  await request.put(url, { headers: OWN, data: { text: was, was: '# My notes\n' } })

  // (A research goes to the web and to a plan: here the server's answers are the test's own.)
  const told = {
    says: [],
    models: 1,
    payer: 'Codex',
    why_not: null,
    running: null,
    error: null,
    missed: 0,
    rest: 0,
    undo: false,
  }
  let now: object = told
  await page.route('**/api/models/web', route => route.fulfill({ json: now }))
  await page.route('**/api/models/web/research?rest=*', route => {
    now = { ...told, running: { name, at: 1, of: 1, payer: 'Codex' } }
    return route.fulfill({ json: now })
  })
  await page.route('**/api/models/web/stop', route => {
    now = told
    return route.fulfill({ json: now })
  })
  await page.reload()
  await rail(page, 'Models').click()
  const start = page.getByRole('button', { name: 'Research my models' })
  await start.click()
  await expect(page.getByText(`Reading about ${name}, 1 of 1. Codex pays.`)).toBeVisible()
  await page.getByRole('button', { name: 'Stop', exact: true }).click()
  await start.click()
  // (its request is through: else it would write over what is found below)
  await expect(page.getByText(`Reading about ${name}, 1 of 1. Codex pays.`)).toBeVisible()
  const found = { name, day: '2026-12-26', text: 'Good at small jobs.', version: null, yours: false }
  now = { ...told, says: [{ ...found, sources: ['https://a.example/1'] }], undo: true }
  await expect(page.getByText('Looked up on the web on 26 Dec.')).toBeVisible()
  await expect(page.getByText('Web: Good at small jobs.')).toBeVisible()
})
