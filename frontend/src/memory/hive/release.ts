import { InstancedMesh, Mesh, type Object3D } from 'three'

/** Gives back what a mesh, or everything under it, holds on the graphics card. */
export function release(all: Object3D) {
  all.traverse(one => {
    if (!(one instanceof Mesh)) return
    one.geometry.dispose()
    one.material.dispose()
    if (one instanceof InstancedMesh) one.dispose()
  })
}
