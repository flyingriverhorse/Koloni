import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { BacklogTask, Story } from '../api/types'
import { storyDivider, storyDone, todoLabel } from './todo'
import { DoneCard, StoryDoneCard } from './TodoCards'

const task = (over: Partial<BacklogTask>): BacklogTask => ({
  id: over.title ?? 't',
  title: 't',
  detail: null,
  criteria: null,
  priority: 'normal',
  status: 'todo',
  position: 0,
  conversation_id: null,
  created_by: 'user',
  pending: null,
  assessment: null,
  not_in: false,
  after: [],
  waiting: false,
  kind: 'task',
  created_at: '2026-11-24T10:00:00Z',
  ...over,
})

const story = (over: Partial<Story> = {}): Story => ({
  id: 's',
  goal_id: null,
  title: 'İki adımlı giriş',
  position: 0,
  state: 'running',
  notes: [],
  created_by: 'user',
  closed_at: null,
  ...over,
})

const t1 = task({ title: 'Kod üret', story_id: 's', position: 0 })
const t2 = task({ title: 'Ayarlarda aç / kapat', story_id: 's', position: 1 })
const lone = task({ title: 'Footer', kind: 'bug', position: 2 })
const proposal = task({ title: 'an agent’s', story_id: 's', status: 'proposed', position: 3 })
const backlog = [t1, t2, lone, proposal]

test('a task is labelled by its place in its story, a lone one by its kind', () => {
  expect(todoLabel(t2, backlog)).toBe('From To-do · task 2 / 2')
  expect(todoLabel(t1, backlog)).toBe('From To-do · task 1 / 2')
  expect(todoLabel(lone, backlog)).toBe('From To-do · bug')
  expect(storyDivider(story())).toBe('Topic · Story · İki adımlı giriş · 📓 notes')
})

test('Story done? only once every task of it is done', () => {
  expect(
    storyDone(story(), [
      { ...t1, status: 'done' },
      { ...t2, status: 'review' },
    ]),
  ).toBe(false)
  expect(storyDone(story(), [{ ...t1, status: 'done' }, { ...t2, status: 'done' }, proposal])).toBe(true)
  expect(storyDone(story({ closed_at: '2026-11-24T11:00:00Z' }), [{ ...t1, status: 'done' }])).toBe(false)
})

test('Done? says the Scout’s view and takes the user’s word', async () => {
  const onChange = vi.fn(async () => {})
  render(<DoneCard task={{ ...t1, status: 'review', assessment: 'The test passes.' }} onChange={onChange} />)
  expect(screen.getByText('Done? — “Kod üret”')).toBeInTheDocument()
  expect(screen.getByText('The test passes.')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Yes, done' }))
  expect(onChange).toHaveBeenLastCalledWith('Kod üret', { status: 'done' })
  await userEvent.click(screen.getByRole('button', { name: 'Not yet' }))
  expect(onChange).toHaveBeenLastCalledWith('Kod üret', { status: 'todo' })
})

test('Story done? closes the story', async () => {
  const onClose = vi.fn(async () => {})
  render(<StoryDoneCard story={story()} onClose={onClose} />)
  await userEvent.click(screen.getByRole('button', { name: 'Close the story' }))
  expect(onClose).toHaveBeenCalledWith('s')
  expect(screen.queryByRole('button', { name: 'Add a task' })).toBeNull()
})
