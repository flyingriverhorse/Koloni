import { CheckCircle, Circle, CircleNotch, MinusCircle, WarningCircle } from '@phosphor-icons/react'
import type { FoundLook } from './foundWords'

const MARKS = {
  open: [WarningCircle, 'To be mended'],
  mending: [CircleNotch, 'Being mended'],
  done: [CheckCircle, 'Dealt with'],
  left: [MinusCircle, 'Left on purpose'],
  quiet: [Circle, 'Noted'],
} as const

/** How what was found stands, at a glance: the same mark wherever findings are (`foundState`). */
export function FoundMark({ look, size = 13 }: { look: FoundLook; size?: number }) {
  const [Icon, name] = MARKS[look]
  return (
    <span className={`found-mark found-is-${look}`} role="img" aria-label={name} title={name}>
      <Icon
        size={size}
        weight={look === 'quiet' ? 'regular' : look === 'mending' ? 'bold' : 'fill'}
        className={look === 'mending' ? 'spin' : undefined}
        aria-hidden
      />
    </span>
  )
}
