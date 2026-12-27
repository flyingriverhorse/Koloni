import { useState } from 'react'
import { keep, stored } from '../views/TwoPane'

const SPLIT_KEY = 'koloni-diff-split'
/**
 * Narrower than this, a diff is one column whatever was chosen: on a 1280-1366 px screen the Workspace as it opens
 * is wider (577-620 px) once its files are hidden.
 */
export const SIDE_BY_SIDE = 560

/** Whether a diff stands side by side, as this browser last chose it - in the Workspace and in Source control alike. */
export function useSplit(): [boolean, () => void] {
  const [split, setSplit] = useState(() => stored(SPLIT_KEY, true, read => typeof read === 'boolean'))
  return [
    split,
    () => {
      setSplit(!split)
      keep(SPLIT_KEY, !split)
    },
  ]
}
