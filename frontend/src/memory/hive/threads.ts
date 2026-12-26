import { CatmullRomCurve3, Color, type Group, Mesh, MeshBasicMaterial, TubeGeometry, Vector3 } from 'three'
import { sideAt } from './body'
import { BLUE } from './parts'
import { clamp, mix } from './shapes'

const { PI, sin, cos, max, min, hypot } = Math
const LONG = 72

/** The way from one light to another over the hive's side, never through it. */
export function wayOver(from: Vector3, to: Vector3): Vector3[] {
  const [a, z] = [from, to].map(p => ({ turn: Math.atan2(p.x, p.z), y: p.y, r: hypot(p.x, p.z) }))
  // (the short way round)
  if (z.turn - a.turn > PI) z.turn -= 2 * PI
  if (z.turn - a.turn < -PI) z.turn += 2 * PI
  const rise = min(0.42, 0.1 + 0.12 * from.distanceTo(to))
  return Array.from({ length: 25 }, (_, i) => {
    const f = i / 24
    const over = sin(PI * f)
    const [turn, y] = [mix(a.turn, z.turn, f), mix(a.y, z.y, f)]
    const r = max(mix(a.r, z.r, f), sideAt('y', y).r + 0.3 * over) + rise * over
    return new Vector3(r * sin(turn), y, r * cos(turn))
  })
}

/** The blue lines from the chosen sentence to those it goes with. */
export function makeThreads(hive: Group, dark: boolean) {
  const color = new Color(BLUE).multiplyScalar(dark ? 1.5 : 1)
  let threads: { from: string; to: string; born: number; mesh: Mesh | null }[] = []
  const drop = ({ mesh }: { mesh: Mesh | null }) => {
    if (!mesh) return
    hive.remove(mesh)
    mesh.geometry.dispose()
    mesh.material.dispose()
  }
  return {
    show(wanted: [string, string][], now: number) {
      const was = threads
      threads = wanted.map(
        ([from, to]) =>
          // (it waits for the hive to turn there)
          was.find(one => one.from === from && one.to === to) ?? { from, to, born: now + 420, mesh: null },
      )
      was.filter(one => !threads.includes(one)).forEach(drop)
    },
    /** Lays each line anew between where its lights are now. Whether one is still being drawn. */
    lay(at: Map<string, Vector3>, now: number, thick: number, calm: boolean): boolean {
      let more = false
      for (const thread of threads) {
        const [from, to] = [at.get(thread.from), at.get(thread.to)]
        if (!from || !to) continue
        const line = new TubeGeometry(new CatmullRomCurve3(wayOver(from, to)), LONG, thick, 10, false)
        const f = calm ? 1 : clamp((now - thread.born) / 750)
        line.setDrawRange(0, Math.floor(LONG * (1 - (1 - f) ** 3)) * 60)
        if (f < 1) more = true
        if (thread.mesh) {
          thread.mesh.geometry.dispose()
          thread.mesh.geometry = line
        } else hive.add((thread.mesh = new Mesh(line, new MeshBasicMaterial({ color }))))
      }
      return more
    },
  }
}
