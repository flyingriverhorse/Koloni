import { expect, test } from './fixtures'
import { OWN, contrasts, e2eProject, openFreshConversation, projectPage, shot } from './helpers'

// K-evrim: the project's measure command, set on its Project page; the ready "Evolve" recipe in Recipes - Evolve attached to its
// step, three candidates a round, a target of 80 - its copy's target changed and saved; and an Evolve attached to a new recipe's
// step, then dragged by its knob onto the next step. The backend is shared with the other specs: what is set here is put back.
const COPY = 'Evolve copy'
const DRAWN = 'Evolve dragged'
let project = ''

test.afterEach(async ({ request }) => {
  if (project)
    expect(
      (await request.patch(`/api/projects/${project}`, { headers: OWN, data: { measure_command: '' } })).ok(),
    ).toBe(true)
  const { recipes } = (await (await request.get('/api/recipes')).json()) as { recipes: { id: string; name: string }[] }
  for (const recipe of recipes)
    if (recipe.name === COPY || recipe.name === DRAWN)
      expect((await request.delete(`/api/recipes/${recipe.id}`, { headers: OWN })).ok()).toBe(true)
})

for (const theme of ['light', 'dark'] as const)
  test(`the measure command is set, the ready Evolve recipe's copy takes another target, and an Evolve is dragged by its knob (${theme})`, async ({
    page,
  }) => {
    test.setTimeout(60_000)
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await page.setViewportSize({ width: 1440, height: 900 })
    await openFreshConversation(page)
    project = await e2eProject(page)

    // The Project page (0.1.11): the measure command, beside the test commands of the project map, sent alone.
    const settings = await projectPage(page)
    // (its why behind ⓘ, describing the field)
    await expect(settings.getByLabel('Measure command')).toHaveAccessibleDescription(
      /^The last line of its output is a number from 0 to 100/,
    )
    const sent = page.waitForRequest(r => r.method() === 'PATCH' && /\/api\/projects\/[^/]+$/.test(r.url()))
    await settings.getByLabel('Measure command').fill('python measure.py')
    await settings.getByRole('button', { name: 'Save' }).click()
    expect((await sent).postDataJSON()).toEqual({ measure_command: 'python measure.py' })
    await expect(settings.getByRole('status').last()).toHaveText('Saved')
    expect((await settings.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    await page.getByRole('button', { name: 'Close the project page' }).click()

    // Recipes: the ready Evolve says what it is; its comb opens its panel; read-only, so a copy takes the new target.
    await page.getByRole('button', { name: 'Agents', exact: true }).click()
    await page.getByRole('tab', { name: 'Recipes' }).click()
    const list = page.locator('.recipe-list')
    const evolve = list.getByRole('button', { name: /^Evolve/ })
    await expect(evolve).toContainText('Try it three ways · Evolve · 3 candidates a round · up to 4 rounds · target 80')
    await evolve.click()
    const comb = page.getByRole('button', { name: /^Evolve on Try it three ways:/ })
    await expect(comb).toHaveAccessibleName(
      'Evolve on Try it three ways: 3 candidates a round, up to 4 rounds, target 80',
    )
    await comb.click()
    const panel = page.getByRole('complementary', { name: 'Evolve on Try it three ways' })
    await expect(panel.getByLabel('Target score')).toHaveValue('80')
    await expect(panel.getByRole('combobox', { name: 'Rounds' })).toHaveValue('4')
    await expect(panel.getByRole('combobox', { name: 'How many candidates' })).toHaveValue('3')
    await shot(page, `k-evrim-ready-${theme}`)
    expect((await page.locator('.paged').evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    await page.getByRole('button', { name: 'Copy it' }).click()
    await expect(page.getByLabel('Recipe’s name')).toHaveValue(COPY)
    // (The copy's step, then its Attached chip: the second way in.)
    await page.getByRole('button', { name: /^Try it three ways/ }).click()
    await page
      .getByRole('complementary', { name: 'Recipe part Try it three ways' })
      .getByRole('button', { name: /^Evolve · / })
      .click()
    await panel.getByLabel('Target score').fill('90')
    const saved = page.waitForResponse(r => r.request().method() === 'POST' && r.url().endsWith('/api/recipes'))
    await page.getByRole('button', { name: 'Save recipe' }).click()
    expect((await saved).ok()).toBe(true)
    await expect(list.getByRole('button', { name: new RegExp(`^${COPY}`) })).toContainText(
      'Evolve · 3 candidates a round · up to 4 rounds · target 90',
    )

    // A new recipe: two steps of the Coder, + Evolve on the first at three rounds, its knob dragged onto the second.
    await page.getByRole('button', { name: '+ Draw a new recipe' }).click()
    await page.getByLabel('Recipe’s name').fill(DRAWN)
    const node = (id: string) => page.locator(`.recipe-flow .react-flow__node[data-id="${id}"]`)
    await node('start').getByRole('button').click()
    for (const id of ['s1', 's2']) {
      await page.getByRole('button', { name: '+ Step' }).click()
      await page
        .getByRole('complementary', { name: /^Recipe part/ })
        .getByLabel('Who')
        .selectOption('role:Coder')
      await expect(node(id)).toBeVisible()
    }
    await node('s1').locator('.recipe-node-open').click()
    await page.getByRole('button', { name: '+ Evolve' }).click()
    const first = page.getByRole('complementary', { name: 'Evolve on New step' })
    await first.getByRole('combobox', { name: 'Rounds' }).selectOption({ label: 'up to 3 rounds' })
    const knob = (id: string) => node(`comb:${id}`).locator('.recipe-knob')
    // (A drop point is under its step's button, unseen: React Flow takes the drop by where the pointer is let go.)
    const POINT = { force: true }
    const on = (name: string) => page.getByRole('complementary', { name: `Evolve on ${name}` })
    await expect(knob('s1')).toHaveAttribute('title', 'Drag to another step')
    // While its knob is dragged, the step that can take it is outlined; let go on that step's body, it moves there.
    const body = await node('s2').boundingBox()
    await knob('s1').hover()
    await page.mouse.down()
    await page.mouse.move(body!.x + body!.width / 2, body!.y + body!.height / 2, { steps: 8 })
    await expect(node('s2').locator('.recipe-node')).toHaveClass(/recipe-node-drop/)
    await expect(node('s1').locator('.recipe-node')).not.toHaveClass(/recipe-node-drop/)
    await page.mouse.up()
    await expect(on('New step 2')).toBeVisible()
    await expect(node('comb:s1')).toHaveCount(0)
    // Let go on the first step's own drop point, its left side: back there.
    await knob('s2').dragTo(node('s1').locator('[data-handleid="attach-in"]'), POINT)
    await expect(on('New step')).toBeVisible()
    // An arrow dragged onto that drop point moves nothing (and adds no arrow: there is one already).
    await node('s1').locator('[data-handleid="out"]').dragTo(node('s2').locator('[data-handleid="attach-in"]'), POINT)
    await expect(node('comb:s1')).toHaveCount(1)
    // The knob let go on the second step's way in, its top, moves it there and draws no arrow.
    await knob('s1').dragTo(node('s2').locator('[data-handleid="in"]'), POINT)
    await expect(on('New step 2')).toBeVisible()
    await expect(node('comb:s1')).toHaveCount(0)
    await page.getByRole('button', { name: '+ Ask me' }).click()
    const drawn = page.waitForRequest(r => r.method() === 'POST' && r.url().endsWith('/api/recipes'))
    await page.getByRole('button', { name: 'Save recipe' }).click()
    const { graph } = (await drawn).postDataJSON()
    expect(graph.steps.map((one: { who: unknown }) => one.who)).toEqual([
      { role: 'Coder' },
      { candidates: 'Coder', most: 3, target: 80, models: 'auto' },
    ])
    expect(graph.loops).toEqual([{ from: 's2', to: 's2', rounds: 2 }])
    expect(graph.arrows).toEqual([
      { from: 'start', to: 's1' },
      { from: 's1', to: 's2' },
      { from: 's2', to: 'end1' },
    ])
    await expect(list.getByRole('button', { name: new RegExp(`^${DRAWN}`) })).toBeVisible()
  })
