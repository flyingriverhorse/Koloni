import { api } from '../api/client'
import type { KnowledgeItem } from '../api/types'
import { useApp } from '../state/store'

/** Some sources read again as they are learned: every one where none is named, once one of them has ended, or could not be
 *  read. */
export async function readLearning(knowledgeIds: string[]) {
  const { projectId, loadKnowledge } = useApp.getState()
  const read = await Promise.all(
    knowledgeIds.map(id => api.get<KnowledgeItem>(`/knowledge/${id}?project_id=${projectId}`)),
  ).catch(() => null)
  if (!read?.length || !read.every(one => one.state.learning)) return loadKnowledge()
  const { projectId: now, knowledge } = useApp.getState()
  // (A reading of the folder left that answers late is not this one's.)
  if (now !== projectId || !knowledge) return
  const anew = (one: KnowledgeItem) => read.find(({ id }) => id === one.id) ?? one
  useApp.setState({ knowledge: knowledge.map(anew), knowledgeError: null })
}

/** Learned no more: whether it was still learning. Throws ApiError with the server's reason where it goes on. */
export async function stopLearning(knowledgeId: string): Promise<boolean> {
  const { projectId, loadKnowledge } = useApp.getState()
  const refused = await api.post(`/knowledge/${knowledgeId}/stop?project_id=${projectId}`).then(
    () => null,
    (err: unknown) => ({ err }),
  )
  await loadKnowledge()
  const now = useApp.getState().knowledge?.find(({ id }) => id === knowledgeId)
  if (refused && now?.state.learning !== false) throw refused.err
  return !refused
}
