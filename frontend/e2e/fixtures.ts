// What every spec imports in place of '@playwright/test' (slice 94): a spec's own calls to the API carry the
// page key, the browser's never - the page has only what the link gave it (`/#key=`, `LINK` in helpers.ts),
// so a request of the page's that forgets the key fails here as it would for the user.
import { type APIRequestContext, test as base } from '@playwright/test'
import { APP_URL, PAGE_KEY } from './paths.mjs'

export * from '@playwright/test'

/** Every change still waiting in a chat touched since `since` (ms), turned down from the app's own page. */
async function turnDownSince(request: APIRequestContext, since: number) {
  const listed = await request.get('/api/conversations')
  if (!listed.ok()) return
  for (const chat of (await listed.json()) as { id: string; updated_at: string }[]) {
    if (Date.parse(chat.updated_at) < since) continue
    const conv = await (await request.get(`/api/conversations/${chat.id}`)).json()
    for (const change of conv.file_changes ?? [])
      if (change.status === 'proposed')
        await request.post(`/api/file-changes/${change.id}/reject`, { headers: { Origin: APP_URL } })
  }
}

/** The Lead's write tiles, as it comes (`helpers.leadWritesTiles`). */
const WRITES = ['write_file', 'edit_file', 'diagram_image']

/** The Lead's write tiles put back on: a spec whose Lead hands every change on unticks them on the role (0.2.1), which
 *  outlives the spec - a spec after it that reads the Lead without a fresh chat must find it as it comes. */
async function leadWritesBack(request: APIRequestContext) {
  const listed = await request.get('/api/roles')
  if (!listed.ok()) return
  const lead = ((await listed.json()) as { id: string; name: string; tools: string[] }[]).find(r => r.name === 'Lead')
  if (!lead || WRITES.every(tool => lead.tools.includes(tool))) return
  const tools = [...new Set([...lead.tools, ...WRITES])]
  await request.patch(`/api/roles/${lead.id}`, { data: { tools }, headers: { Origin: APP_URL } })
}

export const test = base.extend<{ request: APIRequestContext; leftWaiting: void; leadWrites: void }>({
  // (`give`, not `use`: the linter takes that name for a React hook.)
  request: async ({ playwright }, give) => {
    const api = await playwright.request.newContext({
      baseURL: APP_URL,
      extraHTTPHeaders: { 'X-KOLONI-Key': PAGE_KEY },
    })
    await give(api)
    await api.dispose()
  },
  // `page.request` would share the browser's headers, which carry no key: it is the one above.
  page: async ({ page, request }, give) => {
    Object.defineProperty(page, 'request', { value: request })
    await give(page)
  },
  // A spec that fails with a change still waiting - a file that steers agents (AGENTS.md) on its card - would hold
  // that file from every spec after it: one race in 17d once failed seven specs of its shard (14 Dec). After a
  // failed test, what waits in the chats it touched is turned down; a test that passes is left as it ends.
  leftWaiting: [
    async ({ request }, give, testInfo) => {
      const since = Date.now() - 2_000 // (the server's clock is this machine's: a little room)
      await give()
      if (testInfo.status !== testInfo.expectedStatus) await turnDownSince(request, since)
    },
    { auto: true },
  ],
  leadWrites: [
    async ({ request }, give) => {
      await give()
      await leadWritesBack(request)
    },
    { auto: true },
  ],
})
