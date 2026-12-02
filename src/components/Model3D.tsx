import { Suspense, useLayoutEffect, useMemo, useRef } from 'react'
import { Canvas } from '@react-three/fiber'
import { OrbitControls, useGLTF } from '@react-three/drei'
import { Box3, Vector3, type Group, type Mesh, type MeshStandardMaterial } from 'three'

function Model({ url }: { url: string }) {
  const { scene } = useGLTF(url)
  const ref = useRef<Group>(null)
  const obj = useMemo(() => scene.clone(true), [scene])
  useLayoutEffect(() => {
    obj.traverse(o => {
      const m = (o as Mesh).material as MeshStandardMaterial | undefined
      if (m && 'metalness' in m) { m.metalness = Math.min(m.metalness, 0.3); m.roughness = Math.max(m.roughness, 0.4) }
    })
    obj.scale.setScalar(1); obj.position.set(0, 0, 0); obj.updateMatrixWorld(true)
    const box = new Box3().setFromObject(obj)
    const size = box.getSize(new Vector3()); const c = box.getCenter(new Vector3())
    const k = 2.2 / Math.max(size.x, size.y, size.z, 0.01)
    obj.scale.setScalar(k); obj.position.set(-c.x * k, -c.y * k, -c.z * k)
  }, [obj])
  return <group ref={ref}><primitive object={obj} /></group>
}

/* عارض مجسم ثلاثي الأبعاد: يدور تلقائياً ويمكن تدويره بالسحب */
export default function Model3D({ url }: { url: string }) {
  return (
    <Canvas camera={{ position: [0, 0.9, 4.4], fov: 38 }} dpr={[1, 1.6]} gl={{ antialias: true, powerPreference: 'low-power' }} style={{ touchAction: 'none' }}>
      <hemisphereLight args={['#ffffff', '#c9a36b', 1.5]} />
      <directionalLight position={[3, 5, 4]} intensity={2.2} />
      <directionalLight position={[-4, 2, -3]} intensity={0.8} color="#ffe2b0" />
      <Suspense fallback={null}><Model url={url} /></Suspense>
      <OrbitControls enablePan={false} enableZoom={false} autoRotate autoRotateSpeed={2.2} minPolarAngle={Math.PI / 3.2} maxPolarAngle={Math.PI / 1.9} />
    </Canvas>
  )
}
