import type { BacklogTask, Story } from '../api/types'
import { inOrder } from '../backlog/tree'

/** What the strip over a chat says of the story at work in it (0.1.8). */
export interface Strip {
  story: Story
  /** The place of its task at work among the story's tasks, from 1, and how many they are. */
  at: number
  of: number
}

/**
 * The story a chat works through, for the strip over it: that of the To-do task at work in the chat, with that task's
 * place among its story's tasks (in the To-do list's order,
 * proposals left out). null while no task of a story is at work in it.
 */
export function stripOf(backlog: BacklogTask[], stories: Story[], cid: string): Strip | null {
  const here = backlog.filter(task => task.conversation_id === cid && task.story_id)
  const current = here.find(task => task.status === 'doing')
  const story = current && stories.find(one => one.id === current.story_id && one.state !== 'done')
  if (!current || !story) return null
  const tasks = inOrder(backlog.filter(task => task.story_id === story.id && task.status !== 'proposed'))
  return { story, at: tasks.indexOf(current) + 1, of: tasks.length }
}
