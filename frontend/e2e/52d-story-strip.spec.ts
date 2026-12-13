// 0.1.8, a story's notebook in the browser: a story with a note of the Hive keeper's shows it in its panel, with who
// wrote it. (Its strip over a chat is drawn once the Orchestrator marks a task of it doing there - `StoryStrip.test`.)
import { expect, test } from './fixtures'
import { OWN, e2eProject, openFreshConversation, story, todo } from './helpers'

test.use({ viewport: { width: 1440, height: 900 } })

const STAMP = Date.now().toString(36)
const STORY = `Password reset (${STAMP})`
const FIRST = `Send the reset mail (${STAMP})`
const SECOND = `Expire the link (${STAMP})`
const NOTE = 'mail goes by SMTP, not an API'

test.afterEach(async ({ page }) => {
  const pid = await e2eProject(page)
  const left: { id: string; title: string }[] = await (await page.request.get(`/api/projects/${pid}/backlog`)).json()
  for (const task of left.filter(one => one.title.endsWith(`(${STAMP})`)))
    await page.request.delete(`/api/backlog/${task.id}`, { headers: OWN })
  const tree: { stories: { id: string; title: string }[] } = await (
    await page.request.get(`/api/projects/${pid}/stories`)
  ).json()
  for (const story of tree.stories.filter(one => one.title === STORY))
    await page.request.delete(`/api/stories/${story.id}`, { headers: OWN })
})

test("a story's panel shows its notebook, who wrote each note - and no tick to start its tasks", async ({ page }) => {
  await openFreshConversation(page)
  const pid = await e2eProject(page)
  const tree = { stories: [{ title: STORY, notes: [NOTE], tasks: [{ title: FIRST }, { title: SECOND }] }] }
  expect((await page.request.post(`/api/projects/${pid}/backlog/tree`, { headers: OWN, data: tree })).ok()).toBe(true)
  await todo(page)
  const panel = await story(page, STORY)
  await expect(panel.getByRole('region', { name: "The job's notebook" })).toContainText(`${NOTE} · Hive keeper`)
  // (0.1.14: Do in chat went - nothing on To-do starts by itself; the Orchestrator is told which tasks to do.)
  await expect(panel.getByRole('checkbox', { name: `Tick the story ${STORY}` })).toHaveCount(0)
  await expect(page.getByRole('button', { name: /Do in chat/ })).toHaveCount(0)
})
