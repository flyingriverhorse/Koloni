import { useCallback, useLayoutEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react'
import { type CellView, type connectedOf, MOST_LIGHTS, MOST_PLACES } from '../places'
import { Flat } from './Flat'
import { Overlay, type Put } from './Overlay'
import type { Solid as Drawn } from './solid'
import { MOST_ZOOM } from './spots'

export interface HiveProps {
  cells: CellView[]
  /** From the chosen sentence to each it goes with. */
  threads: [string, string][]
  titles: Map<string, string>
  chosen: string | null
  /** The sentence whose row is pointed at. */
  lit: string | null
  onPick: (id: string) => void
  onPlace: (name: string) => void
}

/** Whether the page is dark now; the hive is lit anew once that changes. */
function useDark(): boolean {
  return useSyncExternalStore(
    changed => {
      const watch = new MutationObserver(changed)
      watch.observe(document.documentElement, { attributeFilter: ['class'] })
      return () => watch.disconnect()
    },
    () => document.documentElement.classList.contains('dark'),
  )
}

/** Renderers that draw with the processor. A browser may give one out as if it were a graphics card. */
const PROCESSOR = /swiftshader|llvmpipe|softpipe|software|basic render/i

/** A context of a real graphics card, or null: drawn by the processor, the hive would hold the whole page up. */
function contextOf(canvas: HTMLCanvasElement): WebGL2RenderingContext | null {
  const context = canvas.getContext('webgl2', {
    failIfMajorPerformanceCaveat: true,
    powerPreference: 'high-performance',
    antialias: false,
  })
  const told = context?.getExtension('WEBGL_debug_renderer_info')
  if (!context || !told || !PROCESSOR.test(String(context.getParameter(told.UNMASKED_RENDERER_WEBGL)))) return context
  drop(context)
  return null
}
const drop = (context: WebGL2RenderingContext) => context.getExtension('WEBGL_lose_context')?.loseContext()

/** The hive was too slow here once: until the page is loaded anew it is flat. */
let slow = false

/** The hive in three dimensions. Its code is fetched only here, once there is a graphics card to draw it. */
function Solid({
  cells,
  threads,
  titles,
  chosen,
  lit,
  onPick,
  onPlace,
  onFailed,
}: HiveProps & { onFailed: () => void }) {
  const host = useRef<HTMLDivElement>(null)
  const put = useRef<Put>(null)
  const drawn = useRef<Drawn>(undefined)
  const dark = useDark()
  /** Null until it is drawn: its code comes, and the card gets ready, in a moment. */
  const [zoom, setZoom] = useState<number | null>(null)
  const shown = useMemo(() => ({ cells, threads }), [cells, threads])
  const latest = useRef(shown)
  useLayoutEffect(() => {
    latest.current = shown
    drawn.current?.show(shown)
  }, [shown])
  useLayoutEffect(() => {
    const [box, canvas] = [host.current!, document.createElement('canvas')]
    const context = contextOf(canvas)
    if (!context) return onFailed()
    let left = false
    const failed = () => left || onFailed()
    canvas.className = 'hive-canvas'
    canvas.addEventListener('webglcontextlost', failed)
    box.prepend(canvas)
    import('./solid')
      .then(({ startHive }) => {
        if (left) return
        const calm = matchMedia('(prefers-reduced-motion: reduce)').matches
        setZoom(1)
        drawn.current = startHive(box, canvas, context, MOST_PLACES * MOST_LIGHTS, {
          dark,
          calm,
          onZoomed: setZoom,
          onDrawn: spots => put.current?.(spots),
          onSlow: () => {
            slow = true
            failed()
          },
        })
        drawn.current.show(latest.current)
      })
      .catch(failed)
    return () => {
      left = true
      if (drawn.current) drawn.current.stop()
      else drop(context)
      drawn.current = undefined
      canvas.remove()
    }
  }, [dark, onFailed])
  return (
    <div ref={host} className="hive hive-solid" role="group" aria-label="The hive: a cell for each folder">
      <Overlay
        cells={cells}
        titles={titles}
        chosen={chosen}
        lit={lit}
        put={put}
        onPick={onPick}
        onPlace={onPlace}
        onOver={name => drawn.current?.lift(name)}
      />
      <div className="hive-tools hive-turn">
        <button type="button" aria-label="Turn the hive left" disabled={!zoom} onClick={() => drawn.current?.step(-1)}>
          ‹
        </button>
        <span>Drag to turn</span>
        <button type="button" aria-label="Turn the hive right" disabled={!zoom} onClick={() => drawn.current?.step(1)}>
          ›
        </button>
      </div>
      <div className="hive-tools hive-zoom">
        <button
          type="button"
          aria-label="Closer"
          disabled={!zoom || zoom >= MOST_ZOOM}
          onClick={() => drawn.current?.zoom(1)}
        >
          +
        </button>
        <button
          type="button"
          aria-label="Further"
          disabled={!zoom || zoom <= 1.001}
          onClick={() => drawn.current?.zoom(-1)}
        >
          −
        </button>
      </div>
    </div>
  )
}

/** What the project learned, as a hive: turned by hand where there is a graphics card, else a flat comb. */
export function Hive({
  connected,
  ...props
}: Omit<HiveProps, 'threads'> & { connected: ReturnType<typeof connectedOf> }) {
  const [flat, setFlat] = useState(() => slow || typeof WebGL2RenderingContext === 'undefined')
  const onFailed = useCallback(() => setFlat(true), [])
  const { chosen } = props
  const threads = useMemo(
    () => (chosen === null ? [] : connected.map(({ record }): [string, string] => [chosen, record.id])),
    [chosen, connected],
  )
  return flat ? <Flat {...props} threads={threads} /> : <Solid {...props} threads={threads} onFailed={onFailed} />
}
