import { expect, type APIRequestContext, test } from './fixtures'
import { OWN, contrasts, openFreshConversation, shot } from './helpers'

// Slice 81d: a role's Tools tab is a tile for each tool, grouped; a click turns one on or off and saves at once.
// And a role dragged onto a category's heading is put in it (slice 63b). Nothing leaves the machine.
type Saved = { id: string; name: string; tools: string[]; kind: string }
let kept: Saved[] = []

const roles = async (request: APIRequestContext) => (await (await request.get('/api/roles')).json()) as Saved[]
const one = async (request: APIRequestContext, name: string) => (await roles(request)).find(r => r.name === name)!

test.beforeEach(async ({ request }) => {
  kept = (await roles(request)).filter(r => ['Coder', 'Researcher'].includes(r.name))
})

test.afterEach(async ({ request }) => {
  // Put back as they were: the Coder's tools, the Researcher's kind of work.
  for (const r of kept)
    expect(
      (await request.patch(`/api/roles/${r.id}`, { headers: OWN, data: { tools: r.tools, kind: r.kind } })).ok(),
    ).toBe(true)
})

for (const theme of ['light', 'dark'] as const) {
  test(`a role's tools as tiles, saved at once; a role dragged into a category (${theme})`, async ({
    page,
    request,
  }) => {
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await page.setViewportSize({ width: 1440, height: 900 })
    await openFreshConversation(page)
    await page.getByRole('button', { name: 'Agents', exact: true }).click()

    // The Coder's tiles: what it may use solid, what it may not dashed.
    await page
      .getByRole('region', { name: 'Roles', exact: true })
      .getByRole('region', { name: 'Build' })
      .getByRole('button', { name: /^Coder/ })
      .click()
    const panel = page.getByRole('complementary', { name: 'Role Coder' })
    await panel.getByRole('tab', { name: 'Tools' }).click()
    const coder = await one(request, 'Coder')
    await expect(panel.getByText(/^May use/)).toContainText(
      // (36 until 0.1.10 took propose_trigger and open_room away; 37 until 0.2.1 took ask_folder away; 36 until 0.2.4 took create_role away; on Windows the nine of the screen too)
      /^May use \d+ of (?:35|44) tools · \d+ MCP servers? · \d+ (of \d+ )?skills?$/,
    )
    await expect(panel.getByRole('button', { name: 'Write files' })).toHaveAttribute('aria-pressed', 'true')
    // (0.2.1's k-yol-kartsiz: a write waits on no card - a step out of the ordinary goes to the judge)
    await expect(panel.getByRole('button', { name: 'Write files' })).not.toContainText('asks')
    // (0.2.1: a command waits on no card - its tile says who looks at it instead)
    const commands = panel.getByRole('button', { name: 'Run commands' })
    await expect(commands).not.toContainText('asks')
    await expect(commands).toHaveAttribute(
      'title',
      'run_command: run shell commands, no card - Full auto’s judge looks at the risky ones, on a CLI run Native its own check',
    )
    const skills = panel.getByRole('button', { name: 'New skills' })
    await expect(skills).toHaveAttribute('aria-pressed', 'false')
    await shot(panel, `81d-tools-${theme}`)
    expect((await page.locator('.paged').evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])

    // A click turns it on, saved at once and said; from the keyboard, off again.
    await skills.click()
    await expect(panel.getByRole('status')).toContainText('New skills: on, saved.')
    await expect.poll(async () => (await one(request, 'Coder')).tools).toContain('add_skill')
    await expect(skills).not.toContainText('asks') // (a skill is the judge's, 0.2.1)
    await shot(panel, `81d-tools-on-${theme}`)
    await skills.focus()
    await page.keyboard.press('Space')
    await expect(panel.getByRole('status')).toContainText('New skills: off, saved.')
    await expect.poll(async () => (await one(request, 'Coder')).tools).toEqual(coder.tools)
    await panel.getByRole('button', { name: 'Undo' }).click()
    await expect.poll(async () => (await one(request, 'Coder')).tools).toContain('add_skill')
    await expect(panel.getByRole('status')).toHaveText('Taken back.')
    await skills.click()
    await expect.poll(async () => (await one(request, 'Coder')).tools).toEqual(coder.tools)

    // Slice 63b: the Researcher dragged onto Check's heading is put in it at once, and said; its panel's Category puts it back.
    const library = page.getByRole('region', { name: 'Roles', exact: true })
    const check = library.getByRole('region', { name: 'Check' })
    // (All in view: a page scrolled between the press and the first move drags the cell that came under the pointer.)
    await page.setViewportSize({ width: 1440, height: 3000 })
    await library.getByRole('button', { name: /^Researcher/ }).dragTo(check.getByRole('heading'))
    await expect(page.getByText('Researcher is in Check now, saved.')).toBeVisible()
    const said = page.locator('.ag-moved')
    expect((await said.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    await shot(page, `81d-moved-${theme}`)
    await page.setViewportSize({ width: 1440, height: 900 })
    await expect(check.getByRole('button', { name: /^Researcher/ })).toBeVisible()
    await expect.poll(async () => (await one(request, 'Researcher')).kind).toBe('check')
    await check.getByRole('button', { name: /^Researcher/ }).click()
    const researcher = page.getByRole('complementary', { name: 'Role Researcher' })
    await researcher.getByRole('tab', { name: 'Overview' }).click()
    await researcher.getByLabel("Researcher's category").selectOption({ label: 'Plan' })
    await expect.poll(async () => (await one(request, 'Researcher')).kind).toBe('plan')
    expect((await library.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])

    // A category's menu: one of KOLONİ's four is not deleted, Check's roles report findings; renamed in place with
    // its colour (put away unsaved here).
    await expect(check).toContainText('Roles here report findings')
    await check.getByRole('button', { name: 'Check: more' }).click()
    await expect(check.getByRole('button', { name: 'Delete: one of KOLONİ’s four, rename it instead' })).toBeDisabled()
    await shot(library, `63b-category-menu-${theme}`)
    expect((await library.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    await check.getByRole('button', { name: 'Rename or recolour' }).click()
    await expect(check.getByLabel('Category’s name')).toHaveValue('Check')
    await expect(check.getByRole('radio', { name: 'green' })).toBeChecked()
    await shot(library, `63b-category-rename-${theme}`)
    await check.getByLabel('Category’s name').press('Escape')
    await expect(check.getByRole('heading')).toContainText('Check')
  })
}

test('a role open in two windows: what is taken away in one does not come back with a change made in the other', async ({
  page,
  context,
  request,
}) => {
  await openFreshConversation(page)
  const other = await context.newPage()
  await other.goto('/')
  const panels = []
  for (const tab of [page, other]) {
    await tab.getByRole('button', { name: 'Agents', exact: true }).click()
    await tab
      .getByRole('region', { name: 'Roles', exact: true })
      .getByRole('button', { name: /^Coder/ })
      .click()
    const panel = tab.getByRole('complementary', { name: 'Role Coder' })
    await panel.getByRole('tab', { name: 'Tools' }).click()
    panels.push(panel)
  }
  const [mine, theirs] = panels
  const { tools } = await one(request, 'Coder')
  await theirs.getByRole('button', { name: 'Write files' }).click()
  await expect(theirs.getByRole('status')).toContainText('Write files: off, saved.')
  await expect(mine.getByRole('button', { name: 'Write files' })).toHaveAttribute('aria-pressed', 'true')
  await mine.getByRole('button', { name: 'New skills' }).click()
  await expect(mine.getByRole('status')).toContainText('New skills: on, saved.')
  const left = tools.filter(name => name !== 'write_file')
  expect((await one(request, 'Coder')).tools.toSorted()).toEqual([...left, 'add_skill'].toSorted())
  await expect(mine.getByRole('button', { name: 'Write files' })).toHaveAttribute('aria-pressed', 'false')
  await mine.getByRole('button', { name: 'Undo' }).click()
  await expect(mine.getByRole('status')).toHaveText('Taken back.')
  expect((await one(request, 'Coder')).tools.toSorted()).toEqual(left.toSorted())
})
