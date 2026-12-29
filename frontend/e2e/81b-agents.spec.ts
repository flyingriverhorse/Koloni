import { expect, type APIRequestContext, type Page, test } from './fixtures'
import { OWN, addRole, contrasts, dropRole, openFreshConversation, say, settled, shot } from './helpers'

// The Agents page - the Orchestrator's row, every role once, a cell in its category's frame; off roles stay in theirs,
// muted; a role is read beside them. (Teams and recipes are gone: 0.2.1.) And the canvas node says the
// tier an agent ran at. Nothing leaves the machine: the fake model answers, and a Reviewer is opened on its balanced tier.
type Named = { id: string; name: string }
let local: { id: string; models: unknown[] }

const roles = async (request: APIRequestContext) =>
  (await (await request.get('/api/roles')).json()) as (Named & { enabled: boolean; tools: string[] })[]
const roleId = async (request: APIRequestContext, name: string) => (await roles(request)).find(r => r.name === name)!.id
const patch = async (request: APIRequestContext, name: string, data: object) =>
  expect((await request.patch(`/api/roles/${await roleId(request, name)}`, { headers: OWN, data })).ok()).toBe(true)

test.beforeEach(async ({ request }) => {
  local = (await (await request.get('/api/providers')).json()).find((p: Named) => p.name === 'Local')
  // The fake model is the balanced one: a role with no tier given for the job runs on it.
  expect(
    (
      await request.patch(`/api/providers/${local.id}`, {
        headers: OWN,
        data: { models: [{ name: 'fake-qwen', tier: 'balanced' }] },
      })
    ).ok(),
  ).toBe(true)
  // Two of the user's own, one off: KOLONİ's six leave Ops and Write & keep up empty.
  await addRole(request, 'Translator', 'write')
  await addRole(request, 'DevOps', 'ops')
  await patch(request, 'Translator', { enabled: false })
  await patch(request, 'Security reviewer', { tier: 'strongest' })
})

test.afterEach(async ({ request }) => {
  expect(
    (await request.patch(`/api/providers/${local.id}`, { headers: OWN, data: { models: local.models } })).ok(),
  ).toBe(true)
  for (const name of ['Translator', 'DevOps']) await dropRole(request, name)
  const id = await roleId(request, 'Security reviewer')
  expect((await request.post(`/api/roles/${id}/reset`, { headers: OWN })).ok()).toBe(true)
})

/** Every role's name is whole in its cell, and its other lines are not over one another. */
const cutLines = (page: Page) =>
  page.locator('.ag-cell').evaluateAll(cells =>
    cells.flatMap(cell => {
      const lines = [...cell.querySelectorAll(':scope > b, .ag-cell-what, .ag-cell-model, .ag-cell-foot')]
      const name = cell.querySelector('b')!
      const box = lines.map(line => line.getBoundingClientRect()).filter(one => one.height > 0)
      const over = box.some((one, at) => at > 0 && one.top < box[at - 1].bottom - 1)
      return over || name.scrollWidth > name.clientWidth + 1 || name.scrollHeight > name.clientHeight + 1
        ? [name.textContent]
        : []
    }),
  )
const pageScrollsSideways = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)
const lowContrast = async (page: Page) =>
  (await page.locator('.paged').evaluate(contrasts)).filter(piece => piece.ratio < 4.5)

for (const theme of ['light', 'dark'] as const) {
  test(`the Agents page by kind of work, a role opened beside, the tier on the node (${theme})`, async ({
    page,
    request,
  }) => {
    test.setTimeout(60_000)
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await page.setViewportSize({ width: 1440, height: 900 })
    await openFreshConversation(page)

    // A Reviewer is opened with no tier given: its node names its model; the tier is in the side panel (the user's, 5 Nov).
    await say(page, 'review the greeting', 'The reviewer found no problems.')
    const reviewerNode = page.locator('.react-flow__node-agent').filter({ hasText: 'Reviewer' })
    await expect(reviewerNode.locator('.node-where')).toHaveText(' · Local · fake-qwen')
    await expect(reviewerNode).not.toContainText('balanced')
    await settled(page)
    await shot(page, `81b-node-${theme}`)

    // The Orchestrator's row, every role once, a cell in its category's frame - and no team anywhere.
    await page.getByRole('button', { name: 'Agents', exact: true }).click()
    await expect(page.getByRole('heading', { name: 'You talk to the Orchestrator' })).toBeVisible()
    await expect(page.getByText('nobody at work now')).toBeVisible()
    const library = page.getByRole('region', { name: 'Roles', exact: true })
    for (const kind of ['Plan', 'Build', 'Ops', 'Check', 'Write & keep up'])
      await expect(library.getByRole('region', { name: kind, exact: true })).toBeVisible()
    // (KOLONİ's own category with no role in it is left out)
    for (const kind of ['Data', 'ML'])
      await expect(library.getByRole('region', { name: kind, exact: true })).toHaveCount(0)
    const check = library.getByRole('region', { name: 'Check' })
    const reviewer = check.getByRole('button', { name: /^Reviewer, on\./ })
    // named by what it can do, in words, and where it last ran
    await expect(reviewer).toHaveAccessibleName(/ Can read files.*\. last on fake-qwen\.$/)
    await expect(page.getByRole('button', { name: 'New team' })).toHaveCount(0)
    await expect(page.getByRole('tablist', { name: 'Agents' }).getByRole('tab')).toHaveText(['Roles', 'History'])
    // off: muted in its own frame, and counted
    const write = library.getByRole('region', { name: 'Write & keep up' })
    await expect(write.locator('.ag-cell-off')).toHaveCount(1)
    await expect(write.locator('.ag-cell-off')).toContainText('Translator')
    await expect(library.getByRole('button', { name: 'Off 1' })).toBeVisible()
    // its switch turns a role off and on, at once, opens nothing and keeps the focus
    const ops = library.getByRole('region', { name: 'Ops', exact: true })
    const devops = ops.getByRole('switch', { name: 'DevOps on' })
    await devops.click()
    await expect.poll(async () => (await roles(request)).find(r => r.name === 'DevOps')!.enabled).toBe(false)
    await expect(library.getByRole('button', { name: 'Off 2' })).toBeVisible()
    await expect(devops).toBeFocused()
    await expect(page.getByRole('complementary', { name: 'Role DevOps' })).toHaveCount(0)
    await devops.click()
    await expect.poll(async () => (await roles(request)).find(r => r.name === 'DevOps')!.enabled).toBe(true)
    // found by name, the cursor kept while the cells are drawn again
    const find = library.getByRole('searchbox', { name: 'Find a role' })
    await find.pressSequentially('revwer')
    await find.press('ArrowLeft')
    await find.press('ArrowLeft')
    await find.press('ArrowLeft')
    await find.pressSequentially('ie')
    await expect(find).toHaveValue('reviewer')
    await expect(library.getByRole('region')).toHaveCount(1)
    await find.fill('')
    expect(await cutLines(page)).toEqual([])
    expect(await pageScrollsSideways(page)).toBe(false)
    await shot(page, `81b-kind-1440-${theme}`)
    expect(await lowContrast(page)).toEqual([])

    // At work a cell is full of honey, whose ink is dark in both themes: also under the pointer, and where the role is off.
    const cell = check.locator('.ag-cell').filter({ has: page.getByRole('button', { name: /^Reviewer, on\./ }) })
    await cell.evaluate(one => one.classList.add('ag-cell-now', 'ag-cell-off'))
    await expect(cell.locator('.ag-wall')).toHaveCSS('fill', /ag-honey/)
    await reviewer.hover()
    await expect(cell.locator('.ag-wall')).toHaveCSS('fill', /ag-honey/)
    await cell.evaluate(one => one.classList.remove('ag-cell-now', 'ag-cell-off'))

    // A role read beside the cells: what it can do as six sides, each change kept at once and taken back.
    await reviewer.click()
    const panel = page.getByRole('complementary', { name: 'Role Reviewer' })
    await expect(panel).toBeFocused()
    await expect(panel.getByLabel("Reviewer's category")).toHaveValue('check')
    await expect(panel).toContainText('Which modelOrchestrator · fast–strongest')
    const tools = async () => (await roles(request)).find(r => r.name === 'Reviewer')!.tools
    const before = await tools()
    const web = panel.getByRole('button', { name: /^Use the web/ })
    await web.hover()
    await expect(panel.getByText(/^Turns on: Search the web, /).last()).toBeVisible()
    await web.click()
    await expect(panel.getByRole('status')).toContainText('Use the web: on (Search the web, ')
    await expect.poll(tools).toContain('web_search')
    await panel.getByRole('button', { name: 'Undo' }).click()
    await expect.poll(tools).toEqual(before)
    await page.mouse.move(0, 0)
    expect(await cutLines(page)).toEqual([])
    await shot(page, `81b-panel-1440-${theme}`)
    expect(await lowContrast(page)).toEqual([])
    // What it did last, from the record; all of it is the page's History tab.
    await panel.getByRole('tab', { name: 'Lately' }).click()
    await expect(panel.getByRole('listitem').first()).toContainText('fake-qwen')
    await panel.getByRole('button', { name: 'All its work, and its record by model' }).click()
    await expect(page.getByRole('button', { name: /^Reviewer: \d+ jobs?, / })).toHaveAttribute('aria-pressed', 'true')
    await expect(page.getByRole('region', { name: 'Jobs' }).getByRole('row').nth(1)).toContainText('fake-qwen')
    await expect(page.getByRole('complementary', { name: 'A role’s record' })).toContainText('Local · fake-qwen')
    await shot(page, `81b-history-1440-${theme}`)
    expect(await lowContrast(page)).toEqual([])
    await page.getByRole('tab', { name: 'Roles' }).click()
    // Its safety stop: its last answer, closed - no money limit.
    await panel.getByRole('tab', { name: 'Overview' }).click()
    await expect(panel.getByLabel('At most this many tokens')).toBeHidden()
    await panel.getByText('Safety stop', { exact: true }).click()
    await expect(panel.getByText('Stops one runaway agent of this role. Empty: no limit.')).toBeVisible()
    await panel.getByLabel('At most this many tokens').scrollIntoViewIfNeeded()
    await shot(page, `81b-safety-stops-${theme}`)

    // Narrower: beside the cells, then under them; nothing cut and nothing scrolls sideways.
    for (const width of [1280, 1100, 700, 420]) {
      await page.setViewportSize({ width, height: 800 })
      expect(await cutLines(page), `${width}px`).toEqual([])
      expect(await pageScrollsSideways(page)).toBe(false)
      expect(await page.locator('.ag-page').evaluate(p => p.scrollWidth <= p.clientWidth), `${width}px`).toBe(true)
      for (const tab of ['Instructions', 'Tools', 'Overview']) {
        await panel.getByRole('tab', { name: tab }).click()
        expect(await panel.evaluate(p => p.scrollWidth <= p.clientWidth), `${tab}, ${width}px`).toBe(true)
        await shot(page, `81b-narrow-${width}-${tab}-${theme}`)
      }
    }
    // Back takes the focus to its cell.
    await panel.getByRole('button', { name: 'Back to the roles' }).click()
    await expect(reviewer).toBeFocused()
    await expect(reviewer).toBeInViewport()
    expect(await lowContrast(page)).toEqual([])
  })
}
