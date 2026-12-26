import type { ReactNode } from 'react'

/** The six things KOLONİ's own tools are for; a role's Tools tab groups the same tools (roleTools.ts TOOL_GROUPS). */
export type SceneId = 'files' | 'run' | 'see' | 'web' | 'computer' | 'team'

/** A small window: its frame, its bar and two of its buttons. */
const pane = (x: number, y: number, width: number, height: number) => (
  <>
    <rect className="ink paper" x={x} y={y} width={width} height={height} rx="8" />
    <path className="ink" d={`M${x} ${y + 17}H${x + width}`} />
    <circle className="ink-dot" cx={x + 11} cy={y + 8.5} r="2.6" />
    <circle className="ink-dot" cx={x + 20} cy={y + 8.5} r="2.6" />
  </>
)
const pointer = (x: number, y: number) => (
  <g transform={`translate(${x} ${y})`}>
    <path className="pointer walks" d="M0 0L0 21L5.5 16L9.5 25L14 23L10 14.5L17 14Z" />
  </g>
)
/** What comes up in its turn. */
const pops = (turn: number, what: ReactNode) => <g className={`pops pops-${turn}`}>{what}</g>

const DRAWN: Record<SceneId, ReactNode> = {
  files: (
    <>
      <path className="ink paper" d="M62 44h38l9 10h48v64H62Z" opacity=".75" />
      <path className="ink paper" d="M112 24h76l22 22v84H112Z" />
      <path className="ink" d="M188 24v22h22" />
      <path className="faint" d="M128 50h40M128 66h62M128 114h48" />
      <path className="gone-line" d="M128 82h52" />
      <path className="lead draws" d="M128 98h66" />
      <path className="lead lead-thin" d="M218 98h12M224 92v12" />
    </>
  ),
  run: (
    <>
      {pane(58, 26, 184, 102)}
      <text className="types" x="74" y="66">
        › npm test
      </text>
      {pops(
        5,
        <>
          <circle className="lead-fill" cx="82" cy="86" r="8" />
          <path className="on-lead" d="M78 86l3 3l5-6" />
          <text x="98" y="91">
            passed
          </text>
        </>,
      )}
      <path className="faint" d="M76 110h54" />
    </>
  ),
  see: (
    <>
      {pane(58, 22, 184, 108)}
      <rect className="lead-fill" x="74" y="52" width="64" height="46" rx="5" opacity=".3" />
      <path className="lead lead-thin" d="M80 92l16-18l12 12l8-8l16 14" />
      <path className="faint" d="M154 60h66M154 74h46" />
      <rect className="lead-fill lights" x="152" y="88" width="58" height="22" rx="7" />
      {pointer(190, 98)}
    </>
  ),
  web: (
    <>
      <rect className="ink paper" x="58" y="24" width="184" height="30" rx="15" />
      <circle className="lead lead-thin" cx="77" cy="38" r="6" />
      <path className="lead lead-thin" d="M81.5 42.5l5 5" />
      <path className="faint" d="M98 39h72" />
      {[92, 70, 82].map((wide, at) => (
        <g key={wide} className={`pops pops-${at + 1}`} transform={`translate(0 ${70 + at * 22})`}>
          <circle className="lead-fill" cx="70" cy="3" r="4.5" />
          <path className="lead" d={`M86 0h${wide}`} />
          <path className="faint faint-thin" d={`M86 9h${wide + 46}`} />
        </g>
      ))}
    </>
  ),
  computer: (
    <>
      <rect className="ink paper" x="52" y="18" width="196" height="106" rx="9" />
      <path className="ink" d="M128 124l-5 12h54l-5-12" />
      {pane(70, 34, 92, 58)}
      <path className="faint" d="M84 66h50M84 78h34" />
      <g className="slides">
        <rect className="lead lead-thin paper" x="128" y="52" width="100" height="60" rx="8" />
        <path className="lead lead-thin" d="M128 69h100" />
        <path className="lead" d="M142 84h56" />
        <path className="faint" d="M142 98h38" />
      </g>
      {pointer(212, 60)}
    </>
  ),
  team: (
    <>
      <path className="ink ink-dotted" d="M100 92L150 56L200 92" />
      {[100, 200].map(x => (
        <g key={x}>
          <circle className="ink paper" cx={x} cy="102" r="17" />
          <path className="faint" d={`M${x - 6} 102h12`} />
        </g>
      ))}
      <circle className="lead-fill" cx="150" cy="50" r="20" />
      <path className="on-lead" d="M142 47h16M142 54h10" />
      {pops(
        1,
        <>
          <path
            className="ink paper"
            d="M44 48h40a7 7 0 0 1 7 7v12a7 7 0 0 1-7 7H70l-8 9v-9H44a7 7 0 0 1-7-7V55a7 7 0 0 1 7-7Z"
          />
          <path className="faint" d="M50 61h28" />
        </>,
      )}
      {pops(
        3,
        <>
          <path
            className="ink paper"
            d="M216 48h40a7 7 0 0 1 7 7v12a7 7 0 0 1-7 7h-18v9l-8-9h-14a7 7 0 0 1-7-7V55a7 7 0 0 1 7-7Z"
          />
          <path className="lead lead-thin" d="M226 62l6 6l13-13" />
        </>,
      )}
    </>
  ),
}

/** A scene, drawn in lines: still until its button is pointed at, focused or open. */
export function Scene({ id }: { id: SceneId }) {
  return (
    <svg viewBox="0 0 300 146" aria-hidden="true">
      {DRAWN[id]}
    </svg>
  )
}
