import type { AppSettings } from '../../api/types'
import { GUIDE } from '../guide'
import { Row, useField } from './part'

/** S5a: the kinds of work KOLONİ checks after a turn wrote them, as Settings names them; S5b's Pages ("ui"); 0.1.7's Config, Scripts and Code style and types. */
export const CHECK_KINDS: [kind: string, label: string][] = [
  ['docs', 'Documents'],
  ['slides', 'Slides'],
  ['diagram', 'Diagrams'],
  ['data', 'Data'],
  ['ui', 'Pages'],
  ['config', 'Config'],
  ['scripts', 'Scripts'],
  ['style', 'Code style and types'],
]
/** ...and beside them 0.1.10's box for A test for the change: no kind of work ("test", as its rows in Checked). */
const BOXES: [kind: string, label: string][] = [...CHECK_KINDS, ['test', 'A test for the change']]
/** 0.1.10 (checked/proof.py OFF_UNLESS_TICKED): off unless ticked - a project that never changed them has them off. */
const OFF_UNLESS_TICKED = ['ui', 'test']
/** None switched: one object, so a field that follows what is saved sees no change in it. */
const NONE: Record<string, boolean> = {}
/** What they check, in sight under the boxes. */
export const CHECK_KINDS_NOTE =
  'Under Test and review, after a turn that wrote such files, KOLONİ checks them without a model: links and headings, whether a diagram parses and is connected, CSV rows and notebook cells, empty slides, JSON, YAML and TOML files that parse (a package.json, pyproject.toml, GitHub workflow or Compose file in its expected shape), shell and PowerShell scripts that parse (read by their own shell, never run), the project’s own ruff, eslint, tsc and mypy where it has them (each asks before it runs unasked, a yes for that line); ticked, a changed page (or the running preview, for a component) in its own browser at 375, 768 and 1280 px for console errors, sideways scrolling and accessibility (alt text, names, contrast). A sure problem goes back as a fix round. Ticked, A test for the change asks the Orchestrator once for a test where code changed and no test did, under Tests only too. Pages and A test for the change are off unless ticked.'

/** Settings › The app › When the work is done › More: Check by kind of work - on unless switched off (a kind left out is on), but Pages and A test for the change, off unless ticked. */
export function useCheckKinds(settings: AppSettings) {
  const saved: Record<string, boolean> = settings.check_kinds ?? NONE
  const [kinds, setKinds] = useField(saved)
  const on = (kind: string, from: Record<string, boolean>) => from[kind] ?? !OFF_UNLESS_TICKED.includes(kind)
  const changed = BOXES.filter(([kind]) => on(kind, kinds) !== on(kind, saved)).map(([kind]) => [kind, on(kind, kinds)])
  const patch = changed.length ? { check_kinds: Object.fromEntries(changed) as Record<string, boolean> } : {}
  // (Set here: a box saved other than a new project has it.)
  const set = BOXES.some(([kind]) => on(kind, saved) !== on(kind, {}))
  const view = (
    <Row
      label="Check by kind of work"
      doc={GUIDE.checked}
      from={changed.length ? 'dirty' : set ? 'here' : 'usual'}
      warn={
        <span id="check-kinds-note" className="choice-note">
          {CHECK_KINDS_NOTE}
        </span>
      }
    >
      {/* (As the branch's way below: the boxes side by side, each label whole, wrapping where they do not fit.) */}
      <fieldset className="choice" aria-label="Check by kind of work" aria-describedby="check-kinds-note">
        {BOXES.map(([kind, label]) => (
          <label key={kind}>
            <input
              type="checkbox"
              checked={on(kind, kinds)}
              onChange={e => setKinds({ ...kinds, [kind]: e.target.checked })}
            />{' '}
            <span>{label}</span>
          </label>
        ))}
      </fieldset>
    </Row>
  )
  return { patch, view, set }
}
