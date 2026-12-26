import {
  type BufferGeometry,
  CatmullRomCurve3,
  Color,
  CurvePath,
  type Group,
  InstancedBufferAttribute,
  InstancedMesh,
  LineCurve3,
  type Material,
  Matrix4,
  Mesh,
  MeshBasicMaterial,
  MeshPhysicalMaterial,
  MeshStandardMaterial,
  QuadraticBezierCurve3,
  SphereGeometry,
  TorusGeometry,
  TubeGeometry,
  Vector3,
} from 'three'
import { type Cell, ROUND, type Row, ROWS } from './body'
import type { LightKind } from '../places'
import { type Lamps, makeGlow, makeWax } from './materials'
import { bead, diamond, hexagon, like, mix, pool, wall } from './shapes'

export const BLUE = '#1f8fff'

/** The cells' walls, honey and lids, a row of each in one draw. */
export function makeCells(hive: Group, dark: boolean, lamps: Lamps) {
  const wax = makeWax(dark, lamps)
  const scratch = [new Matrix4(), new Matrix4()]
  const rows = ROWS.map(row => {
    const state = new InstancedBufferAttribute(new Float32Array(ROUND * 3), 3)
    const honeyed = new InstancedBufferAttribute(new Float32Array(ROUND), 1)
    const always = new InstancedBufferAttribute(new Float32Array(ROUND).fill(1), 1)
    const put = (geometry: BufferGeometry, material: Material, filled = always) => {
      const p = geometry.attributes.position
      for (let i = 0; i < p.count; i++) {
        const z = p.getZ(i)
        p.setXY(i, p.getX(i) * (1 + z * row.wide[0] * 0.96), p.getY(i) * (1 + z * row.wide[1] * 0.96))
      }
      geometry.setAttribute('state', state).setAttribute('filled', filled)
      const mesh = new InstancedMesh(geometry, material, ROUND)
      mesh.frustumCulled = false
      mesh.castShadow = mesh.receiveShadow = true
      hive.add(mesh)
      return mesh
    }
    const outline = like(row.corners)
    return {
      state,
      honeyed,
      wall: put(wall(outline), wax.wall),
      honey: put(pool(outline, false), wax.honey, honeyed),
      lid: put(pool(outline, true), wax.lid),
    }
  })
  return {
    /** How one cell stands now: how far out, how lit, how high its honey, how far its lid is open. */
    set(cell: Cell, how: { out: number; lit: number; level: number; open: number; honey: boolean }): Matrix4 {
      const { state, honeyed, ...of } = rows[cell.row]
      const [m, n] = scratch
      const at = (z: number) =>
        m
          .copy(cell.space)
          .multiply(n.makeScale(cell.size, cell.size, cell.size))
          .multiply(n.identity().setPosition(0, 0, z))
      state.setXYZ(cell.at, how.lit, how.level, cell.row * 7.7 + cell.at * 3.7)
      honeyed.setX(cell.at, how.honey ? 1 : 0)
      of.lid.setMatrixAt(cell.at, at(mix(0.38, -0.62, how.open)))
      of.honey.setMatrixAt(cell.at, at(how.out + how.level))
      of.wall.setMatrixAt(cell.at, at(how.out))
      return m.clone()
    },
    done() {
      for (const row of rows) {
        row.state.needsUpdate = row.honeyed.needsUpdate = true
        for (const of of [row.wall, row.honey, row.lid]) of.instanceMatrix.needsUpdate = true
      }
    },
  }
}

/** What is seen between the cells - the light within -, the two ends, and the rope it hangs on. */
export function makeEnds(hive: Group, dark: boolean) {
  const within = new Mesh(new SphereGeometry(1, 48, 32), new MeshBasicMaterial({ color: dark ? '#4a1c02' : '#a8691c' }))
  within.scale.set(1.98, 2.62, 1.98)
  within.position.y = 0.1
  hive.add(within)
  const color = dark ? '#c98526' : '#d9a24e'
  const wax = new MeshPhysicalMaterial({ color, roughness: 0.45, clearcoat: 0.3, clearcoatRoughness: 0.3 })
  const ring = (radius: number, thick: number, y: number) => {
    const mesh = new Mesh(new TorusGeometry(radius, thick, 16, 64), wax)
    mesh.rotation.x = Math.PI / 2
    mesh.position.y = y
    mesh.castShadow = mesh.receiveShadow = true
    hive.add(mesh)
  }
  const edge = ({ middle, up, size }: Row, way: number) => ({
    r: middle.z + way * up.z * 0.95 * size,
    y: middle.y + way * up.y * 0.95 * size,
  })
  const [top, end] = [edge(ROWS[0], 1), edge(ROWS.at(-1)!, -1)]
  const r = Math.max(0.25, top.r)
  ring(r * 0.92, 0.17, top.y - 0.02)
  ring(r * 0.6, 0.16, top.y + 0.17)
  ring(r * 0.28, 0.14, top.y + 0.33)
  ring(Math.max(0.3, end.r) * 0.95, 0.17, end.y + 0.02)
  ring(Math.max(0.3, end.r) * 0.66, 0.14, end.y - 0.12)
  const rope = new CatmullRomCurve3([
    new Vector3(0, top.y + 0.25, 0),
    new Vector3(0.03, top.y + 0.9, 0),
    new Vector3(-0.03, top.y + 1.8, 0),
    new Vector3(0, top.y + 4, 0),
  ])
  hive.add(
    new Mesh(
      new TubeGeometry(rope, 40, 0.055, 10, false),
      new MeshStandardMaterial({ color: dark ? '#5a4630' : '#8d7350', roughness: 0.9 }),
    ),
  )
}

/** The sentences' lights: beads, diamonds for yours, and rings for those to look at again. */
export function makeLights(hive: Group, dark: boolean, most: number) {
  const glow = makeGlow(dark)
  const many = (geometry: BufferGeometry) => {
    const mesh = new InstancedMesh(geometry, glow, most)
    mesh.frustumCulled = false
    mesh.castShadow = true
    mesh.count = 0
    mesh.setColorAt(0, new Color('#ffffff'))
    hive.add(mesh)
    return mesh
  }
  const beads = many(bead(hexagon))
  const by: Record<LightKind, typeof beads> = {
    learned: beads,
    away: beads,
    yours: many(bead(diamond)),
    look: many(new TorusGeometry(0.8, 0.3, 10, 6)),
  }
  const all = new Set(Object.values(by))
  return {
    clear() {
      for (const of of all) of.count = 0
    },
    put(kind: LightKind, at: Matrix4, color: Color) {
      const of = by[kind]
      of.setMatrixAt(of.count, at)
      of.setColorAt(of.count++, color)
    },
    done() {
      for (const of of all) {
        of.instanceMatrix.needsUpdate = true
        if (of.instanceColor) of.instanceColor.needsUpdate = true
      }
    },
  }
}

/** The line round a cell's lip, its corners round. */
function lipOf({ corners, wide }: Row): BufferGeometry {
  const [z, over] = [0.27, 0.985]
  const lip = corners.map(([x, y]) => new Vector3(x * over * (1 + z * wide[0]), y * over * (1 + z * wide[1]), z))
  const path = new CurvePath()
  lip.forEach((corner, i) => {
    const [next, was] = [lip[(i + 1) % 6], lip[(i + 5) % 6]]
    const towards = (from: Vector3, to: Vector3) => from.clone().lerp(to, 0.16)
    path.curves.push(new QuadraticBezierCurve3(towards(corner, was), corner, towards(corner, next)))
    path.curves.push(new LineCurve3(towards(corner, next), towards(next, corner)))
  })
  return new TubeGeometry(path, 180, 0.03, 8, true)
}

/** The blue frame round the chosen place's cell. */
export function makeFrame(hive: Group, dark: boolean) {
  const color = new Color(BLUE).multiplyScalar(dark ? 1.35 : 1)
  const mesh = new Mesh(lipOf(ROWS[0]), new MeshBasicMaterial({ color }))
  mesh.matrixAutoUpdate = false
  mesh.visible = false
  hive.add(mesh)
  let row = 0
  return (cell: Cell | null, base?: Matrix4) => {
    mesh.visible = cell !== null
    if (!cell || !base) return
    if (row !== cell.row) {
      mesh.geometry.dispose()
      mesh.geometry = lipOf(ROWS[(row = cell.row)])
    }
    mesh.matrix.copy(base)
  }
}
