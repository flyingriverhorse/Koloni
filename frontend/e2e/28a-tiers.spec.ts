import { expect, test } from './fixtures'
import { contrasts, editRole, openFreshConversation, openProvider, OWN, rail, roleRow, shot } from './helpers'

test.use({ viewport: { width: 1440, height: 900 } })

test('models are given a tier and a role asks for one', async ({ page }) => {
  // The Reviewer as it came, whatever a spec before this one left (05's Reset to default once had not landed).
  const roles: { id: string; name: string }[] = await (await page.request.get('/api/roles')).json()
  expect(
    (
      await page.request.post(`/api/roles/${roles.find(role => role.name === 'Reviewer')!.id}/reset`, { headers: OWN })
    ).ok(),
  ).toBe(true)
  await openFreshConversation(page)
  const agents = page.getByRole('button', { name: 'Agents', exact: true })
  const save = page.getByRole('button', { name: 'Save' })

  // The user says how strong two models of the default provider are.
  await rail(page, 'Models').click()
  await openProvider(page, 'Local')
  const local = page.getByRole('region', { name: 'Local', exact: true })
  const cells = local.getByRole('listitem')
  const had = await cells.count()
  // Each is named once, when added, and its tier is saved as it is chosen (slice 81a).
  for (const [name, tier] of [
    ['fake-quick', 'fast'],
    ['fake-strong', 'strongest'],
  ] as const) {
    await page.getByRole('button', { name: 'Add a model' }).click()
    await page.getByLabel('New model’s name').fill(name)
    await page.getByLabel('New model’s name').press('Enter')
    // (Its cell stands in its provider's frame once the add is saved.)
    await local.getByLabel(`Tier of ${name}`).selectOption(tier)
    await expect
      .poll(async () =>
        ((await (await page.request.get('/api/tiers')).json())[tier] as { model: string }[]).map(one => one.model),
      )
      .toContain(name)
  }
  // (What a tier is for is behind the ⓘ: one click away.)
  await page
    .locator('.hint', { hasText: 'A model with no tier is only ever picked by name' })
    .getByRole('button', { name: 'About this' })
    .click()
  await expect(page.getByText(/A model with no tier is only ever picked by name/)).toBeVisible()
  await shot(page, '28a-model-tiers')
  await page.keyboard.press('Escape') // the ⓘ

  // The built-in roles are there, each with no tier of its own: the Lead picks one for each job (slice 81b).
  await agents.click()
  for (const name of ['Debugger', 'Architect', 'Security reviewer', 'Docs writer', 'Refactorer']) {
    await roleRow(page, name).click()
    await expect(page.getByRole('complementary', { name: `Role ${name}` })).toContainText(
      'Which modelOrchestrator · fast–strongest',
    )
  }
  await editRole(page, 'Docs writer', 'tiers')
  await expect(page.getByRole('radio', { name: 'Orchestrator', exact: true })).toBeChecked()
  // With no tier given: the balanced model, else (none is balanced here, Local names no model) Local's first model
  // allowed for agents - named, with why.
  const runs = page.getByText(/^Runs on/)
  await expect(runs).toContainText('Runs on Local · fake-quick, thinking')
  await expect(runs).toContainText(
    "the first model allowed for agents on Local: no model is named for it, and none of Local's models for agents has the balanced tier",
  )
  await editRole(page, 'Reviewer', 'tiers')
  await expect(
    page.getByText(
      'It picks the model for each job, and says why. Where it names none: the first of a tier in this range.',
    ),
  ).toBeVisible()
  await page.getByRole('radio', { name: 'One tier' }).check()
  await page.getByRole('radio', { name: 'Strongest' }).check()
  await page.getByRole('radiogroup', { name: 'Who picks it?' }).scrollIntoViewIfNeeded()
  await shot(page, '28a-role-tier')
  await save.click()
  const reviewer = page.getByRole('complementary', { name: 'Role Reviewer' })
  await expect(reviewer).toContainText('Which modelAlways strongest')

  // Put back, so that later runs start from the defaults: the role's tier, and the models' tiers.
  await agents.click()
  await editRole(page, 'Reviewer', 'tiers')
  await page.getByRole('radio', { name: 'Fast' }).check()
  await save.click()
  await expect(reviewer).toContainText('Which modelAlways fast')
  await editRole(page, 'Reviewer', 'tiers')
  await page.getByRole('button', { name: 'Reset to default' }).click()
  await expect(page.getByRole('radio', { name: 'Orchestrator', exact: true })).toBeChecked() // as it came (slice 81b)
  await rail(page, 'Models').click()
  for (const name of ['fake-strong', 'fake-quick']) {
    await local.getByRole('button', { name, exact: true }).click()
    await page.getByText('More: sizes, price, on or off, tier').click()
    await page.getByRole('button', { name: `Remove ${name}` }).click()
    await expect(local.getByRole('button', { name, exact: true })).toHaveCount(0)
  }
  await expect(cells).toHaveCount(had)
})
