import { expect, type APIRequestContext, test } from './fixtures'
import { OWN, contrasts, faintModels, openFreshConversation, openProvider, rail, shot } from './helpers'

test.use({ viewport: { width: 1440, height: 900 } })

// The Models page: a frame for each provider with its jar and its models' cells, the spare order at the foot (moved and
// saved at once), and beside them the model or the provider being read. No CLI is run (the one added has no command on this machine) and nothing leaves the
// machine: the API provider's address is never asked.
const CLI = 'Claude Code 81a'
const PAID = 'Paid 81a'
const MANY = 'Many 81a'
const CODEX = 'Codex 81a'

async function remove(request: APIRequestContext) {
  for (const provider of await (await request.get('/api/providers')).json())
    if ([CLI, PAID, MANY, CODEX].includes(provider.name))
      await request.delete(`/api/providers/${provider.id}`, { headers: OWN })
}

test.beforeEach(async ({ request }) => {
  await remove(request)
  const cli = await request.post('/api/providers', {
    headers: OWN,
    data: {
      name: CLI,
      kind: 'claude_cli',
      executable: 'no-such-claude-for-81a',
      for_agents: true,
      models: [
        { name: 'opus', tier: 'strongest' },
        { name: 'sonnet', tier: 'balanced', note: 'Most coding work.' },
        { name: 'haiku', tier: 'fast' },
        { name: 'claude-opus-4-1', tier: null },
      ],
    },
  })
  expect(cli.ok()).toBeTruthy()
  const paid = await request.post('/api/providers', {
    headers: OWN,
    data: {
      name: PAID,
      kind: 'openai_compat',
      base_url: 'https://api.example.invalid/v1',
      models: [{ name: 'paid-chat', tier: 'balanced' }],
    },
  })
  expect(paid.ok()).toBeTruthy()
})

test.afterEach(async ({ request }) => {
  await remove(request)
})

const balanced = async (request: APIRequestContext) =>
  ((await (await request.get('/api/tiers')).json()).balanced as { model: string }[])
    .map(one => one.model)
    .filter(model => ['sonnet', 'paid-chat'].includes(model))

for (const theme of ['light', 'dark'] as const) {
  test(`frames say what is known, the spare order is the user's, and what is opened is read beside (${theme})`, async ({
    page,
    request,
  }) => {
    test.setTimeout(60_000)
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await openFreshConversation(page)
    await rail(page, 'Models').click()
    const beside = page.locator('.mp-reading')
    const frame = (name: string) => page.getByRole('region', { name, exact: true })
    const cell = (provider: string, name: string) =>
      frame(provider)
        .getByRole('listitem')
        .filter({ has: page.getByRole('button', { name, exact: true }) })

    // The frames: how each is paid for, what its jar knows, whether each model can be used.
    await expect(frame('Local')).toContainText('This computer')
    await expect(frame('Local')).toContainText('default')
    await expect(frame(CLI)).toContainText('Subscription, 4 models')
    await expect(frame(CLI).getByRole('button', { name: `Limits of ${CLI}: ! not installed` })).toBeVisible()
    await expect(cell(CLI, 'opus')).toContainText('not installed')
    await expect(cell(CLI, 'sonnet')).toContainText('You: Most coding work.')
    await expect(cell(CLI, 'sonnet')).toContainText(/\d+(k|M) context/)
    await expect(frame(PAID).getByRole('button', { name: /^Limits of/ })).toHaveAccessibleName(
      /spent today, paid per token/,
    )
    await expect(page.getByText(/so the Orchestrator cannot pick one/)).toHaveCount(0)

    // The spare order: a model of a CLI that is not there says so.
    await page.getByText('If a model cannot run: who is next').click()
    const chip = (tier: string, model: string) =>
      page.getByRole('region', { name: tier, exact: true }).getByRole('button', { name: new RegExp(`\\. ${model} `) })
    await expect(chip('Strongest', 'opus')).toContainText(`${CLI} · not installed`)
    // Moved with Alt and an arrow, saved at once; the keyboard stays on it.
    expect(await balanced(request)).toEqual(['sonnet', 'paid-chat'])
    await chip('Balanced', 'paid-chat').press('Alt+ArrowLeft')
    await expect.poll(() => balanced(request)).toEqual(['paid-chat', 'sonnet'])
    await expect(chip('Balanced', 'paid-chat')).toBeFocused()
    // Dragged into another list: its tier changes, then its place there is kept.
    const from = (await chip('Balanced', 'paid-chat').boundingBox())!
    const to = (await page.getByRole('region', { name: 'Fast', exact: true }).boundingBox())!
    await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2)
    await page.mouse.down()
    await page.mouse.move(to.x + to.width / 2, to.y + to.height / 2, { steps: 12 })
    await page.mouse.up()
    await expect(chip('Fast', 'paid-chat')).toBeVisible()
    await expect
      .poll(async () =>
        ((await (await request.get('/api/tiers')).json()).fast as { model: string }[]).map(one => one.model),
      )
      .toContain('paid-chat')
    await expect(cell(PAID, 'paid-chat').getByLabel('Tier of paid-chat')).toHaveValue('fast')

    await shot(page, `81a-models-${theme}`)
    expect(await faintModels(page)).toEqual([])
    for (const width of [1280, 820, 390]) {
      await page.setViewportSize({ width, height: 900 })
      await shot(page, `81a-models-${width}-${theme}`)
      expect(await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)).toBe(false)
      expect(await page.locator('.mp-body').evaluate(body => body.scrollWidth > body.clientWidth)).toBe(false)
    }
    await page.setViewportSize({ width: 1440, height: 900 })

    // Its switch is on its bar: off, greyed and said, nothing opened; on again.
    const enabled = async () =>
      ((await (await request.get('/api/providers')).json()) as { name: string; enabled: boolean }[]).find(
        p => p.name === PAID,
      )?.enabled
    const read = await beside.getByRole('heading', { level: 2 }).textContent()
    await page.getByRole('switch', { name: `${PAID} on` }).click()
    await expect.poll(enabled).toBe(false)
    await expect(frame(PAID)).toContainText('Off: nothing new starts here')
    await expect(cell(PAID, 'paid-chat')).toContainText('provider off')
    await expect(beside.getByRole('heading', { level: 2 })).toHaveText(read!)
    await shot(page, `81a-models-off-${theme}`)
    await page.getByRole('switch', { name: `${PAID} on` }).click()
    await expect.poll(enabled).toBe(true)
    await expect(frame(PAID)).toContainText('API key')

    // A model beside: your word, then under More what is known of it and from where.
    await cell(CLI, 'sonnet').getByRole('button', { name: 'sonnet' }).click()
    await expect(beside).toHaveAccessibleName('sonnet')
    await expect(beside.getByLabel('Your word on sonnet')).toHaveValue('Most coding work.')
    await expect(beside.getByText('No jobs yet.')).toBeVisible()
    await beside.getByText('More: sizes, price, on or off, tier').click()
    await expect(beside.locator('.mp-facts')).toContainText(/Context window[\d,]+ tokensfrom models\.dev/)
    await expect(beside.locator('.mp-facts')).toContainText(/Thinking levels.*from/)
    expect((await beside.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    await shot(page, `81a-model-${theme}`)
    // A word typed, then at once a click on another cell: it is kept, and that cell opens.
    await beside.getByLabel('Your word on sonnet').fill('Most coding work, not reviews.')
    await cell(CLI, 'haiku').getByRole('button', { name: 'haiku' }).click()
    await expect(beside).toHaveAccessibleName('haiku')
    await expect(cell(CLI, 'sonnet')).toContainText('You: Most coding work, not reviews.')
    // A switch in a cell opens nothing, and keeps the keyboard.
    const agents = cell(CLI, 'opus').getByRole('switch', { name: 'Agents may use opus' })
    await agents.click()
    await expect(agents).not.toBeChecked()
    await expect(agents).toBeFocused()
    await expect(beside).toHaveAccessibleName('haiku')
    await expect
      .poll(
        async () =>
          ((await (await request.get('/api/tiers')).json()).strongest as { model: string; agents: boolean }[]).find(
            one => one.model === 'opus',
          )?.agents,
      )
      .toBe(false)

    // The provider beside: its models, its connection with its Setup, its limits.
    await openProvider(page, CLI)
    await expect(beside.getByRole('list', { name: 'Models agents and you can pick' })).toBeVisible()
    await shot(page, `81a-provider-${theme}`)
    expect((await beside.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    await beside.getByRole('tab', { name: 'Connection' }).click()
    await expect(beside.getByLabel('Path to the command')).toHaveValue('no-such-claude-for-81a')
    await expect(beside.getByRole('region', { name: 'Setup' }).getByText('Not installed')).toBeVisible()
    await expect(beside.getByRole('button', { name: 'Delete provider' })).toBeVisible()
    await shot(page, `81a-connection-${theme}`)
    await beside.getByRole('tab', { name: 'Limits' }).click()
    await expect(beside).toContainText('Step down a tier at')
  })
}

// Codex's frame says its plan is not read yet, or why not once it was looked for, and offers to read it.
test('a list holds every model of its tier, and Codex’s frame says why its use is not known', async ({
  page,
  request,
}) => {
  const models = ['m1', 'm2', 'm3', 'm4', 'm5', 'm6'].map(name => ({ name, tier: 'strongest' }))
  for (const data of [
    { name: MANY, kind: 'openai_compat', base_url: 'https://api.example.invalid/v1', models },
    { name: CODEX, kind: 'codex_cli', executable: 'no-such-codex-for-81a' },
  ])
    expect((await request.post('/api/providers', { headers: OWN, data })).ok()).toBeTruthy()
  // Its command does not exist: it is said to be there, as a CLI not installed has no Read now.
  const codexId = ((await (await request.get('/api/providers')).json()) as { id: string; name: string }[]).find(
    p => p.name === CODEX,
  )!.id
  await page.route(
    url => url.pathname === `/api/providers/${codexId}/availability`,
    route => route.fulfill({ json: { installed: true, signed_in: true, models: [] } }),
  )
  const strongest = ((await (await request.get('/api/tiers')).json()).strongest as unknown[]).length
  await openFreshConversation(page)
  await rail(page, 'Models').click()

  await page.getByText('If a model cannot run: who is next').click()
  const list = page.getByRole('region', { name: 'Strongest', exact: true })
  await expect(list.getByRole('listitem')).toHaveCount(strongest)
  await expect(list.getByRole('button', { name: / m6 / })).toBeVisible()

  const codex = page.getByRole('region', { name: CODEX, exact: true })
  await expect(
    codex.getByRole('button', { name: /^Limits of .*: \? (Not read yet|The codex command was not found)/ }),
  ).toBeVisible()
  await expect(page.getByRole('button', { name: `Read ${CODEX}’s plan now` })).toBeVisible()
  await shot(page, '81a2-models')
})
