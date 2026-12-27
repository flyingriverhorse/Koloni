import { expect, test } from './fixtures'
import { OWN, openFreshConversation } from './helpers'
import { FAKE_CLAUDE_OUT } from './paths.mjs'

const NAME = 'Claude signed out'

// From what the CLI says to the button: the stand-in ends as the real Claude Code nobody signed in to does, and
// stays alive as it does.
test('an answer on a CLI nobody signed in to fails at once, and Open Setup opens the box that says how', async ({
  page,
  request,
}) => {
  const made = await request.post('/api/providers', {
    headers: OWN,
    data: { name: NAME, kind: 'claude_cli', executable: FAKE_CLAUDE_OUT, mode: 'native' },
  })
  expect(made.ok()).toBe(true)
  const { id } = await made.json()
  try {
    const cid = await openFreshConversation(page)
    const set = await request.patch(`/api/conversations/${cid}`, { headers: OWN, data: { provider_id: id } })
    expect(set.ok()).toBe(true)
    await page.reload()
    await page.getByLabel('Message', { exact: true }).fill('say hello')
    await page.getByRole('button', { name: 'Send', exact: true }).click()
    const failed = page.getByRole('region', { name: 'Chat' }).getByRole('alert')
    await expect(failed).toContainText('Claude Code reported an error: Not logged in · Please run /login')
    await failed.getByRole('button', { name: 'Open Setup' }).click()
    const setup = page.getByRole('complementary', { name: NAME }).getByRole('region', { name: 'Setup' })
    await expect(setup).toBeFocused()
    await expect(setup).toContainText('Not signed in')
    await expect(setup).toContainText('auth login')
  } finally {
    await request.delete(`/api/providers/${id}`, { headers: OWN })
  }
})
