import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { FirstRun, Health } from '../api/types'
import { OPEN_CANVAS } from '../git/scm'
import { type AppStore, useApp } from '../state/store'
import { onPhone } from './phone'

type Chats = Pick<AppStore, 'conversations' | 'conv'>

/** Whether a message of yours was answered, in any chat: a failed one is none. (The list may be read before the open chat's
 *  answer: that chat says it itself.) */
export const answeredOf = ({ conversations, conv }: Chats) =>
  conversations.some(chat => chat.answered) ||
  (conv?.runs.some(run => run.status === 'completed' && !run.unattended) ?? false)

/** What /health says of the provider the open chat's Orchestrator would run on: its role's own, else the chat's or the default. */
export function leadHealth({ roles, health, inUse }: Pick<AppStore, 'roles' | 'health' | 'inUse'>): Health | null {
  const own = roles.find(role => role.builtin && role.name === 'Lead')?.provider_id
  if (!own || own === health?.provider_id) return health
  return inUse?.readings.find(one => one.provider_id === own) ?? null
}

/** Whether that is only the local server KOLONİ put there itself, which says nothing to who set none up. */
export const onlySeeded = (health: Health | null, told: FirstRun | null) =>
  !!told?.only_seeded && told.providers[0]?.id === health?.provider_id

// shortcut: known by the server's words (llm/model_client.py), as `nextStep` knows it.
export const unreachable = (health: Health) => !!health.error?.startsWith('model server unreachable')

/** Why nothing can run on it, in a few words; null: it is ready, or not read yet - before a first answer the first
 *  steps' reading too: /health alone would name a server KOLONİ put there, or one about to be replaced. */
export function missingOf(health: Health | null, told: FirstRun | null, answered: boolean): string | null {
  if (!health || health.state === 'ready' || (!told && !answered)) return null
  if (onlySeeded(health, told)) {
    const out = told?.providers.find(one => one.state === 'signed_out')
    return out ? `${out.name} is not signed in` : 'No AI model yet'
  }
  if (!health.provider_name) return 'No AI model yet'
  const name = health.provider_name
  return {
    not_installed: `${name} is not installed`,
    signed_out: `${name} is not signed in`,
    unknown: `${name}: could not check its sign-in`,
    down: unreachable(health) ? `${name} isn't answering` : `${name} can't be used as it is set`,
  }[health.state]
}

/** Opens the chat's model picker, on the line over its message box (as `/model` does, by its class). */
export const pickModel = () => {
  useApp.getState().showChatTab('Chat', true)
  requestAnimationFrame(() => document.querySelector<HTMLElement>('.model-picker-button')?.click())
}

/** Shows the first steps, from any page: on the canvas, or on a phone over the chat. */
export const showFirstSteps = () => {
  window.dispatchEvent(new Event(OPEN_CANVAS))
  if (onPhone()) useApp.getState().showChatTab('Chat', true)
  // (Their last step is written in the message box: with nothing open, as on the first visit.)
  useApp.setState({ stepsAgain: true, noneOpen: false })
  // (Drawn by the next frame, where they were not shown.)
  requestAnimationFrame(() => {
    const steps = document.querySelector<HTMLElement>('.first-steps')
    steps?.scrollIntoView?.({ block: 'nearest' })
    steps?.focus()
  })
}

/**
 * How the providers stand, until one is ready and a message was answered: read as the page opens, whenever it is looked at
 * again (a sign-in ends in another window) and as a provider changes. After a first answer only while a sign-in may be what
 * is missing, and once where the first steps are asked for: a server that is down is read by /health, which starts nothing.
 * Answers whether the open folder is empty, for the first job's samples.
 */
export function useFirstRun(answered: boolean): boolean {
  const ready = useApp(s => s.ready)
  const unready = useApp(
    s =>
      !answered ||
      s.health?.state === 'signed_out' ||
      s.health?.state === 'unknown' ||
      (s.stepsAgain && s.firstRun === null),
  )
  const providers = useApp(s =>
    s.providers
      .map(one => `${one.id} ${one.updated_at}`)
      .sort()
      .join(),
  )
  useEffect(() => {
    if (!ready || !unready) return
    const look = () => void (document.hidden || useApp.getState().loadFirstRun())
    look()
    document.addEventListener('visibilitychange', look)
    window.addEventListener('focus', look)
    return () => {
      document.removeEventListener('visibilitychange', look)
      window.removeEventListener('focus', look)
    }
  }, [ready, unready, providers])

  const projectId = useApp(s => s.projectId)
  const [empty, setEmpty] = useState(false)
  useEffect(() => {
    setEmpty(false)
    if (!projectId || answered) return
    let current = true
    api.get<{ name: string }[]>(`/projects/${projectId}/files?path=`).then(
      // (Git's own folder, made as it was opened, is no work of the user's.)
      files => current && setEmpty(files.every(one => one.name.startsWith('.'))),
      () => {},
    )
    return () => {
      current = false
    }
  }, [projectId, answered])
  return empty
}
