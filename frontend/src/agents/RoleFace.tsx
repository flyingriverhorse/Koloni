import {
  Binoculars,
  Blueprint,
  BookOpen,
  Brain,
  Broom,
  Bug,
  ChartBar,
  ChartLine,
  CloudArrowUp,
  Code,
  CrownSimple,
  CursorClick,
  Database,
  Eye,
  FileText,
  Flask,
  Gauge,
  GearSix,
  Globe,
  GraduationCap,
  type Icon,
  ListChecks,
  ListNumbers,
  MagnifyingGlass,
  Package,
  PaintBrush,
  Palette,
  PencilSimple,
  PenNib,
  PersonArmsSpread,
  Pipe,
  ShieldCheck,
  Target,
  Terminal,
  TestTube,
  TextAlignLeft,
  Translate,
  UsersThree,
} from '@phosphor-icons/react'
import type { CSSProperties, ReactNode } from 'react'
import type { Role } from '../api/types'
import { SIDES, type Side } from './sides'

/** KOLONİ's own roles by name (app/teams/roles.py BUILTIN_ROLES); one with no icon here shows its letter. */
const ICONS: Record<string, Icon> = {
  Lead: CrownSimple,
  Planner: ListNumbers,
  Researcher: MagnifyingGlass,
  Architect: Blueprint,
  'Hive keeper': ListChecks,
  Scout: Binoculars,
  Coder: Code,
  Debugger: Bug,
  Refactorer: Broom,
  'UI designer': PaintBrush,
  Designer: Palette,
  'SEO specialist': Target,
  Copywriter: PenNib,
  DevOps: GearSix,
  'Database engineer': Database,
  'Dependency keeper': Package,
  'Data engineer': Pipe,
  'ML engineer': Brain,
  'Data scientist': Flask,
  'MLOps engineer': CloudArrowUp,
  Tester: TestTube,
  Reviewer: Eye,
  'Security reviewer': ShieldCheck,
  'Accessibility reviewer': PersonArmsSpread,
  'Performance engineer': Gauge,
  'Data analyst': ChartBar,
  'Model evaluator': ChartLine,
  'Docs writer': BookOpen,
  'Spec writer': FileText,
  Translator: Translate,
  Summarizer: TextAlignLeft,
}

export type Faced = Pick<Role, 'name' | 'builtin' | 'knows'>
/** (A built-in whose name a role of yours has bears " (built-in)".) */
const iconOf = ({ name, builtin, knows }: Faced): Icon | undefined =>
  builtin
    ? ICONS[name.replace(/ \(built-in(?: \d+)?\)$/, '')]
    : knows?.some(one => one.mode === 'full')
      ? GraduationCap
      : undefined

/** A role's face: KOLONİ's own an icon, an expert a graduation cap, any other its letter (a mark: its name is beside it). */
export function RoleFace({ role, size = 22 }: { role: Faced; size?: number }) {
  const Face = iconOf(role)
  return Face ? (
    <Face size={size} className="ag-face" aria-hidden="true" />
  ) : (
    <span className="ag-letter" aria-hidden="true" style={{ '--size': `${size}px` } as CSSProperties}>
      {(role.name || '?').slice(0, 1).toUpperCase()}
    </span>
  )
}

/** What a side lets a role do, as a small icon in its cell (reading, which nearly every role has, has none). */
export const SIDE_ICONS: (Icon | null)[] = [null, PencilSimple, Terminal, Globe, CursorClick, UsersThree]

type Point = [number, number]
/** The six corners of a cell, clockwise from the top; `t`: how deep its slopes go, `i`: how far inside. */
const corners = (w: number, h: number, t: number, i: number): Point[] => [
  [w / 2, i * 1.12],
  [w - i, t + i * 0.5],
  [w - i, h - t - i * 0.5],
  [w / 2, h - i * 1.12],
  [i, h - t - i * 0.5],
  [i, t + i * 0.5],
]
const wall = (points: Point[]) => `M${points.map(p => p.map(n => n.toFixed(1)).join(' ')).join('L')}Z`
/** A side's line, a little short of its two corners; sides in the order of `SIDES`. */
const line = (points: Point[], side: number) => {
  const [a, b] = [points[(side + 5) % 6], points[side]]
  const along = (k: number) => a.map((from, xy) => (from + (b[xy] - from) * k).toFixed(1)).join(' ')
  return `M${along(0.1)}L${along(0.9)}`
}

/** The shape of a cell: its wall and its six sides, each lit where the role can do that, dotted where only in part. */
export function Hex({
  w,
  h,
  slope,
  rim,
  gap,
  lit,
  className,
  onSide,
  children,
}: {
  w: number
  h: number
  slope: number
  /** How far inside the box the sides and, further in, the wall are drawn. */
  rim: number
  gap: number
  lit: Side['lit'][]
  className: string
  /** The big cell's: a side pressed (its name beside the cell is the same button to the keyboard). */
  onSide?: (side: number) => void
  children?: ReactNode
}) {
  const edge = corners(w, h, slope, rim)
  return (
    <svg className={className} viewBox={`0 0 ${w} ${h}`} aria-hidden="true">
      <path className="ag-wall" d={wall(corners(w, h, slope, gap))} />
      {SIDES.map(({ key }, side) => (
        <g key={key} data-side={key} onClick={onSide && (() => onSide(side))}>
          {onSide && <path className="ag-reach" d={line(edge, side)} />}
          <path className={`ag-side ag-side-${lit[side]}`} d={line(edge, side)} />
        </g>
      ))}
      {children}
    </svg>
  )
}

/** The gradient the lit sides are drawn in, once for the page. */
export const LitDefs = () => (
  <svg width="0" height="0" className="ag-defs" aria-hidden="true">
    <defs>
      <linearGradient id="ag-lit" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="0" y2="180">
        <stop offset="0" className="ag-lit-from" />
        <stop offset="1" className="ag-lit-to" />
      </linearGradient>
      <linearGradient id="ag-honey" x1="0" y1="0" x2=".4" y2="1">
        <stop offset="0" stopColor="#ffc44d" />
        <stop offset=".55" stopColor="#f3a127" />
        <stop offset="1" stopColor="#dd8212" />
      </linearGradient>
    </defs>
  </svg>
)
