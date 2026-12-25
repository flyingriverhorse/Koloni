import {
  Brain,
  ChatsCircle,
  CheckSquare,
  Cpu,
  GearSix,
  Graph,
  Moon,
  Plugs,
  Robot,
  Sun,
  Table,
} from '@phosphor-icons/react'
import type { Ref } from 'react'
import type { Theme } from '../theme/theme'

// (0.1.10: To-do is a tab of Work, with Agents' work - no page of its own.)
export type View =
  'canvas' | 'conversations' | 'ready' | 'agents' | 'models' | 'tools' | 'memory' | 'knowledge' | 'usage'

interface Props {
  /** The page shown; null while none of these is (Settings is). */
  view: View | null
  onView: (view: View) => void
  theme: Theme
  onToggleTheme: () => void
  /** How many things stop you: what the Work page shows first. */
  waiting: number
  /** How many proposed facts and suggested preferences wait on the Memory page. */
  memoryWaiting?: number
  /** Settings (tek-ev): its own page, opened and closed by ⚙; the focus comes back to it. */
  settingsOpen?: boolean
  onSettings?: () => void
  gear?: Ref<HTMLButtonElement>
}

/** How many wait on a button's page; nothing for none. */
function Badge({ id, n }: { id: string; n: number }) {
  if (n === 0) return null
  return (
    <>
      <span className="tag tag-warn rail-badge" aria-hidden="true">
        {n}
      </span>
      <span id={id} className="visually-hidden">{`${n} waiting`}</span>
    </>
  )
}

/** Each button says its name under its icon (slice 66), a word of its aria-label (WCAG 2.5.3); assistive tech reads the aria-label. */
export function Rail(props: Props) {
  const {
    view,
    onView,
    theme,
    onToggleTheme,
    waiting,
    memoryWaiting = 0,
    settingsOpen = false,
    onSettings,
    gear,
  } = props
  return (
    <nav className="rail" aria-label="Main">
      <div className="rail-mark" title="KOLONİ">
        {/* The 3D bee (scripts/brand/bee.py); the tab's favicon stays flat. */}
        <img src="/brand/koloni-3d-96.png" width={28} height={28} alt="" aria-hidden="true" />
      </div>
      <button
        className="icon-btn"
        aria-pressed={view === 'canvas'}
        aria-label="Canvas"
        onClick={() => onView('canvas')}
      >
        <Graph size={19} />
        <span className="rail-label" aria-hidden="true">
          Canvas
        </span>
      </button>
      <button
        className="icon-btn"
        aria-pressed={view === 'conversations'}
        aria-label="Chats"
        onClick={() => onView('conversations')}
      >
        <ChatsCircle size={19} />
        <span className="rail-label" aria-hidden="true">
          Chats
        </span>
      </button>
      {/* 0.1.10: Work - Agents' work and To-do, its two tabs; it opens on the one shown last. */}
      <button
        className="icon-btn"
        aria-pressed={view === 'ready'}
        aria-label="Work"
        aria-describedby={waiting > 0 ? 'rail-waiting' : undefined}
        onClick={() => onView('ready')}
      >
        <CheckSquare size={19} />
        <span className="rail-label" aria-hidden="true">
          Work
        </span>
        {/* What waits for your word, anywhere (tek-ev §1): the one place that counts it on every page. */}
        <Badge id="rail-waiting" n={waiting} />
      </button>
      <button
        className="icon-btn"
        aria-pressed={view === 'agents'}
        aria-label="Agents"
        onClick={() => onView('agents')}
      >
        <Robot size={19} />
        <span className="rail-label" aria-hidden="true">
          Agents
        </span>
      </button>
      <button
        className="icon-btn"
        aria-pressed={view === 'models'}
        aria-label="Models"
        onClick={() => onView('models')}
      >
        <Cpu size={19} />
        <span className="rail-label" aria-hidden="true">
          Models
        </span>
      </button>
      <button className="icon-btn" aria-pressed={view === 'tools'} aria-label="Tools" onClick={() => onView('tools')}>
        <Plugs size={19} />
        <span className="rail-label" aria-hidden="true">
          Tools
        </span>
      </button>
      {/* 0.1.10: Memory and its sources (once Knowledge) are one page, one button. */}
      <button
        className="icon-btn"
        aria-pressed={view === 'memory' || view === 'knowledge'}
        aria-label="Memory"
        aria-describedby={memoryWaiting > 0 ? 'rail-memory' : undefined}
        onClick={() => onView('memory')}
      >
        <Brain size={19} />
        <span className="rail-label" aria-hidden="true">
          Memory
        </span>
        <Badge id="rail-memory" n={memoryWaiting} />
      </button>
      <button className="icon-btn" aria-pressed={view === 'usage'} aria-label="Usage" onClick={() => onView('usage')}>
        <Table size={19} />
        <span className="rail-label" aria-hidden="true">
          Usage
        </span>
      </button>
      <div className="rail-spacer" />
      <button ref={gear} className="icon-btn" aria-pressed={settingsOpen} aria-label="Settings" onClick={onSettings}>
        <GearSix size={19} />
        <span className="rail-label" aria-hidden="true">
          Settings
        </span>
      </button>
      <button
        className="icon-btn"
        aria-label={theme === 'dark' ? 'Theme: switch to light' : 'Theme: switch to dark'}
        onClick={onToggleTheme}
      >
        {theme === 'dark' ? <Sun size={19} /> : <Moon size={19} />}
        <span className="rail-label" aria-hidden="true">
          Theme
        </span>
      </button>
    </nav>
  )
}
