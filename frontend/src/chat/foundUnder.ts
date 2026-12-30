import { type FoundRow, foundFor } from '../agents/foundLooks'
import type { Run } from '../api/types'
import { drawn } from '../canvas/planMap'
import { answersOf } from '../canvas/turns'
import type { ConvState } from '../state/applyEvent'
import { stepLists } from './stepList'

/** What the chat lists under an answer, the last of its request: what was found, unless the map of its steps has that list at
 *  its foot, where it says when all is done (planMap.ts). */
export function foundUnder(state: ConvState, run: Run): FoundRow[] {
  const answers = answersOf(state, run)
  if (answers.at(-1)?.id !== run.id) return []
  const onMap = [...stepLists(state).lists.values()].some(
    list => list.runIds.includes(run.id) && list.points.length > 0 && drawn(state, list),
  )
  return onMap ? [] : foundFor(state, answers)
}
