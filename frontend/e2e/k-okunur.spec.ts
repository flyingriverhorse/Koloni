import { expect, type Locator, test } from './fixtures'
import { openFreshConversation, repoProject, say } from './helpers'

/** Where an element stands in the window, top edge. */
const top = async (one: Locator) => Math.round((await one.boundingBox())!.y)

test('Talk, an agent’s window and Notes show the short of what agents write; the whole opens in its place, KOLONİ’s part apart', async ({
  page,
}) => {
  test.setTimeout(90_000)
  await page.setViewportSize({ width: 1440, height: 700 })
  const cid = await openFreshConversation(page, { root: repoProject('okunur') })
  const chat = page.getByRole('region', { name: 'Chat' })
  await say(page, 'Keep a list of our suppliers', 'It is ready, and waits for you')
  await say(page, 'Now the opening hours too', 'It is ready, and waits for you')
  const states = async () => {
    const { runs } = await (await page.request.get(`/api/conversations/${cid}`)).json()
    return (runs as { status: string }[]).map(run => run.status)
  }
  await expect.poll(states, { timeout: 60_000 }).toEqual(['completed', 'completed'])

  // Talk: the job, and the report's plain sentences with KOLONİ's record under them - nothing else of either.
  await chat.getByRole('tab', { name: /^Talk/ }).click()
  const [task, report] = [0, 1].map(at => chat.locator('.channel-message').nth(at))
  await expect(task).toContainText('Make a page that lists our suppliers.')
  await expect(task).not.toContainText('README.md')
  await expect(report).toContainText('The number of the bakery is missing')
  await expect(report).toContainText('from KOLONİ’s record')
  await expect(report).not.toContainText(/WAITS|Known problems/)

  // Opened by the keyboard, all of it in the same place: nothing above it moves, and KOLONİ's part stands apart.
  const more = report.getByRole('button', { name: 'Show all of Coder’s report' })
  await more.focus()
  const before = await top(report)
  await page.keyboard.press('Enter')
  await expect(report.getByRole('heading', { name: 'Known problems' })).toBeVisible()
  expect(await top(report)).toBe(before)
  const koloni = report.getByRole('group', { name: 'KOLONİ added for the Orchestrator' })
  await expect(koloni).toContainText('take_in merges it')
  await expect(report.locator('.channel-said')).not.toContainText('take_in')
  // Folded again from its end, its place stays in sight.
  await report.getByRole('button', { name: 'Show less of Coder’s report' }).click()
  await expect(more).toBeFocused()
  await expect(more).toBeInViewport()

  // Notes: a message whose agents left none says so; KOLONİ's own note is folded under, and not counted.
  await chat.getByRole('tab', { name: 'Notes', exact: true }).click()
  await expect(chat.getByText(/^Notes that agents and you leave/)).toBeVisible()
  await expect(chat.getByRole('group', { name: 'KOLONİ added for the Orchestrator' })).not.toContainText('This turn')
  await chat.getByLabel('Whose notes').selectOption({ index: 0 })
  await expect(chat.getByRole('option').first()).toContainText('· 1 note')
  await expect(chat.locator('.channel-message').first().locator('strong')).toHaveText('suppliers.md')
  await chat.getByRole('button', { name: 'Show all of KOLONİ’s note' }).click()
  await expect(chat.getByText('This turn is done. Done: Coder.')).toBeVisible()

  // The agent's window says the same as Talk: the short, then all of it with KOLONİ's part apart.
  const coder = page.locator('.react-flow__node-agent', { hasText: 'Coder' }).first()
  await coder.dblclick()
  const own = page.getByRole('region', { name: 'Agent window' })
  await expect(own.locator('.agent-report')).toBeVisible()
  await expect(own).not.toContainText('take_in')
  await own.getByRole('button', { name: 'Show all of Coder’s report' }).click()
  await expect(own.getByRole('group', { name: 'KOLONİ added for the Orchestrator' })).toContainText('take_in merges it')
})
