import { useApp } from '../state/store'
import { CANVAS, MAP } from './tabs'

/** The user goes to a tab in the row themselves (`Middle.stays`). */
export function goTo(at: string) {
  useApp.getState().showTab(at)
  if (at !== CANVAS && at !== MAP) return
  useApp.setState(({ conv, middles, projectId }) => {
    const project = projectId ?? ''
    return { middles: { ...middles, [project]: { ...middles[project], stays: conv?.runs.at(-1)?.id } } }
  })
}
