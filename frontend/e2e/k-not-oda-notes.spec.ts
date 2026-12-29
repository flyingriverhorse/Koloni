import { expect, type Page, test } from './fixtures'
import { contrasts, openFreshConversation, say } from './helpers'

// K-not-oda; since 0.2.5 there is no Notes tab. An old chat's turn that ran two teams - their agents and notes, the team
// rows gone - and a note of yours, from when you could leave one, opens with every note in Talk; KOLONİ's of where the turn
// ended is in no tab. One real turn gives a real record; the page is then handed it with the old teams' agents and notes put
// in it (no model plays a turn like that). Nothing leaves the machine.

type Json = Record<string, unknown>

/** The record of `id`'s chat with an old Web app and Docs team's agents, and their notes. */
async function twoTeams(page: Page, id: string): Promise<Json> {
  const snap = (await (await page.request.get(`/api/conversations/${id}`)).json()) as Json & {
    agents: Json[]
    runs: Json[]
    conversation: Json
    board_posts: Json[]
  }
  const [lead, run] = [snap.agents[0], snap.runs[0]]
  const agent = (aid: string, role: string, parent: string) => ({
    ...lead,
    id: aid,
    role_name: role,
    name: role,
    parent_agent_id: parent,
    depth: parent === lead.id ? 1 : 2,
    status: 'completed',
    task: null,
  })
  const note = (seq: number, agentId: string | null, content: string) => ({
    id: `n${seq}`,
    run_id: run.id,
    agent_id: agentId,
    content,
    seq,
    created_at: run.started_at,
    koloni: false,
  })
  const L = lead.id as string
  return {
    ...snap,
    agents: [lead, agent('wl', 'Web app lead', L), agent('wc', 'Coder', 'wl'), agent('dl', 'Docs lead', L)],
    board_posts: [
      note(1, 'wc', 'web/app.js is mine.'),
      note(2, 'wl', 'The API is /v2 from now on.'),
      note(3, 'dl', 'b.md waits for the API.'),
      note(4, null, 'Keep the words short.'),
      {
        ...note(5, null, 'This turn is done. Done: Web app lead, Coder, Docs lead.'),
        koloni: true,
        created_at: run.ended_at,
      },
    ],
  }
}

for (const theme of ['light', 'dark'] as const) {
  test(`an old chat's notes, yours too, are read in Talk, and KOLONİ's of its end in no tab (${theme})`, async ({
    page,
  }, testInfo) => {
    test.setTimeout(60_000)
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    // (The chat is as tall as the canvas: every note in the shot.)
    await page.setViewportSize({ width: 1440, height: 1000 })
    const id = await openFreshConversation(page)
    await say(page, 'hello, the notes of two teams', 'Hello! Ask me to read or change a file.')
    const record = await twoTeams(page, id)
    // The real turn did what it was asked with no agent: KOLONİ noted nothing of it.
    expect((await (await page.request.get(`/api/conversations/${id}`)).json()).board_posts).toEqual([])
    await page.route(
      url => url.pathname === `/api/conversations/${id}`,
      route => (route.request().method() === 'GET' ? route.fulfill({ json: record }) : route.fallback()),
    )
    await page.reload()

    const chat = page.getByRole('region', { name: 'Chat' })
    await expect(chat.getByRole('tab')).toHaveText(['Chat', /^Talk\s*4$/])
    await chat.getByRole('tab', { name: /^Talk/ }).click()
    // No group by team, no team's colour, nothing marked for every team.
    await expect(chat.getByRole('region')).toHaveCount(0)
    const list = chat.locator('.msg-list')
    await expect(list.locator('.channel-head > :first-child')).toHaveText([
      'Coder → everyone · note',
      'Web app lead → everyone · note',
      'Docs lead → everyone · note',
      'You → everyone · note',
    ])
    for (const said of ['web/app.js is mine.', 'The API is /v2 from now on.', 'b.md waits for the API.'])
      await expect(list).toContainText(said)
    await expect(list.locator('.channel-message').last()).toContainText('Keep the words short.')
    await expect(list.locator('.team-dot')).toHaveCount(0)
    await expect(list).not.toContainText(/for every team|This turn is done/)
    // Every word of it reads in this theme.
    expect((await chat.locator('.msg-list').evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])

    const file = testInfo.outputPath(`notes-two-teams-${theme}.png`)
    await chat.screenshot({ path: file })
    await testInfo.attach(`Talk of an old chat of two teams (${theme})`, {
      path: file,
      contentType: 'image/png',
    })
  })
}
