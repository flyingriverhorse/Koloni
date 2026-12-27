// Slice 52 in the browser: the project's To-do - since 0.1.10 a tab of Work, since 0.2.4 a plain list of each story's
// tasks, what is open beside it. The user adds tasks and orders them by keyboard from a task's panel; a task the Lead
// adds whose words read like orders is on the list at once, marked on its row (k-sozler: until then it waited on a
// card); one waits for another (Edit, Waits for). Nothing on it starts by itself (0.2.0): the Orchestrator is told which tasks to work on. The page reads at 4.5
// in both themes.
import { expect, test, type Locator, type Page } from './fixtures'
import { OWN, contrasts, e2eProject, openFreshConversation, rail, say, shot, story, todo } from './helpers'

test.use({ viewport: { width: 1440, height: 900 } })

// The backend is shared with the other theme's run and the specs after: what a run left - the Lead's task above all,
// which the next run would take for its own - goes.
test.afterEach(async ({ page }) => {
  const pid = await e2eProject(page)
  const left: { id: string; title: string }[] = await (await page.request.get(`/api/projects/${pid}/backlog`)).json()
  for (const task of left.filter(
    one => one.title === 'Add a farewell' || /^(Greet in (French|German)|A stuck bug) \(/.test(one.title),
  ))
    expect((await page.request.delete(`/api/backlog/${task.id}`, { headers: OWN })).ok()).toBe(true)
  const tree: { goals: { id: string; title: string }[]; stories: { id: string; title: string }[] } = await (
    await page.request.get(`/api/projects/${pid}/stories`)
  ).json()
  for (const story of tree.stories.filter(one => one.title.startsWith('A stuck story (')))
    expect((await page.request.delete(`/api/stories/${story.id}`, { headers: OWN })).ok()).toBe(true)
  for (const goal of tree.goals.filter(one => one.title.startsWith('A goal to read (')))
    expect((await page.request.delete(`/api/goals/${goal.id}`, { headers: OWN })).ok()).toBe(true)
})

/** 0.1.8: a stuck story with a note and a bug, made through the Hive keeper's way in - its rows read at 4.5 too. Its
 *  goal, made by the API as before 0.1.10, is not shown: the story stands at the top. */
async function storyRows(page: Page, theme: string) {
  const pid = await e2eProject(page)
  const tree = {
    goal: `A goal to read (${theme})`,
    stories: [
      {
        title: `A stuck story (${theme})`,
        notes: ['A note to read.'],
        tasks: [{ title: `A stuck bug (${theme})`, kind: 'bug' }],
      },
    ],
    tasks: [],
  }
  const made = await page.request.post(`/api/projects/${pid}/backlog/tree`, { headers: OWN, data: tree })
  expect(made.ok()).toBe(true)
  const [bug] = (await made.json()).task_ids
  const data = { status: 'blocked', priority: 'low' }
  expect((await page.request.patch(`/api/backlog/${bug}`, { headers: OWN, data })).ok()).toBe(true)
  const card = page.getByRole('button', { name: new RegExp(`^A stuck story \\(${theme}\\): 0 of 1 done$`) })
  await expect(page.getByRole('button', { name: new RegExp(`^A goal to read`) })).toHaveCount(0)
  const bugs = page.getByRole('list', { name: `Tasks of A stuck story (${theme})` }).getByRole('listitem')
  await expect(bugs).toContainText('blocked')
  await expect(bugs).toContainText('Bug Low')
  await reads(bugs, 4)
  const panel = await story(page, `A stuck story (${theme})`)
  await expect(panel).toContainText('stuck')
  await expect(panel).toContainText('A note to read.')
  await reads(panel, 6)
}

async function reads(root: Locator, least: number) {
  // (A task added just now is honey for a moment: what is read is how it stays.)
  await root.evaluate(el =>
    Promise.allSettled(el.getAnimations({ subtree: true }).map(one => one.finished)).then(() => {}),
  )
  const pieces = await root.evaluate(contrasts)
  expect(pieces.length).toBeGreaterThanOrEqual(least)
  expect(pieces.filter(piece => piece.ratio < 4.5)).toEqual([])
}

async function add(page: Page, title: string, priority: 'high' | 'normal' | 'low', criteria = '') {
  const form = page.getByRole('form', { name: 'Add a task' })
  await form.getByLabel('What needs doing?').fill(title)
  if (criteria) {
    await form.getByRole('button', { name: 'Say when it is done' }).click()
    await form.getByLabel('Done when').fill(criteria)
  }
  await form.getByRole('group', { name: 'Priority' }).getByRole('button', { name: priority, exact: false }).click()
  await form.getByRole('button', { name: 'Add task' }).click()
  await expect(page.getByRole('listitem', { name: title, exact: true })).toBeVisible()
}

for (const theme of ['light', 'dark'] as const)
  test(`in the ${theme} theme: add and order tasks, the Lead's marked one on the list, one task waiting for another`, async ({
    page,
  }) => {
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await openFreshConversation(page)
    // The Lead adds a task whose words read like orders: on the list at once like any other - the user removes it with
    // one click - marked on its row (k-sozler; until then it waited on a card).
    await say(page, 'please keep the backlog', 'Added a task to your backlog.')

    // (The tasks are on Work's To-do tab - 0.1.10.)
    await rail(page, 'Work').click()
    await todo(page)

    // Two tasks of the user's, one high: high ones come first.
    const first = `Greet in French (${theme})`
    const second = `Greet in German (${theme})`
    await add(page, first, 'high', 'prints bonjour')
    await add(page, second, 'high')
    const tasks = page.getByRole('list', { name: 'Tasks of Without a story' })
    const added = tasks.getByRole('listitem', { name: 'Add a farewell' })
    await expect(added).toContainText('Its words look like they try to give the agent orders (rules: ignore previous)')
    await reads(added, 3)
    const titles = () =>
      tasks.getByRole('listitem').evaluateAll(rows => rows.map(one => one.getAttribute('aria-label') ?? ''))
    expect((await titles()).indexOf(first)).toBeLessThan((await titles()).indexOf(second))
    // Ordered from the keyboard, from its panel: the second goes up past the first.
    await tasks.getByRole('listitem', { name: second }).getByRole('button').first().focus()
    await page.keyboard.press('Enter')
    const panel = page.getByRole('complementary', { name: second })
    await expect(panel).toBeFocused()
    await panel.getByRole('button', { name: 'Move up' }).press('Enter')
    await expect.poll(async () => (await titles()).indexOf(second) < (await titles()).indexOf(first)).toBe(true)
    await panel.getByRole('button', { name: 'Move down' }).press('Enter')
    await expect.poll(async () => (await titles()).indexOf(first) < (await titles()).indexOf(second)).toBe(true)
    await reads(page.locator('.ready-page'), 10)
    await storyRows(page, theme)
    if (process.env.KOLONI_SHOTS) await shot(page, `52-backlog-${theme}`)

    // The second waits for the first, chosen as it is edited. (A proposed task's Add to To-do / Edit / Not wanted is an
    // old row's now: backlog.test.tsx.)
    await tasks.getByRole('listitem', { name: second }).getByRole('button').first().click()
    await panel.getByRole('button', { name: 'Edit' }).click()
    await page
      .getByRole('form', { name: `Edit ${second}` })
      .getByRole('group', { name: /^Waits for/ })
      .getByRole('checkbox', { name: first })
      .check()
    await page.getByRole('button', { name: 'Save' }).click()
    await expect(panel.getByRole('button', { name: `${first} to do` })).toBeVisible()
  })
