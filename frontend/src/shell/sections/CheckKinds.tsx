import { useState } from 'react'
import type { AppSettings } from '../../api/types'
import { GUIDE } from '../guide'
import { Row } from './part'

/** S5a: the kinds of work KOLONİ checks after a turn wrote them, as Settings names them; S5b's Pages ("ui"); 0.1.7's Config, Scripts and Code style and types (0.1.14: Slides, Diagrams and Data gone - such files are said not checked, with the documents). */
export const CHECK_KINDS: [kind: string, label: string][] = [
  ['docs', 'Documents'],
  ['ui', 'Pages'],
  ['config', 'Config'],
  ['scripts', 'Scripts'],
  ['style', 'Code style and types'],
]
/** ...and beside them 0.1.10's box for A test for the change: no kind of work ("test", as its rows in Checked). */
const BOXES: [kind: string, label: string][] = [...CHECK_KINDS, ['test', 'A test for the change']]
/** 0.1.10 (checked/proof.py OFF_UNLESS_TICKED): off unless ticked - a project that never changed them has them off. */
const OFF_UNLESS_TICKED = ['ui', 'test']
/** None switched. */
const NONE: Record<string, boolean> = {}
/** What they check, in sight under the boxes. */
export const CHECK_KINDS_NOTE =
  'Under Test and review, after a turn that wrote such files, KOLONİ checks them without a model: links and headings (a Word file, a deck, a diagram or a data file is said not checked), JSON, YAML and TOML files that parse (a package.json, pyproject.toml, GitHub workflow or Compose file in its expected shape), shell and PowerShell scripts that parse (read by their own shell, never run), the project’s own ruff, eslint, tsc and mypy where it has them (each asks before it runs unasked, a yes for that line); ticked, a changed page (or the running preview, for a component) in its own browser at 375, 768 and 1280 px for console errors, sideways scrolling and accessibility (alt text, names, contrast). A sure problem goes back as a fix round. Ticked, A test for the change asks the Orchestrator once for a test where code changed and no test did, under Tests only too. Pages and A test for the change are off unless ticked.'

/** Each box as a set of kinds has it: on unless switched off (a kind left out is on), but Pages and A test for the
 *  change, off unless ticked. */
const on = (kind: string, from: Record<string, boolean>) => from[kind] ?? !OFF_UNLESS_TICKED.includes(kind)

/**
 * Settings › When the work is done › More: Check by kind of work. Each box follows what is saved until it is ticked
 * here, box by box (`part.useField` follows a field whole: a box changed elsewhere would be sent back old while
 * another is not saved); a box ticked back as it is saved follows again. What its Save sends: the boxes ticked here.
 */
export function useCheckKinds(settings: AppSettings) {
  const saved: Record<string, boolean> = settings.check_kinds ?? NONE
  const [typed, setTyped] = useState({ base: saved, boxes: NONE })
  let boxes = typed.boxes
  if (typed.base !== saved) {
    // (Saved elsewhere, or by this Save: a box typed as it now is saved follows it again.)
    boxes = Object.fromEntries(Object.entries(boxes).filter(([kind, value]) => value !== on(kind, saved)))
    setTyped({ base: saved, boxes })
  }
  const tick = (kind: string, value: boolean) => {
    const rest = Object.fromEntries(Object.entries(boxes).filter(([one]) => one !== kind))
    setTyped({ base: saved, boxes: value === on(kind, saved) ? rest : { ...rest, [kind]: value } })
  }
  const changed = Object.keys(boxes).length > 0
  const patch = changed ? { check_kinds: boxes } : {}
  // (Yours: a box saved other than a new KOLONİ has it.)
  const set = BOXES.some(([kind]) => on(kind, saved) !== on(kind, {}))
  const view = (
    <Row
      label="Check by kind of work"
      doc={GUIDE.checked}
      from={changed ? 'dirty' : set ? 'here' : 'usual'}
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
              checked={boxes[kind] ?? on(kind, saved)}
              onChange={e => tick(kind, e.target.checked)}
            />{' '}
            <span>{label}</span>
          </label>
        ))}
      </fieldset>
    </Row>
  )
  return { patch, view, set }
}
