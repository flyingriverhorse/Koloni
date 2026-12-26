import { expect, type Page, test } from './fixtures'
import { openFreshConversation, say, settled, shot } from './helpers'

// K-canvas-dili (mockup W): lines on the canvas. One real turn gives a real record; the page is then handed that record
// with agents and their talk put in it (as the server gives them - no model plays a turn like that). `twoTeams` is an
// old chat's agents of two teams (their team rows gone in 0.2.1): a tree like any. Nothing leaves the machine.

type Json = Record<string, unknown>
const at = '2026-10-26T14:26:00Z'

/** The record of `id`'s chat with the two old teams' agents in its turn. */
async function twoTeams(page: Page, id: string): Promise<Json> {
  const snap = (await (await page.request.get(`/api/conversations/${id}`)).json()) as Json & {
    agents: Json[]
    runs: Json[]
    conversation: Json
  }
  const [lead, run] = [snap.agents[0], { ...snap.runs[0], status: 'running', ended_at: null }]
  const agent = (aid: string, role: string, parent: string, status = 'completed') => ({
    ...lead,
    id: aid,
    role_name: role,
    name: role,
    parent_agent_id: parent,
    depth: parent === lead.id ? 1 : 2,
    status,
    task: null,
    input_tokens: 9000,
    output_tokens: 900,
  })
  const said = (mid: string, from: string, to: string, kind: string, content: string) => ({
    id: mid,
    run_id: run.id,
    from_agent_id: from,
    to_agent_id: to,
    kind,
    content,
    created_at: at,
  })
  const L = lead.id as string
  return {
    ...snap,
    runs: [run],
    agents: [
      { ...lead, status: 'running' },
      agent('wl', 'Web lead', L, 'waiting'),
      agent('ui', 'UI designer', 'wl'),
      agent('wc', 'Coder', 'wl'),
      agent('sec', 'Security', 'wl'),
      agent('uir', 'UI review', 'wl'),
      agent('cr', 'Code review', 'wl'),
      agent('wc2', 'Coder 2', 'wl'),
      agent('cr2', 'Code review 2', 'wl'),
      agent('wc3', 'Coder 3', 'wl', 'running'),
      agent('bl', 'Backend lead', L, 'running'),
      agent('bc', 'Coder', 'bl', 'running'),
      agent('bt', 'Tester', 'bl'),
    ],
    channel_messages: [
      said('m1', 'wc', 'ui', 'message', 'What text goes on the empty list?'),
      said('m2', 'ui', 'wc', 'reply', '"Nothing counted yet."'),
      said('f1', 'uir', 'ui', 'findings', '- The empty list shows no text | kind: ui | role: UI designer'),
      said(
        'f2',
        'cr',
        'wc2',
        'findings',
        '- count() throws on an empty list | kind: code | role: Coder\n- no test for [] | kind: code | role: Coder',
      ),
      said('f3', 'cr2', 'wc3', 'findings', '- the test of [] is skipped | kind: code | role: Coder'),
      said('m3', 'wc2', 'bc', 'message', 'What does count([]) give?'),
      said('m4', 'bc', 'wc2', 'reply', '0, and I am adding a test for it.'),
    ],
  }
}

/** Whether the box of what was said lies clear of the chat floating over the canvas. */
async function clearOfChat(page: Page) {
  const [box, chat] = [
    await page.getByRole('region', { name: 'What was said' }).boundingBox(),
    await page.locator('.chat').boundingBox(),
  ]
  return (
    !!box &&
    !!chat &&
    (box.y + box.height <= chat.y ||
      box.y >= chat.y + chat.height ||
      box.x + box.width <= chat.x ||
      box.x >= chat.x + chat.width)
  )
}

// B-132: what was said opens where the chat is not (live: at the top left, under it): beside its column at the
// canvas's left edge, where the chat has stood since 0.1.4.
test('what was said is clear of the chat', async ({ page }) => {
  test.setTimeout(60_000)
  await page.setViewportSize({ width: 1440, height: 900 })
  const id = await openFreshConversation(page)
  await say(page, 'hello, where it is said', 'Hello! Ask me to read or change a file.')
  const record = await twoTeams(page, id)
  await page.route(
    url => url.pathname === `/api/conversations/${id}`,
    route => (route.request().method() === 'GET' ? route.fulfill({ json: record }) : route.fallback()),
  )
  await page.reload()
  await settled(page)
  await page.locator('.react-flow__node[data-id="agent:wc2"] .node-head').click()
  await expect(page.getByRole('region', { name: 'What was said' })).toContainText('0, and I am adding a test for it.')
  expect(await clearOfChat(page)).toBe(true)
})

// B-133: in a chat with no teams, two agents' talk is the same bubble - its count, its pair's colour, a click on it.
test('talk between agents of no team is a bubble too, and a pick shows what was said', async ({ page }) => {
  test.setTimeout(60_000)
  await page.setViewportSize({ width: 1440, height: 900 })
  const id = await openFreshConversation(page)
  await say(page, 'hello, no teams', 'Hello! Ask me to read or change a file.')
  const snap = (await (await page.request.get(`/api/conversations/${id}`)).json()) as Json & {
    agents: Json[]
    runs: Json[]
    conversation: Json
  }
  const [lead, run] = [snap.agents[0], snap.runs[0]]
  const agent = (aid: string, role: string) => ({
    ...lead,
    id: aid,
    role_name: role,
    name: role,
    parent_agent_id: lead.id,
    depth: 1,
    status: 'completed',
    task: 'its part',
  })
  const said = (mid: string, from: string, to: string, kind: string, content: string) => ({
    id: mid,
    run_id: run.id,
    from_agent_id: from,
    to_agent_id: to,
    kind,
    content,
    created_at: at,
  })
  const record = {
    ...snap,
    agents: [lead, agent('c1', 'Coder'), agent('t1', 'Tester')],
    channel_messages: [
      said('m1', 'c1', 't1', 'message', 'Does it pass?'),
      said('m2', 't1', 'c1', 'reply', 'All green.'),
    ],
  }
  await page.route(
    url => url.pathname === `/api/conversations/${id}`,
    route => (route.request().method() === 'GET' ? route.fulfill({ json: record }) : route.fallback()),
  )
  await page.reload()
  await settled(page)
  const bubble = page.locator('.edge-talk')
  await expect(bubble).toHaveCount(1)
  await expect(bubble).toHaveText('💬 2')
  await expect(bubble).toHaveAttribute(
    'title',
    /^Coder ↔ Tester · the last: All green\.$|^Tester ↔ Coder · the last: All green\.$/,
  )
  await expect(bubble.locator('.edge-talk-dot')).toHaveCount(1)
  await bubble.click()
  const box = page.getByRole('region', { name: 'What was said' })
  await expect(box).toContainText('Does it pass?')
  await box.getByRole('button', { name: 'Close what was said' }).click()
  await page.locator('.react-flow__node[data-id="agent:c1"]').click()
  await expect(page.getByRole('region', { name: 'What was said' })).toContainText('All green.')
  // The user's (6 Nov): it opens on the canvas's right, at its top and above the buttons at its foot; its head drags it -
  // not the canvas.
  const [put, buttons, flow] = await Promise.all(
    ['.canvas-said', '.react-flow__controls', '.react-flow'].map(one => page.locator(one).boundingBox()),
  )
  expect(put!.x + put!.width).toBeGreaterThan(flow!.x + flow!.width / 2)
  expect(put!.y).toBeGreaterThanOrEqual(flow!.y)
  expect(put!.y + put!.height).toBeLessThanOrEqual(buttons!.y)
  await settled(page)
  const view = await page.locator('.react-flow__viewport').getAttribute('style')
  await page.mouse.move(put!.x + 120, put!.y + 12)
  await page.mouse.down()
  await page.mouse.move(put!.x - 180, put!.y + 112, { steps: 5 })
  await page.mouse.up()
  const moved = await page.locator('.canvas-said').boundingBox()
  expect([Math.round(moved!.x - put!.x), Math.round(moved!.y - put!.y)]).toEqual([-300, 100])
  await settled(page)
  expect(await page.locator('.react-flow__viewport').getAttribute('style')).toBe(view)
  await expect(page.getByRole('region', { name: 'What was said' })).toBeVisible()
})

// 30 Nov (the user's picture): a turn's Checks node of four lines was drawn over the Scout under it. The record of a real turn
// is handed its Checked section (four lines) and the Scout's record of before 0.2.0, as a server of then gave them - no model
// plays a turn like that. Now that Checked is gone neither is drawn: an old chat opens with no Checks node and no section.
test('an old chat’s Checked section draws no Checks node and no section under the answer, and a Scout of before 0.2.0 is not drawn', async ({
  page,
}) => {
  test.setTimeout(60_000)
  await page.setViewportSize({ width: 1440, height: 900 })
  const id = await openFreshConversation(page)
  await say(page, 'hello, the checks and the scout', 'Hello! Ask me to read or change a file.')
  const snap = (await (await page.request.get(`/api/conversations/${id}`)).json()) as Json & {
    messages: Json[]
    runs: Json[]
  }
  const run = snap.runs[0]
  const answer = snap.messages.find(m => m.run_id === run.id && m.role === 'assistant')!
  const row = (
    kind: string,
    state: string,
    text: string,
    command: string | null = null,
    counts: Json | null = null,
  ) => ({
    kind,
    state,
    text,
    command,
    started_at: null,
    counts,
  })
  const tests = 'python checks/run_all.py'
  const checked = {
    ...answer,
    id: 'checked-4',
    role: 'checked',
    content: '',
    checked: [
      row('note', 'note', 'Not taken as a test command: npm test'),
      row('tests', 'passed', `Tests passed: ${tests}`, tests, { passed: 7, failed: 0, skipped: 0, unit: 'tests' }),
      row('review', 'note', 'No review: a small change'),
      row('test', 'note', 'Not checked: a test for the change'),
    ],
  }
  const po = { provider_name: null, model_id: 'fake', heard: true, proposed: 1, dropped: [], dropped_more: 0 }
  const record = { ...snap, runs: [{ ...run, po }], messages: [...snap.messages, checked] }
  await page.route(
    url => url.pathname === `/api/conversations/${id}`,
    route => (route.request().method() === 'GET' ? route.fulfill({ json: record }) : route.fallback()),
  )
  await page.reload()
  const chat = page.getByRole('region', { name: 'Chat' })
  await expect(chat.getByText('Hello! Ask me to read or change a file.')).toBeVisible()
  await settled(page)
  await expect(page.locator('.react-flow__node-checks')).toHaveCount(0)
  await expect(chat.getByRole('region', { name: 'Checked' })).toHaveCount(0)
  await expect(chat.getByText(`Tests passed: ${tests}`)).toHaveCount(0)
  await expect(page.locator('.react-flow__node-po')).toHaveCount(0)
  const runId = run.id as string
  await expect(page.locator(`.react-flow__edge[data-id$=">checks:${runId}"]`)).toHaveCount(0)
  await expect(page.locator(`.react-flow__edge[data-id$=">po:${runId}"]`)).toHaveCount(0)
})

// The owner's of 10 Dec: the Orchestrator opened a Coder and a Reviewer, side by side; it talked with each, and
// they with each other - three 💬 counts. In the default layout each sits on its own line, none over another, and a
// hover on one marks its line and its two cards.
test('three talks round two agents side by side: each count on its own line, none over another', async ({ page }) => {
  test.setTimeout(60_000)
  await page.setViewportSize({ width: 1440, height: 900 })
  const id = await openFreshConversation(page)
  await say(page, 'hello, three talks', 'Hello! Ask me to read or change a file.')
  const snap = (await (await page.request.get(`/api/conversations/${id}`)).json()) as Json & {
    agents: Json[]
    runs: Json[]
    conversation: Json
  }
  const [lead, run] = [snap.agents[0], snap.runs[0]]
  const agent = (aid: string, role: string) => ({
    ...lead,
    id: aid,
    role_name: role,
    name: role,
    parent_agent_id: lead.id,
    depth: 1,
    status: 'completed',
    task: 'its part',
  })
  const said = (mid: string, from: string, to: string, kind: string, content: string) => ({
    id: mid,
    run_id: run.id,
    from_agent_id: from,
    to_agent_id: to,
    kind,
    content,
    created_at: at,
  })
  const lid = lead.id as string
  const record = {
    ...snap,
    agents: [lead, agent('c1', 'Coder'), agent('r1', 'Reviewer')],
    channel_messages: [
      said('m1', lid, 'c1', 'message', 'Export it as CSV.'),
      said('m2', 'c1', lid, 'reply', 'Done.'),
      said('m3', lid, 'r1', 'message', 'Look at the CSV.'),
      said('m4', 'r1', lid, 'reply', 'Looked.'),
      said('m5', 'r1', 'c1', 'message', 'Quote the commas?'),
      said('m6', 'c1', 'r1', 'reply', 'Quoted.'),
    ],
  }
  await page.route(
    url => url.pathname === `/api/conversations/${id}`,
    route => (route.request().method() === 'GET' ? route.fulfill({ json: record }) : route.fallback()),
  )
  await page.reload()
  await settled(page)
  const chips = page.locator('.edge-talk')
  await expect(chips).toHaveCount(3)
  await shot(page, 'k-talk-chips')
  const boxes = await chips.evaluateAll(all =>
    all.map(one => {
      const box = one.getBoundingClientRect()
      return { name: one.getAttribute('aria-label') ?? '', x: box.left, y: box.top, w: box.width, h: box.height }
    }),
  )
  const over = boxes.flatMap((a, i) =>
    boxes
      .slice(i + 1)
      .filter(b => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h)
      .map(b => `${a.name} over ${b.name}`),
  )
  expect(over).toEqual([])
  // The talk between the two: a bracket round their foot, its count clear of both cards (and of the lines at their top).
  const talkBox = (await chips.filter({ has: page.locator('.edge-talk-dot') }).boundingBox())!
  for (const id of ['c1', 'r1']) {
    const card = (await page.locator(`.react-flow__node[data-id="agent:${id}"]`).boundingBox())!
    const meets =
      talkBox.x < card.x + card.width &&
      card.x < talkBox.x + talkBox.width &&
      talkBox.y < card.y + card.height &&
      card.y < talkBox.y + talkBox.height
    expect(meets, id).toBe(false)
    expect(talkBox.y, id).toBeGreaterThan(card.y + card.height)
  }
  // Whose is it: each names both ends; a hover marks its line and its two cards, the rest fades.
  const theirs = chips.filter({ has: page.locator('.edge-talk-dot') })
  await expect(theirs).toHaveAttribute('aria-label', /^(Coder and Reviewer|Reviewer and Coder) talked: 2 messages/)
  await theirs.hover()
  await expect(page.locator('.react-flow__node[data-id="agent:c1"]')).not.toHaveClass(/canvas-faded/)
  await expect(page.locator('.react-flow__node[data-id="agent:r1"]')).not.toHaveClass(/canvas-faded/)
  await expect(page.locator(`.react-flow__node[data-id="agent:${lid}"]`)).toHaveClass(/canvas-faded/)
  await page.mouse.move(5, 5)
  await expect(page.locator(`.react-flow__node[data-id="agent:${lid}"]`)).not.toHaveClass(/canvas-faded/)
})

// The user's (25 Dec): an agent put elsewhere left its note card, and the card's short line, where it had been.
test('an agent dragged takes its note card and the card’s line along, down and to the right', async ({ page }) => {
  test.setTimeout(60_000)
  await page.setViewportSize({ width: 1440, height: 900 })
  const id = await openFreshConversation(page)
  await say(page, 'hello, a card to take along', 'Hello! Ask me to read or change a file.')
  const snap = (await (await page.request.get(`/api/conversations/${id}`)).json()) as Json & {
    agents: Json[]
    runs: Json[]
  }
  const [lead, run] = [snap.agents[0], snap.runs[0]]
  const agent = (aid: string, name: string) => ({
    ...lead,
    ...{ id: aid, role_name: name, name, parent_agent_id: lead.id, depth: 1, status: 'completed', task: 'its part' },
  })
  const noted = (nid: string, by: unknown, seq: number) => ({
    ...{ id: nid, run_id: run.id, agent_id: by, content: 'the names are in names.txt', seq },
    ...{ created_at: at, read_by: [], koloni: false },
  })
  const record = {
    ...snap,
    agents: [lead, agent('c1', 'Coder'), agent('d1', 'Docs writer')],
    board_posts: [noted('n1', lead.id, 1), noted('n2', 'c1', 2), noted('n3', 'd1', 3)],
  }
  await page.route(
    url => url.pathname === `/api/conversations/${id}`,
    route => (route.request().method() === 'GET' ? route.fulfill({ json: record }) : route.fallback()),
  )
  await page.reload()
  const card = (by: string) => `shared:${run.id as string}:${by}`
  /** Where the middle of each lies: these nodes, and the two ends of a card's line. */
  const middles = async (selector: string) =>
    page.locator(selector).evaluateAll(all =>
      all.map(one => {
        const box = one.getBoundingClientRect()
        return [box.left + box.width / 2, box.top + box.height / 2]
      }),
    )
  const nodeAt = (nid: string) => middles(`.react-flow__node[data-id="${nid}"]`)
  const cardAt = async (by: string) => [
    ...(await nodeAt(card(by))),
    ...(await middles(`.react-flow__edge[data-id="shared:${card(by)}"] .edge-door`)),
  ]
  const from = (points: number[][], [[x, y]]: number[][]) =>
    points.map(p => [Math.round(p[0] - x), Math.round(p[1] - y)])
  for (const turn of [null, 'Draw the work to the right']) {
    if (turn) await page.getByRole('button', { name: turn }).click()
    await settled(page)
    await expect(page.locator('.edge-door')).toHaveCount(6)
    const before = { agent: await nodeAt('agent:d1'), other: await cardAt('agent:c1'), top: await cardAt('top') }
    const hangs = from(await cardAt('agent:d1'), before.agent)
    expect(hangs).toHaveLength(3)
    const goesAlong = async (dx: number, dy: number) => {
      await expect.poll(async () => from(await nodeAt('agent:d1'), before.agent)).toEqual([[dx, dy]])
      const now = from(await cardAt('agent:d1'), await nodeAt('agent:d1')).flat()
      // (A pixel: they are rounded.)
      for (const [i, one] of hangs.flat().entries()) expect(Math.abs(now[i] - one), `${i}`).toBeLessThanOrEqual(1)
      expect([await cardAt('agent:c1'), await cardAt('top')]).toEqual([before.other, before.top])
    }
    const [[x, y]] = before.agent
    await page.mouse.move(x, y)
    await page.mouse.down()
    // (The first steps only begin the drag.)
    await page.mouse.move(x + 60, y + 60, { steps: 6 })
    let held = 0
    await expect
      .poll(async () => {
        const [was, [[now]]] = [held, from(await nodeAt('agent:d1'), before.agent)]
        held = now
        return now > 30 && now === was
      })
      .toBe(true)
    await goesAlong(held, held)
    await page.mouse.move(x + 90, y + 150, { steps: 6 })
    await page.mouse.up()
    await goesAlong(held + 30, held + 90)
    // Everyone's card hangs under the Orchestrator's box: it goes with that one, the others stay.
    const box = `agent:${lead.id as string}`
    const [was, stays] = [await nodeAt(box), await cardAt('agent:d1')]
    const top = from(await cardAt('top'), was).flat()
    await page.mouse.move(was[0][0], was[0][1])
    await page.mouse.down()
    await page.mouse.move(was[0][0] - 60, was[0][1] - 40, { steps: 6 })
    await page.mouse.up()
    await expect.poll(async () => from(await nodeAt(box), was)[0][0]).toBeLessThan(-30)
    await expect
      .poll(async () => {
        const now = from(await cardAt('top'), await nodeAt(box)).flat()
        return Math.max(...now.map((one, i) => Math.abs(one - top[i])))
      })
      .toBeLessThanOrEqual(1)
    expect(await cardAt('agent:d1')).toEqual(stays)
  }
})

// The user's (25 Dec): a Coder's note card stood right under its box, over the lines to the answers below.
test('no line of the work runs behind a note card, down and to the right', async ({ page }) => {
  test.setTimeout(60_000)
  await page.setViewportSize({ width: 1440, height: 900 })
  const id = await openFreshConversation(page)
  await say(page, 'hello, notes beside the work', 'Hello! Ask me to read or change a file.')
  const snap = (await (await page.request.get(`/api/conversations/${id}`)).json()) as Json & {
    agents: Json[]
    runs: Json[]
  }
  const [lead, run] = [snap.agents[0], snap.runs[0]]
  const agent = (aid: string, name: string, parent: unknown, depth: number) => ({
    ...lead,
    ...{ id: aid, role_name: name, name, parent_agent_id: parent, depth, status: 'completed', task: 'its part' },
  })
  const noted = (by: unknown, seq: number) => ({
    ...{ id: `n${seq}`, run_id: run.id, agent_id: by, content: 'the names are in names.txt', seq },
    ...{ created_at: at, read_by: [], koloni: false },
  })
  const record = {
    ...snap,
    agents: [
      ...[lead, agent('c1', 'Coder', lead.id, 1), agent('d1', 'Docs writer', lead.id, 1)],
      ...[agent('k1', 'Tester', 'c1', 2), agent('k2', 'Reviewer', 'c1', 2)],
    ],
    board_posts: [lead.id, 'c1', 'c1', 'c1', 'd1', 'k1'].map((by, i) => noted(by, i + 1)),
  }
  await page.route(
    url => url.pathname === `/api/conversations/${id}`,
    route => (route.request().method() === 'GET' ? route.fulfill({ json: record }) : route.fallback()),
  )
  await page.reload()
  /** The lines that run through a card, or a card that lies on a box - as the page draws them. */
  const covered = () =>
    page.locator('.react-flow').evaluate(flow => {
      const rects = (selector: string) =>
        [...flow.querySelectorAll(selector)].map(one => ({
          id: one.getAttribute('data-id'),
          box: one.getBoundingClientRect(),
        }))
      const cards = rects('.react-flow__node-shared')
      const boxes = rects('.react-flow__node:not(.react-flow__node-shared)')
      const lies = cards.flatMap(({ id, box: a }) =>
        boxes
          .filter(({ box: b }) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom)
          .map(b => `${id} on ${b.id}`),
      )
      const lines = [...flow.querySelectorAll('.react-flow__edge:not([data-id^="shared:"])')]
      const behind = lines.flatMap(line => {
        const path = line.querySelector<SVGPathElement>('.react-flow__edge-path')!
        const [length, onPage] = [path.getTotalLength(), path.getScreenCTM()!]
        const points = Array.from({ length: 200 }, (_, i) =>
          path.getPointAtLength((length * i) / 199).matrixTransform(onPage),
        )
        return cards
          .filter(({ box: b }) => points.some(p => p.x > b.left && p.x < b.right && p.y > b.top && p.y < b.bottom))
          .map(card => `${line.getAttribute('data-id')} behind ${card.id}`)
      })
      return { cards: cards.length, lines: lines.length, behind, lies }
    })
  for (const turn of [null, 'Draw the work to the right']) {
    if (turn) await page.getByRole('button', { name: turn }).click()
    await expect(page.locator('.react-flow__node-shared')).toHaveCount(4)
    await settled(page)
    await expect.poll(covered).toEqual({ cards: 4, lines: 5, behind: [], lies: [] })
  }
})

// The user's (26 Dec): of three opened together the third went under the first, with two lines round the boxes at the left.
test('each of the agents opened together in several rows has its lines at its side, by the gap between them, a dragged one too', async ({
  page,
}) => {
  test.setTimeout(60_000)
  await page.setViewportSize({ width: 1010, height: 900 })
  const id = await openFreshConversation(page)
  await say(page, 'hello, five at once', 'Hello! Ask me to read or change a file.')
  const snap = (await (await page.request.get(`/api/conversations/${id}`)).json()) as Json & {
    agents: Json[]
    runs: Json[]
    messages: Json[]
  }
  const [lead, run] = [snap.agents[0], snap.runs[0]]
  const user = snap.messages.find(m => m.role === 'user')
  const of = (n: number) => Array.from({ length: n }, (_, i) => `s${i}`)
  /** `n` opened by the first answer, whose reports woke the next. */
  const record = (n: number) => ({
    ...snap,
    runs: [run, { ...run, id: 'w', woken: true, by_user: false, woken_by: run.id }],
    messages: [
      ...snap.messages,
      ...of(n).map(by => ({
        ...user,
        ...{ id: `report-${by}`, run_id: 'w', role: 'agent', agent_id: 'w', from_agent_id: by, content: 'done' },
      })),
    ],
    agents: [
      lead,
      ...of(n).map(aid => ({
        ...lead,
        ...{ id: aid, role_name: 'Coder', name: aid, parent_agent_id: lead.id, depth: 1, task: 'its part' },
      })),
      { ...lead, id: 'w', run_id: 'w' },
    ],
    board_posts: [
      {
        id: 'n1',
        run_id: run.id,
        agent_id: 's1',
        content: 'noted',
        seq: 1,
        created_at: at,
        read_by: [],
        koloni: false,
      },
    ],
  })
  let shown = record(3)
  await page.route(
    url => url.pathname === `/api/conversations/${id}`,
    route => (route.request().method() === 'GET' ? route.fulfill({ json: shown }) : route.fallback()),
  )
  const box = (n: string) => page.locator(`.react-flow__node[data-id="agent:${n}"]`)
  await page.reload()
  await expect(box('w')).toBeVisible()
  await settled(page)
  const tops = await Promise.all(of(3).map(async n => Math.round((await box(n).boundingBox())!.y)))
  expect(new Set(tops).size).toBe(1)

  shown = record(5)
  await page.reload()
  await expect(box('s4')).toBeVisible()
  await settled(page)
  const from = `agent:${lead.id as string}`
  /** Whether its line in and its line out meet the box at a side; and which of the two runs through a box or a card. */
  const lines = (n: string) =>
    page.locator('.react-flow').evaluate(
      (flow, [into, out, own]) => {
        const at = (id: string, share: number) => {
          const path = flow.querySelector<SVGPathElement>(`.react-flow__edge[data-id="${id}"] .react-flow__edge-path`)!
          return path.getPointAtLength(path.getTotalLength() * share).matrixTransform(path.getScreenCTM()!)
        }
        const box = flow.querySelector(`.react-flow__node[data-id="${own}"]`)!.getBoundingClientRect()
        const nodes = [...flow.querySelectorAll('.react-flow__node')].map(one => one.getBoundingClientRect())
        const behind = [into, out].filter(id =>
          Array.from({ length: 200 }, (_, i) => at(id, i / 199)).some(p =>
            nodes.some(b => p.x > b.left + 2 && p.x < b.right - 2 && p.y > b.top + 2 && p.y < b.bottom - 2),
          ),
        )
        const side = [at(into, 1), at(out, 0)].map(p => {
          const beside = Math.min(Math.abs(p.x - box.left), Math.abs(p.x - box.right))
          return beside < 2 && p.y > box.top && p.y < box.bottom
        })
        return { side, behind }
      },
      [`${from}>agent:${n}`, `agent:${n}>agent:w`, `agent:${n}`],
    )
  for (const n of of(5)) await expect.poll(() => lines(n), n).toEqual({ side: [true, true], behind: [] })
  const was = (await box('s1').boundingBox())!
  await page.mouse.move(was.x + was.width / 2, was.y + 12)
  await page.mouse.down()
  await page.mouse.move(was.x + was.width / 2 + 40, was.y + 32, { steps: 6 })
  await page.mouse.up()
  await expect.poll(async () => (await box('s1').boundingBox())!.x - was.x).toBeGreaterThan(20)
  for (const n of of(5)) await expect.poll(() => lines(n), n).toEqual({ side: [true, true], behind: [] })
})
