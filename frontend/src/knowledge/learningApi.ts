import { api } from '../api/client'
import type { KnowledgeItem } from '../api/types'
import { useApp } from '../state/store'

/** Some sources read again as they are learned: every one once one of them has ended, or could not be read. */
export async function readLearning(knowledgeIds: string[]) {
  const { projectId, loadKnowledge } = useApp.getState()
  const read = await Promise.all(
    knowledgeIds.map(id => api.get<KnowledgeItem>(`/knowledge/${id}?project_id=${projectId}`)),
  ).catch(() => null)
  if (!read?.every(one => one.state.learning)) return loadKnowledge()
  const { projectId: now, knowledge } = useApp.getState()
  // (A reading of the folder left that answers late is not this one's.)
  if (now !== projectId || !knowledge) return
  const anew = (one: KnowledgeItem) => read.find(({ id }) => id === one.id) ?? one
  useApp.setState({ knowledge: knowledge.map(anew), knowledgeError: null })
}

/** Learned no more; throws ApiError with the server's reason. */
export async function stopLearning(knowledgeId: string) {
  const { projectId, loadKnowledge } = useApp.getState()
  await api.post(`/knowledge/${knowledgeId}/stop?project_id=${projectId}`)
  await loadKnowledge()
}
