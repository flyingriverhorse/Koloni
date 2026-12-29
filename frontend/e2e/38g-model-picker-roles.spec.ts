// The chat's model window says who runs on what (Q5, 0.1.12): the pick runs the Orchestrator, the agents their roles'
// models, grouped by model - as text in the window, which fits at 320 px wide as at 1280, the whole list opened too.
import type { APIRequestContext } from '@playwright/test'
import { expect, test } from './fixtures'
import { OWN, openFreshConversation, shot } from './helpers'

type Named = { id: string; name: string }
// Four roles on models of their own: with the chat's, more groups than are shown - the rest behind "+N more".
const OWN_MODELS: Record<string, string> = {
  Reviewer: 'fake-strong',
  Tester: 'fake-quick',
  Researcher: 'fake-other',
  'Security reviewer': 'fake-quick',
}

async function rolesOf(request: APIRequestContext): Promise<Named[]> {
  return (await (await request.get('/api/roles')).json()) as Named[]
}

async function setUp(request: APIRequestContext) {
  const [local]: Named[] = await (await request.get('/api/providers')).json()
  for (const role of await rolesOf(request))
    if (OWN_MODELS[role.name]) {
      const data = { provider_id: local.id, model_id: OWN_MODELS[role.name] }
      expect((await request.patch(`/api/roles/${role.id}`, { headers: OWN, data })).ok()).toBe(true)
    }
}

/** Put back, so that whatever runs after starts from the defaults. */
async function putBack(request: APIRequestContext) {
  for (const role of await rolesOf(request))
    if (OWN_MODELS[role.name]) await request.post(`/api/roles/${role.id}/reset`, { headers: OWN })
}

for (const width of [1280, 320])
  test(`the model window groups who runs on what, inside the window at ${width}px`, async ({ page }) => {
    await setUp(page.request)
    try {
      await page.setViewportSize({ width, height: 900 })
      await openFreshConversation(page)
      const chat = page.getByRole('region', { name: 'Chat' })
      await chat.getByRole('button', { name: /^Model:/ }).click()
      const panel = page.getByRole('form', { name: 'Model for this conversation' })
      const line = panel.getByText(/Agents run on their roles’ models: /)
      await expect(line).toBeVisible()
      await expect(line).toContainText('fake-quick: Tester, Security reviewer')
      await expect(line).not.toContainText('Orchestrator,') // (said first, not among the agents)
      const inside = async () => {
        const box = (await panel.boundingBox())!
        expect(box.x).toBeGreaterThanOrEqual(0)
        expect(box.y).toBeGreaterThanOrEqual(0)
        expect(box.x + box.width).toBeLessThanOrEqual(width)
        expect(await line.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
      }
      await inside()
      await shot(panel, `model-picker-roles-${width}`)
      // The whole list opened: the window still inside the page, its button still reached.
      await line.getByRole('button', { name: /^\+\d+ more$/ }).click()
      await expect(line.getByRole('button', { name: 'fewer' })).toHaveAttribute('aria-expanded', 'true')
      await expect(line).toContainText('fake-other: Researcher')
      await inside()
      await shot(panel, `model-picker-roles-${width}-open`)
      const use = panel.getByRole('button', { name: 'Use this model' })
      await use.scrollIntoViewIfNeeded()
      await expect(use).toBeInViewport()
      await page.keyboard.press('Escape')
    } finally {
      await putBack(page.request)
    }
  })
