import { CaretDown, DotsThree, Plus } from '@phosphor-icons/react'
import { type CSSProperties, type DragEvent, type RefObject, useEffect, useRef, useState } from 'react'
import type { Category, Colour, Provider, Role, RoleModel, RolesActivity } from '../api/types'
import { fold } from '../shell/fold'
import {
  BUILT_IN_CATEGORIES,
  type CategoryGroup,
  COLOURS,
  colourVar,
  draggedRole,
  FROM_LIBRARY,
  groupsOf,
  NEW_ROLE,
  openerId,
  OUR_CATEGORIES,
} from './chart'
import { modelLine } from './modelLine'
import { CELL_HIGH, CELL_SLOPE, places, useWidth } from './places'
import { Hex, RoleFace, SIDE_ICONS } from './RoleFace'
import { canWords, type Here, SIDES, sideOf } from './sides'

/** What changes the roles' categories (the store's methods, by their names). Each throws ApiError. */
export interface CategoryActions {
  /** Answers the new category's key. */
  addCategory: (name: string, colour: Colour) => Promise<string>
  changeCategory: (key: string, change: { name?: string; colour?: Colour }) => Promise<void>
  orderCategories: (order: string[]) => Promise<void>
  deleteCategory: (key: string) => Promise<void>
}

/** A category's name and colour, typed in place: Enter saves, Esc puts it away. */
export function CategoryForm({
  name = '',
  colour = 'rose',
  button,
  onSave,
  onCancel,
}: {
  name?: string
  colour?: Colour
  button: string
  onSave: (name: string, colour: Colour) => void
  onCancel: () => void
}) {
  const [text, setText] = useState(name)
  const [picked, pick] = useState<Colour>(colour)
  return (
    <form
      className="cat-form"
      onSubmit={e => {
        e.preventDefault()
        onSave(text.trim(), picked)
      }}
      onKeyDown={e => {
        if (e.key !== 'Escape') return
        // Its own: the panel around it is not closed by it.
        e.stopPropagation()
        onCancel()
      }}
    >
      <input
        className="input"
        aria-label="Category’s name"
        maxLength={40}
        autoFocus
        value={text}
        onChange={e => setText(e.target.value)}
      />
      <span role="radiogroup" aria-label="Category’s colour" className="cat-swatches">
        {COLOURS.map(one => (
          <input
            key={one}
            type="radio"
            name="category-colour"
            className="cat-swatch"
            aria-label={one}
            checked={picked === one}
            style={{ '--c': colourVar(one) } as CSSProperties}
            onChange={() => pick(one)}
          />
        ))}
      </span>
      <button type="submit" className="btn btn-small" disabled={!text.trim()}>
        {button}
      </button>
      <button type="button" className="btn btn-small" onClick={onCancel}>
        Cancel
      </button>
    </form>
  )
}

/** A category's name, which folds it. */
const foldId = (key: string) => `category-${key}`

/** A category's Delete, as its menu says it: one that still has roles says to move them first. */
const deleteTitle = (roles: number) =>
  roles ? `Delete: move its ${roles === 1 ? 'role' : `${roles} roles`} first` : 'Delete'

interface Props {
  /** Every role the frames show: not the Lead. */
  roles: Role[]
  categories: Category[]
  providers: Provider[]
  here: Here
  /** What each role's agents would run on now, by role name; undefined where not read. */
  runs?: Record<string, RoleModel>
  activity: RolesActivity | null
  selected: string | null
  onOpen: (roleId: string) => void
  onSwitch: (role: Role, on: boolean) => void
  /** A role dropped on a category's frame: put in it. */
  onKind: (role: Role, key: string) => void
  /** A new role, in this category. */
  onNew: (kind: string) => void
  actions?: CategoryActions
  act: (work: Promise<void> | undefined) => void
}

type CellProps = Pick<Props, 'providers' | 'here' | 'activity' | 'onOpen' | 'onSwitch'> & {
  role: Role
  runs?: RoleModel
  chosen: boolean
  style: CSSProperties
  wide: number
}

/** A role's cell: all of it opens the role, but its switch, which only switches. */
function Cell({ role, runs, chosen, providers, here, activity, onOpen, onSwitch, style, wide }: CellProps) {
  const line = modelLine(role, providers, runs, activity)
  const lit = SIDES.map((_, at) => sideOf(at, role.tools, here).lit)
  const said = [
    `${role.name}, ${role.enabled ? 'on' : 'off'}.`,
    role.description,
    `Can ${canWords(role.tools, here)}.`,
    line.text && `${line.text}.`,
  ]
  return (
    <div
      className={`ag-cell${role.enabled ? '' : ' ag-cell-off'}${line.how === 'now' ? ' ag-cell-now' : ''}${chosen ? ' ag-cell-chosen' : ''}`}
      style={style}
      draggable
      onDragStart={e => e.dataTransfer.setData('text/plain', `${FROM_LIBRARY} ${role.id}`)}
    >
      <Hex className="ag-hex" w={wide} h={CELL_HIGH} slope={CELL_SLOPE} rim={3.5} gap={9} lit={lit} />
      <button
        id={openerId(role.id)}
        type="button"
        className="ag-cell-open"
        aria-label={said.filter(Boolean).join(' ')}
        aria-current={chosen || undefined}
        title={role.description}
        onClick={() => onOpen(role.id)}
      />
      <RoleFace role={role} />
      <b>{role.name}</b>
      <span className="ag-cell-what">{role.description}</span>
      <span className={`ag-cell-model${line.how ? ` ag-cell-model-${line.how}` : ''}`}>{line.text}</span>
      <span className="ag-cell-foot">
        {SIDE_ICONS.map((Mark, at) => Mark && lit[at] !== 'none' && <Mark key={SIDES[at].key} size={14} aria-hidden />)}
        <input
          type="checkbox"
          role="switch"
          className="model-agents"
          aria-label={`${role.name} on`}
          checked={role.enabled}
          onChange={e => onSwitch(role, e.target.checked)}
        />
      </span>
    </div>
  )
}

/** A frame's cells, each at its place; the frame's own width says how many go in a row. */
function Comb({
  roles,
  selected,
  runs,
  ...rest
}: Pick<Props, 'roles' | 'selected' | 'runs' | 'providers' | 'here' | 'activity' | 'onOpen' | 'onSwitch'>) {
  const box = useRef<HTMLDivElement>(null)
  const { cells, wide, high } = places(roles.length, useWidth(box))
  return (
    <div ref={box} className="ag-comb" style={{ height: high }}>
      {roles.map((role, at) => (
        <Cell
          key={role.id}
          role={role}
          runs={runs?.[role.name]}
          chosen={selected === role.id}
          wide={wide}
          style={{ ...cells[at], width: wide, height: CELL_HIGH }}
          {...rest}
        />
      ))}
    </div>
  )
}

type MenuItem = [title: string, disabled: boolean, run: () => void]

/** A category's bar: its name (which folds it), how many roles, a new role in it, and its menu. */
function FrameBar({
  group,
  every,
  folded,
  menu,
  menuOpen,
  onFold,
  onMenu,
  onNew,
}: {
  group: CategoryGroup
  every: Role[]
  folded: boolean
  menu: MenuItem[]
  menuOpen: boolean
  onFold: () => void
  onMenu: (open: boolean) => void
  onNew: () => void
}) {
  const off = every.filter(role => !role.enabled).length
  const more = useRef<HTMLButtonElement>(null)
  return (
    <>
      <h3>
        <button id={foldId(group.key)} type="button" className="ag-fold" aria-expanded={!folded} onClick={onFold}>
          <CaretDown size={14} aria-hidden="true" />
          <span className="cell ag-dot" aria-hidden="true" />
          {group.name}
        </button>
      </h3>
      <small>
        {every.length} role{every.length === 1 ? '' : 's'}
        {off > 0 && `, ${off} off`}
        {/* What its key does beyond a label: app/agent.py tells a check role the findings' format. */}
        {group.key === 'check' && '. Roles here report findings'}
      </small>
      {group.listed && (
        <>
          <button
            type="button"
            className="ag-bar-btn"
            aria-label={`New role in ${group.name}`}
            title={`New role in ${group.name}`}
            onClick={onNew}
          >
            <Plus size={14} aria-hidden="true" />
          </button>
          <button
            ref={more}
            type="button"
            className="ag-bar-btn"
            aria-label={`${group.name}: more`}
            aria-expanded={menuOpen}
            onClick={() => onMenu(!menuOpen)}
          >
            <DotsThree size={16} aria-hidden="true" />
          </button>
        </>
      )}
      {menuOpen && (
        <div
          className="cat-menu ag-menu"
          role="group"
          aria-label={`${group.name}'s menu`}
          onKeyDown={e => {
            if (e.key !== 'Escape') return
            e.stopPropagation()
            onMenu(false)
            more.current?.focus()
          }}
        >
          {menu.map(([title, disabled, run]) => (
            <button
              key={title}
              type="button"
              className="cat-menu-item"
              disabled={disabled}
              onClick={() => {
                // (The item pressed goes with the menu.)
                more.current?.focus()
                onMenu(false)
                run()
              }}
            >
              {title}
            </button>
          ))}
        </div>
      )}
    </>
  )
}

/** Which roles are shown: by name or words, those that are off, and those that can do a thing (a side's place). */
interface Looking {
  words: string
  off: boolean
  can: number | null
}
const ALL: Looking = { words: '', off: false, can: null }

/** The small cell on a "Who can" button, that side lit. */
const Mini = ({ side }: { side: number }) => (
  <Hex
    className="ag-mini"
    w={20}
    h={22}
    slope={5.5}
    rim={2}
    gap={4}
    lit={SIDES.map((_, at) => (at === side ? 'on' : 'none'))}
  />
)

const canDo = (role: Role, side: number, here: Here) => sideOf(side, role.tools, here).lit !== 'none'

function Find({
  roles,
  here,
  looking,
  onLook,
  search,
}: {
  roles: Role[]
  here: Here
  looking: Looking
  onLook: (change: Partial<Looking>) => void
  search: RefObject<HTMLInputElement | null>
}) {
  return (
    <div className="ag-find">
      <input
        ref={search}
        type="search"
        className="input"
        placeholder="Find a role"
        aria-label="Find a role"
        value={looking.words}
        onChange={e => onLook({ words: e.target.value })}
      />
      <div role="group" aria-label="Show">
        <button type="button" className="ag-pill" aria-pressed={!looking.off} onClick={() => onLook({ off: false })}>
          All <small>{roles.length}</small>
        </button>
        <button type="button" className="ag-pill" aria-pressed={looking.off} onClick={() => onLook({ off: true })}>
          Off <small>{roles.filter(role => !role.enabled).length}</small>
        </button>
      </div>
      <div role="group" aria-label="Who can">
        <span className="muted">Who can</span>
        {SIDES.map(
          ({ key, can }, side) =>
            // (Nearly every role reads: finding by it would find them all.)
            side > 0 && (
              <button
                key={key}
                type="button"
                className="ag-pill"
                aria-pressed={looking.can === side}
                onClick={() => onLook({ can: looking.can === side ? null : side })}
              >
                <Mini side={side} />
                {can} <small>{roles.filter(role => canDo(role, side, here)).length}</small>
              </button>
            ),
        )}
      </div>
    </div>
  )
}

/** The roles: each once, a cell in its category's frame, folded or not; found by name, off or by what it can do;
 *  dragged onto a frame. */
export function RoleHive({ roles, categories, onNew, onSwitch, onKind, actions, act, ...cells }: Props) {
  const search = useRef<HTMLInputElement>(null)
  // A role switched on under Off, whose cell leaves the list with the focus, and the cell after it (or before).
  const leaves = useRef<{ id: string; next?: string } | null>(null)
  useEffect(() => {
    if (!leaves.current || document.getElementById(openerId(leaves.current.id))) return
    const next = leaves.current.next && document.getElementById(openerId(leaves.current.next))
    leaves.current = null
    // (Not from where the user went meanwhile.)
    if (document.activeElement === document.body) (next || search.current)?.focus()
  }, [roles])
  // A category deleted here, and the one before it: the focus goes there once it is gone with what had it.
  const deleted = useRef<{ key: string; before?: string } | null>(null)
  useEffect(() => {
    const gone = deleted.current
    if (!gone || categories.some(one => one.key === gone.key)) return
    deleted.current = null
    if (document.activeElement !== document.body) return
    const before = gone.before && document.getElementById(foldId(gone.before))
    ;(before || document.getElementById(NEW_ROLE))?.focus()
  }, [categories])
  const remove = (at: number) => {
    const { key } = categories[at]
    deleted.current = { key, before: categories[beside(at, -1)]?.key }
    act(actions?.deleteCategory(key))
  }
  const [looking, setLooking] = useState(ALL)
  const [shut, setShut] = useState<Set<string>>(new Set())
  const [menu, setMenu] = useState<string | null>(null)
  const [editing, setEditing] = useState<string | null>(null)
  const [adding, setAdding] = useState(false)
  const [over, setOver] = useState<string | null>(null)
  const wanted = fold(looking.words.trim())
  const shown = roles.filter(
    role =>
      !(looking.off && role.enabled) &&
      (looking.can === null || canDo(role, looking.can, cells.here)) &&
      (!wanted || fold(`${role.name} ${role.description}`).includes(wanted)),
  )
  // Looking for some, a category with none of them is left out; else an empty one of yours stands, to be filled.
  const some = !!wanted || looking.off || looking.can !== null
  const stands = (key: string) => roles.some(role => role.kind === key) || !OUR_CATEGORIES.includes(key)
  const groups = groupsOf(shown, categories).filter(group => group.roles.length > 0 || (!some && stands(group.key)))
  const all = groupsOf(roles, categories)
  /** The place of the category shown before or after this one (past the list's end: none). */
  const beside = (at: number, by: number) => {
    let to = at + by
    while (categories[to] && !stands(categories[to].key)) to += by
    return to
  }
  const turn = (role: Role, on: boolean) => {
    const order = groups.flatMap(group => group.roles.map(one => one.id))
    const at = order.indexOf(role.id)
    if (looking.off) leaves.current = { id: role.id, next: order[at + 1] ?? order[at - 1] }
    onSwitch(role, on)
  }
  const toggle = (key: string) =>
    setShut(was => (was.has(key) ? new Set([...was].filter(one => one !== key)) : new Set([...was, key])))
  const move = (at: number, by: number) => {
    const order = categories.map(one => one.key)
    const to = beside(at, by)
    ;[order[at], order[to]] = [order[to], order[at]]
    act(actions?.orderCategories(order))
  }
  const drop = (key: string) => (event: DragEvent) => {
    setOver(null)
    const role = roles.find(one => one.id === draggedRole(event)[1])
    if (!role) return
    event.preventDefault()
    if (role.kind !== key) onKind(role, key)
  }
  const menuOf = (key: string, every: Role[]): MenuItem[] => {
    const at = categories.findIndex(one => one.key === key)
    return [
      ['Rename or recolour', false, () => setEditing(key)],
      ['Move up', !categories[beside(at, -1)], () => move(at, -1)],
      ['Move down', !categories[beside(at, 1)], () => move(at, 1)],
      ['Fold all others', false, () => setShut(new Set(all.map(one => one.key).filter(one => one !== key)))],
      // Only an empty one of the user's goes: no role is ever left without a category, and KOLONİ's four stay.
      BUILT_IN_CATEGORIES.includes(key)
        ? ['Delete: one of KOLONİ’s four, rename it instead', true, () => undefined]
        : [deleteTitle(every.length), every.length > 0, () => remove(at)],
    ]
  }
  const frame = (group: CategoryGroup) => {
    const every = all.find(one => one.key === group.key)?.roles ?? []
    const folded = shut.has(group.key) && !some
    // (Only a category of the list takes a role dropped on it: a kind no category has is no place to put one.)
    const takes = group.listed && {
      onDragOver: (e: DragEvent) => {
        e.preventDefault()
        setOver(group.key)
      },
      onDragLeave: () => setOver(null),
      onDrop: drop(group.key),
    }
    return (
      <section
        key={group.key}
        className={`ag-frame${over === group.key ? ' ag-frame-over' : ''}`}
        aria-label={group.name}
        style={{ '--c': colourVar(group.colour) } as CSSProperties}
        {...takes}
      >
        <div className="ag-bar">
          {editing === group.key ? (
            <CategoryForm
              name={group.name}
              colour={group.colour}
              button="Save"
              onSave={(name, colour) =>
                act(actions?.changeCategory(group.key, { name, colour }).then(() => setEditing(null)))
              }
              onCancel={() => setEditing(null)}
            />
          ) : (
            <FrameBar
              group={group}
              every={every}
              folded={folded}
              menu={menuOf(group.key, every)}
              menuOpen={menu === group.key}
              onFold={() => toggle(group.key)}
              onMenu={open => setMenu(open ? group.key : null)}
              onNew={() => onNew(group.key)}
            />
          )}
        </div>
        {!folded && <Comb roles={group.roles} onSwitch={turn} {...cells} />}
        {!folded && every.length === 0 && (
          <p className="muted ag-frame-empty">No role here yet. Drag one onto this frame, or make a new one.</p>
        )}
      </section>
    )
  }
  return (
    <section className="ag-hive" aria-label="Roles">
      <Find
        roles={roles}
        here={cells.here}
        looking={looking}
        onLook={change => setLooking(was => ({ ...was, ...change }))}
        search={search}
      />
      {groups.map(frame)}
      {groups.length === 0 && (
        <p className="muted">
          No role is like that.{' '}
          <button type="button" className="link-btn" onClick={() => setLooking(ALL)}>
            Show all
          </button>
        </p>
      )}
      {adding ? (
        <CategoryForm
          button="Add"
          onSave={(name, colour) => act(actions?.addCategory(name, colour).then(() => setAdding(false)))}
          onCancel={() => setAdding(false)}
        />
      ) : (
        <button type="button" className="link-btn ag-new-category" onClick={() => setAdding(true)}>
          New category
        </button>
      )}
      <p className="muted ag-foot">
        Drag a role onto a category to move it there, or open it and pick its Category. A category is a label to find
        roles by.
      </p>
    </section>
  )
}
