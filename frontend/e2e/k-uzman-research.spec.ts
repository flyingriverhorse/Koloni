import { mkdirSync, rmSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { expect, type Page, test } from './fixtures'
import { OWN, contrasts, dropKnowledge, e2eProject, openFreshConversation, shot } from './helpers'
import { PROJECT_DIR } from './paths.mjs'

// K-uzman part 2: an expert that researches a topic. Its learning is laid down as one would have left it - the e2e's
// app reads only public addresses, and a search would leave this machine - and its source on Memory's page shows it
// (K-bilgi E): each entry's label beside its source, what was kept from answering, the version the documents are of,
// and the pages the search found, one of which is left out. What a spec makes it takes away.
const KEPT = path.join(PROJECT_DIR, '.koloni', 'knowledge', 'hooks')
const SOURCES = ['research: pay webhooks']
const FOUND = 'https://blog.example.com/pay-webhooks'
const GUIDE = [
  '## What it offers',
  '- `constructEvent()` checks a webhook · https://docs.example.com/v2/hooks · official',
  '- Webhooks are retried for 3 days · https://docs.example.com/v2/hooks · official',
  `- conflict: retries stop after 3 or 5 days · ${FOUND} · unsure`,
  '',
  '## Found while answering',
  '- Retries back off exponentially · https://forum.example.com/t/2 · single source',
].join('\n')
type Named = { id: string; name: string }

test.afterEach(async ({ request }) => {
  for (const role of (await (await request.get('/api/roles')).json()) as Named[])
    if (role.name === 'Hooks expert')
      expect((await request.delete(`/api/roles/${role.id}`, { headers: OWN })).ok()).toBe(true)
  await dropKnowledge(request, 'Hooks')
  rmSync(KEPT, { recursive: true, force: true })
})

const lowContrast = async (page: Page) =>
  (await page.locator('.source-panel').evaluate(contrasts)).filter(piece => piece.ratio < 4.5)

for (const theme of ['light', 'dark'] as const) {
  test(`a researching expert's source shows its labels, the version warning and the pages found (${theme})`, async ({
    page,
  }) => {
    test.setTimeout(60_000)
    mkdirSync(KEPT, { recursive: true })
    writeFileSync(path.join(KEPT, 'guide.md'), `${GUIDE}\n`)
    writeFileSync(
      path.join(KEPT, 'learned.json'),
      JSON.stringify({
        learned_at: new Date().toISOString(),
        sources: SOURCES,
        removed: [],
        model: 'Fake · fake-model',
        pages: [
          { source: 'https://docs.example.com/v2/hooks', read: true, why: null, found: true },
          { source: FOUND, read: true, why: null, found: true },
          { source: 'https://forum.example.com/t/1', read: false, why: 'robots.txt asks not to', found: true },
        ],
        unread: 0,
        parts: [],
        guide_from: 2,
        cost: null,
        labels: { official: 2, 'single source': 1, unsure: 1 },
        added: [{ text: 'Retries back off exponentially', source: 'https://forum.example.com/t/2' }],
        version: { project: '1.4.2', docs: '2' },
      }),
    )
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await page.setViewportSize({ width: 1440, height: 900 })
    // (Before the page opens: it reads the roles as it starts.)
    // (K-bilgi: its knowledge on the project's Knowledge page, the role using it in full.)
    const pid = await e2eProject(page)
    const known = await page.request.post(`/api/projects/${pid}/knowledge`, {
      headers: OWN,
      data: { topic: 'Hooks', sources: SOURCES },
    })
    expect(known.ok()).toBe(true)
    const kid: string = (await known.json()).id
    const made = await page.request.post('/api/roles', {
      headers: OWN,
      data: { name: 'Hooks expert', description: 'Knows Pay webhooks.', tools: ['read_file', 'search'] },
    })
    expect(made.ok()).toBe(true)
    expect(
      (
        await page.request.put(`/api/knowledge/${kid}/roles/${(await made.json()).id}`, {
          headers: OWN,
          data: { mode: 'full' },
        })
      ).ok(),
    ).toBe(true)
    await openFreshConversation(page)
    await page.getByRole('button', { name: 'Memory', exact: true }).click()
    await page.getByRole('tab', { name: /^Sources/ }).click()
    await page.getByRole('button', { name: 'Hooks, 2 pages, learned' }).click()
    const hooks = page.getByRole('article', { name: 'Hooks' })
    await expect(hooks).toContainText('Looked for on the web: pay webhooks')
    await expect(hooks).toContainText('Its entries: 2 official, 1 single source, 1 unsure.')
    await expect(hooks).toContainText('Version: docs are for v2, the project has v1.4.2.')
    await expect(hooks).toContainText('Webhooks are retried for 3 days · https://docs.example.com/v2/hooks · official')
    await shot(page, `k-uzman-research-${theme}`)
    expect(await lowContrast(page)).toEqual([])
    await hooks.getByRole('button', { name: 'Found while answering' }).click()
    await expect(hooks).toContainText('Retries back off exponentially')
    await hooks.getByRole('tab', { name: 'Pages 2' }).click()
    await hooks.getByRole('button', { name: '1 not read' }).click()
    await expect(hooks).toContainText('forum.example.com/t/1: robots.txt asks not to')

    // A page the search found, left out: kept with the source, and the guide is old until it learns again.
    await hooks.getByRole('button', { name: 'blog.example.com/pay-webhooks' }).click()
    await hooks.getByRole('button', { name: 'Leave this page out' }).click()
    await expect(hooks).toContainText('Left out from the next learning on.')
    await expect(hooks).toContainText('A page was removed from its sources since it was learned.')
    await expect(page.getByRole('button', { name: 'Hooks, changed' })).toBeVisible()
    const kept = (await (await page.request.get(`/api/knowledge/${kid}?project_id=${pid}`)).json()) as {
      knowledge: { removed: string[] }
    }
    expect(kept.knowledge.removed).toEqual([FOUND])
  })
}
