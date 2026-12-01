import { api, ApiError } from '../api/client'
import type { BacklogDone, BacklogTask } from '../api/types'
import { postShown } from '../state/firstChat'
import { useApp } from '../state/store'

/** 0.1.8, To-do in a chat: what the To-do page and the chat's cards and queue ask the server for. Each throws ApiError. */
const projectPath = () => '/projects/' + useApp.getState().projectId

/** Do in chat: the ticked tasks wait in this chat's queue (null: a new chat's), which opens. Its id. Into the open chat
 *  with the level the page has for it (`postShown`); a new chat is made at Ask. */
export async function doInChat(taskIds: string[], conversationId: string | null): Promise<string> {
  const body = { task_ids: taskIds, conversation_id: conversationId }
  const done = await postShown<BacklogDone>(projectPath() + '/backlog/do-in-chat', body, conversationId ?? undefined)
  await Promise.all([useApp.getState().loadBacklog(), useApp.getState().loadConversations()])
  await useApp.getState().openConversation(done.conversation_id)
  return done.conversation_id
}

/** The chat's queue's Remove: the task back on To-do. */
export async function unqueueTask(taskId: string) {
  await api.delete('/backlog/' + taskId + '/queue')
  await useApp.getState().loadBacklog()
}

/** Fix it, on a stuck task's card: one more fix round in its chat (`cid`), with the level its box shows. */
export async function fixTask(taskId: string, cid: string) {
  await postShown('/backlog/' + taskId + '/fix', {}, cid)
  await useApp.getState().loadBacklog()
}

/** Story done?'s Add a task: a task of the story, queued in this chat. Where the server refuses to queue it (4xx, said
 *  before it writes anything: a 409 for a chat above the level shown, the budget), the task made for it is deleted
 *  again: nothing is left behind, and a retry makes one task. */
export async function addToStory(storyId: string, title: string, conversationId: string) {
  const task = await api.post<BacklogTask>(projectPath() + '/backlog', { title, story_id: storyId })
  const body = { task_ids: [task.id], conversation_id: conversationId }
  await postShown(projectPath() + '/backlog/do-in-chat', body, conversationId).catch(async (err: unknown) => {
    // shortcut: where this delete fails too (the server gone meanwhile) the task stays on To-do; rare, said by `err`.
    if (err instanceof ApiError && err.status < 500) await api.delete('/backlog/' + task.id).catch(() => {})
    throw err
  })
  await useApp.getState().loadBacklog()
}
