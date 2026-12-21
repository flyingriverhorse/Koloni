import { mkdirSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { expect, test } from './fixtures'
import { OWN, openFreshConversation } from './helpers'
import { OUTSIDE_DIR } from './paths.mjs'

// The backend is shared with the other specs: the project works in no folder of its own besides, after this.
test.afterEach(async ({ request }) => {
  const [project] = await (await request.get('/api/projects')).json()
  if (project) await request.patch(`/api/projects/${project.id}`, { headers: OWN, data: { also_in: [], read_in: [] } })
})

test('a file outside the project is read on Full auto’s judge’s word, no card, and a folder added to the conversation is taken back', async ({
  page,
}) => {
  mkdirSync(OUTSIDE_DIR, { recursive: true })
  writeFileSync(path.join(OUTSIDE_DIR, 'notes.md'), 'other notes\n')
  const id = await openFreshConversation(page)
  const chat = page.getByRole('region', { name: 'Chat' })

  await page.getByLabel('Message', { exact: true }).fill('read the outside notes')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  // (0.2.1's k-yol-kartsiz: no card - the judge decides; where it cannot look the read runs, its row says so)
  await expect(chat.getByText('The outside notes say: other notes.')).toBeVisible()
  await expect(chat.getByText(/^KOLONİ saw: it reads outside the project\./)).toBeVisible()
  await expect(chat.getByRole('button', { name: 'Allow once' })).toHaveCount(0)
  const added = await page.request.patch(`/api/conversations/${id}`, { headers: OWN, data: { read_in: [OUTSIDE_DIR] } })
  expect(added.ok()).toBe(true)
  await page.reload()

  // The folder is the conversation's to read in from here on, in the folder button's panel, and taken back with × (slice 86b).
  await page.getByRole('button', { name: /^Folder: / }).click()
  const also = page
    .getByRole('dialog', { name: 'This chat’s folders' })
    .getByRole('region', { name: 'Also in this chat' })
  const access = also.getByRole('button', { name: `Access to ${OUTSIDE_DIR}: read; click for read & write` })
  await expect(access).toHaveText('read')
  await also.getByRole('button', { name: `Remove ${OUTSIDE_DIR} from this chat` }).click()
  await expect(access).toHaveCount(0)
})
