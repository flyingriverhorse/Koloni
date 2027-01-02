import { create } from 'zustand'
import { useShallow } from 'zustand/react/shallow'
import { api, errorText } from '../../api/client'
import type {
  AdvisorOut,
  AnswerLanguage,
  AppSettings,
  Budget,
  JudgeOut,
  KnowledgeLearner,
  Provider,
} from '../../api/types'
import { useSettings } from '../../state/settings'
import { useApp } from '../../state/store'
import { useVoice } from '../../voice/voice'

/** The app's settings kept by endpoints of their own, each as its endpoint answers it. */
export interface Own {
  '/answer-in': AnswerLanguage
  '/keep-awake': { keep_awake: boolean; can: boolean }
  '/compaction': { compact_at: number }
  '/advisor': AdvisorOut
  '/advisor/asks': { asks_most: number | null }
  '/preferences/from-words': { mode: 'add' | 'ask' }
  '/judge': JudgeOut
  '/unattended': { stuck_minutes: number; turn_hours: number | null }
  '/knowledge-limits': { max_files: number; max_mb: number }
  /** What a source added now learns with, where none is chosen for it. */
  '/knowledge-learner': KnowledgeLearner
}
export type OwnPath = keyof Own

interface OwnState {
  /** What each last said; one not read yet is not here. */
  read: Partial<Own>
  /** Why one could not be read. */
  failed: Partial<Record<OwnPath, string>>
}
export const useOwn = create<OwnState>()(() => ({ read: {}, failed: {} }))

// Grows as each is written, and again once the answer is here: a read that began before says nothing any more.
const writes: Partial<Record<OwnPath, number>> = {}
const wrote = (path: OwnPath) => (writes[path] = (writes[path] ?? 0) + 1)

const take = <P extends OwnPath>(path: P, answer: Own[P]) =>
  useOwn.setState(s => ({ read: { ...s.read, [path]: answer }, failed: { ...s.failed, [path]: undefined } }))

/** Reads one again; throws where it cannot. */
export async function askOwn<P extends OwnPath>(path: P): Promise<void> {
  const seen = writes[path]
  const answer = await api.get<Own[P]>(path)
  if (seen !== writes[path]) return askOwn(path)
  take(path, answer)
}

/** Reads one; why it could not is kept, for its rows to say. */
export const readOwn = (path: OwnPath) =>
  askOwn(path).catch((err: unknown) => useOwn.setState(s => ({ failed: { ...s.failed, [path]: errorText(err) } })))

export async function putOwn<P extends OwnPath>(path: P, body: object): Promise<void> {
  wrote(path)
  try {
    take(path, await api.put<Own[P]>(path, body))
  } finally {
    wrote(path)
  }
}

/** Everything the settings are read from, as it stands. */
export interface Now {
  /** null until read. */
  settings: AppSettings | null
  own: Partial<Own>
  voice: ReturnType<typeof useVoice.getState>
  providers: Provider[]
}

export const nowOf = (): Now => ({
  settings: useSettings.getState().settings,
  own: useOwn.getState().read,
  voice: useVoice.getState(),
  providers: useApp.getState().providers,
})

/** The same, followed as it changes - but what is being read aloud, which changes at every key. */
export function useNow(): Now {
  const settings = useSettings(s => s.settings)
  const own = useOwn(s => s.read)
  const providers = useApp(s => s.providers)
  useVoice(useShallow(s => [s.mode, s.voice, s.rate, s.mic, s.interrupt, s.pause, s.style, s.models, s.autoRead]))
  return { settings, own, providers, voice: useVoice.getState() }
}

/** What only the page knows: whether this system shows a desktop notification, and this month's spend. */
export interface Around {
  desktop: boolean
  spend: Budget | null
}
