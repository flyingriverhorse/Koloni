import { api } from '../api/client'
import type { ModelLately, ModelsKnown, ModelsWeb } from '../api/types'

/** What every cell of the Models page shows with nobody asked. Throws ApiError, as all of these do. */
export const modelsKnown = () => api.get<ModelsKnown>('/models/known')

/** A model's last jobs, each with why it was picked. */
export const modelLately = (providerId: string, model: string) =>
  api.get<ModelLately>(`/providers/${providerId}/lately?model=${encodeURIComponent(model)}`)

/** What the web says of the models (`models.md`), and Research my models: only on the user's click. */
export const modelsWeb = {
  read: () => api.get<ModelsWeb>('/models/web'),
  /** `rest`: only the models the last one left as it stopped. */
  research: (rest: boolean) => api.post<ModelsWeb>(`/models/web/research?rest=${rest}`),
  stop: () => api.post<ModelsWeb>('/models/web/stop'),
  /** The file as it was before the last research. */
  undo: () => api.post<ModelsWeb>('/models/web/undo'),
  file: async () => (await api.get<{ text: string }>('/models/web/file')).text,
  /** `was`: the text that was opened; one changed since is not written over (409). */
  saveFile: async (text: string, was: string) =>
    (await api.put<{ text: string }>('/models/web/file', { text, was })).text,
}
export type ModelsWebCalls = typeof modelsWeb
