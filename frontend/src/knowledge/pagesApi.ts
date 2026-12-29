import { api } from '../api/client'
import type { KnowledgePageOut, KnowledgePageText } from '../api/types'

/** The pages a source's last learning read, each with its title (those with these words, where some are given), and the text kept of one. */
export const pagesOf = (projectId: string) => ({
  onPages: (id: string, find: string) =>
    api.get<KnowledgePageOut[]>(`/knowledge/${id}/pages?project_id=${projectId}&find=${encodeURIComponent(find)}`),
  onPage: (id: string, at: number) =>
    api.get<KnowledgePageText>(`/knowledge/${id}/pages/${at}?project_id=${projectId}`),
})
