import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Environment, Lightformer, RoundedBox } from "@react-three/drei";
import {
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  type RefObject,
} from "react";
import * as T from "three";
import { layers, num, scenarios, type Pose } from "./story";

type Props = Pose & {
  progress: RefObject<number>;
  active: boolean;
  inspect: (index: number) => void;
  ready: (value: boolean) => void;
  fail: (value: boolean) => void;
};
const poses = [
  [32, 24, 12, 0.91],
  [19, 13, 11.4, 1.28],
  [36, 18, 11, 1.02],
  [44, 29, 14, 0.86],
];
const ivory = new T.Color("#f4f4f5"),
  orange = new T.Color("#e55a2b");
const lanes = [
  [-1.47, 0.77],
  [-0.71, -0.58],
  [0, 0.77],
  [0.71, -0.58],
  [1.47, 0.77],
];
function markings(label?: string) {
  const canvas = document.createElement("canvas");
  canvas.width = 1024;
  canvas.height = label ? 64 : 640;
  const ctx = canvas.getContext("2d")!;
  ctx.strokeStyle = "#a3a5aa";
  ctx.lineWidth = 2;
  ctx.fillStyle = "#f4f4f5";
  if (label) {
    ctx.font = '500 34px "Geist Mono Variable",monospace';
    ctx.fillText(label, 26, 44);
    for (let i = 0; i < 15; i++)
      ctx.fillRect(851 + i * 10, 18, i % 4 ? 2 : 5, 27);
  } else {
    ctx.beginPath();
    ctx.roundRect(22, 22, 980, 596, 26);
    ctx.stroke();
    for (let i = 0; i < 38; i++)
      ctx.fillRect(70 + 24 * i, 40, 2, i % 5 ? 8 : 18);
    for (const [x, z] of lanes) {
      const u = 512 + x * 200,
        v = 320 + z * 200;
      ctx.beginPath();
      ctx.arc(u, v, 31, 0, Math.PI * 2);
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(u, v, 22, 0, Math.PI * 2);
      ctx.fillStyle = "#111216";
      ctx.fill();
      ctx.beginPath();
      ctx.moveTo(u, v - 31);
      ctx.lineTo(u, v - 73);
      ctx.lineTo(u + 40, v - 113);
      ctx.lineTo(u + 100, v - 113);
      ctx.stroke();
    }
    for (const x of [54, 970])
      for (const y of [84, 580]) {
        ctx.beginPath();
        ctx.arc(x, y, 10, 0, Math.PI * 2);
        ctx.stroke();
        ctx.fillRect(x - 6, y - 1, 12, 2);
      }
  }
  const texture = new T.CanvasTexture(canvas);
  texture.colorSpace = T.SRGBColorSpace;
  texture.anisotropy = 4;
  return texture;
}
function brushed(shader: T.WebGLProgramParametersWithUniforms) {
  shader.fragmentShader = shader.fragmentShader.replace(
    "#include <color_fragment>",
    `#include <color_fragment>
 float grain=fract(sin(dot(floor(gl_FragCoord.xy),vec2(12.9898,78.233)))*43758.5453);
 diffuseColor.rgb*=0.965+grain*0.07;`,
  );
}
function Plate({ index, top }: { index: number; top: T.Texture }) {
  const label = useMemo(
    () => markings(num(index) + "   /   " + layers[index][0].toUpperCase()),
    [index],
  );
  useEffect(() => () => label.dispose(), [label]);
  return (
    <group>
      <RoundedBox args={[5.12, 0.29, 3.2]} radius={0.085} smoothness={2}>
        <meshPhysicalMaterial
          onBeforeCompile={brushed}
          color="#505359"
          roughness={0.41}
          metalness={0.69}
          clearcoat={0.12}
        />
      </RoundedBox>
      <RoundedBox
        args={[5.01, 0.07, 3.09]}
        position-y={-0.15}
        radius={0.032}
        smoothness={1}
      >
        <meshStandardMaterial
          color="#17191c"
          roughness={0.52}
          metalness={0.55}
        />
      </RoundedBox>
      <mesh position={[0, 0.146, 0]} rotation-x={-Math.PI / 2}>
        <planeGeometry args={[5.12, 3.2]} />
        <meshBasicMaterial
          map={top}
          transparent
          depthWrite={false}
          opacity={0.67}
        />
      </mesh>
      <mesh position={[0, 0, 1.601]}>
        <planeGeometry args={[4.98, 0.279]} />
        <meshBasicMaterial map={label} transparent depthWrite={false} />
      </mesh>
      <mesh position={[2.561, -0.025, 0]} rotation-y={Math.PI / 2}>
        <planeGeometry args={[2.9, 0.025]} />
        <meshBasicMaterial color="#111214" />
      </mesh>
    </group>
  );
}
function World(props: Props) {
  const { gl, camera, size, invalidate } = useThree();
  const stack = useRef<T.Group>(null!),
    units = useRef<T.InstancedMesh>(null!);
  useLayoutEffect(() => {
    invalidate();
  }, [props.highlight, props.reduced, props.active, invalidate]);
  const top = useMemo(() => markings(), []);
  const temp = useMemo(() => new T.Object3D(), []);
  const time = useRef(0),
    first = useRef(true),
    pointer = useRef(new T.Vector2()),
    smoothed = useRef(new T.Vector2());
  const current = useRef(props.progress.current);
  useEffect(() => () => top.dispose(), [top]);
  useLayoutEffect(() => {
    time.current = 0;
    invalidate();
  }, [props.scenario, props.chapter, invalidate]);
  useEffect(() => {
    const lost = (event: Event) => {
      event.preventDefault();
      props.fail(true);
    };
    const move = (event: PointerEvent) => {
      if (event.pointerType === "mouse")
        pointer.current.set(
          event.clientX / innerWidth - 0.5,
          event.clientY / innerHeight - 0.5,
        );
    };
    gl.domElement.addEventListener("webglcontextlost", lost);
    if (!props.reduced) window.addEventListener("pointermove", move);
    return () => {
      gl.domElement.removeEventListener("webglcontextlost", lost);
      window.removeEventListener("pointermove", move);
    };
  }, [gl, props.fail, props.reduced]);
  useFrame((_, delta) => {
    const dt = Math.min(delta, 0.065);
    const { chapter, scenario, reduced } = props;
    const instant = first.current || reduced;
    current.current = reduced
      ? chapter
      : first.current
        ? props.progress.current
        : T.MathUtils.damp(current.current, props.progress.current, 12, dt);
    const a = Math.min(2, Math.floor(current.current)),
      t = T.MathUtils.smoothstep(current.current - a, 0, 1);
    const blend = (k: number) =>
      T.MathUtils.lerp(poses[a][k], poses[a + 1][k], t);
    smoothed.current.lerp(pointer.current, 1 - Math.exp(-5 * dt));
    const yaw =
      T.MathUtils.degToRad(blend(0)) +
      (reduced ? 0 : smoothed.current.x * 0.11);
    const tilt =
      T.MathUtils.degToRad(blend(1)) +
      (reduced ? 0 : smoothed.current.y * 0.07);
    const gap = blend(3);
    camera.position.setFromSphericalCoords(blend(2), Math.PI / 2 - tilt, yaw);
    camera.lookAt(0, 0, 0);
    const cam = camera as T.PerspectiveCamera;
    cam.fov = size.width < 480 ? 42 : 38;
    cam.updateProjectionMatrix();
    const height = 24 * Math.tan(T.MathUtils.degToRad(cam.fov / 2));
    stack.current.scale.setScalar(
      height * Math.min(1 / 9.05, cam.aspect / 7.75),
    );
    const decision = scenarios[scenario].layer;
    const focus =
      chapter === 1 ? props.highlight : chapter === 2 ? decision : -1;
    stack.current.children.slice(0, 5).forEach((plate, i) => {
      const material = (
        plate.children[0].children[0] as T.Mesh<
          T.BufferGeometry,
          T.MeshPhysicalMaterial
        >
      ).material;
      const amount =
        focus === i ? (chapter === 2 && decision < 4 ? 0.16 : 0.055) : 0;
      material.emissiveIntensity = instant
        ? amount
        : T.MathUtils.damp(material.emissiveIntensity, amount, 13, dt);
      material.emissive.setHex(
        chapter === 2 && decision < 4 ? 0xe55a2b : 0xffffff,
      );
      plate.position.y = (2 - i) * gap;
    });
    time.current += dt;
    let count = 0;
    function packet(lane: number, y: number, blocked: boolean, scale = 1) {
      const [x, z] = lanes[lane];
      temp.position.set(x, y, z);
      temp.scale.setScalar(scale);
      temp.updateMatrix();
      units.current.setMatrixAt(count, temp.matrix);
      units.current.setColorAt(count++, blocked ? orange : ivory);
    }
    if (chapter === 2) {
      // Each RAG operation gets its own pass through the accounting layers.
      const rag = scenario === 3;
      const cycle = time.current % (rag ? 5.6 : 3.6);
      const lane = rag ? (cycle < 2.8 && !reduced ? 0 : 4) : 2;
      const end = decision < 4 ? (2 - decision) * gap + 0.28 : -2 * gap - 0.77;
      const start = 2 * gap + 1;

      const elapsed = rag ? cycle % 2.8 : cycle;
      const y = reduced ? end : Math.max(end, start - elapsed * 2.55);
      packet(lane, y, decision < 4 && y <= end, 1.4);
      if (rag && (reduced || cycle >= 2.8)) packet(0, end, false);
      for (let i = 0; i <= decision; i++)
        if ((2 - i) * gap + 0.29 > y)
          packet(lane, (2 - i) * gap + 0.29, false, 0.48);
    } else {
      for (let lane = 0; lane < 5; lane++) {
        for (let n = 0; n < 3; n++) {
          const phase =
            (reduced ? 0 : time.current * 0.15) + lane * 0.22 + n / 3;
          const y = (0.5 - (phase % 1)) * (4 * gap + 2.1);
          const block = (lane === 4 && n === 1) || (lane === 0 && n === 2);
          const stop = (lane === 4 ? 0 : gap) + 0.27;
          if (block && y < stop) {
            if (y > stop - 1.35)
              packet(
                lane,
                stop,
                true,
                1.25 * Math.min(1, (y - stop + 1.35) * 1.7),
              );
          } else {
            const fade = Math.min(1, (2 * gap + 1.05 - Math.abs(y)) * 3);
            packet(lane, y, false, 0.87 * fade);
          }
        }
      }
    }
    units.current.count = count;
    units.current.instanceMatrix.needsUpdate = true;
    if (units.current.instanceColor)
      units.current.instanceColor.needsUpdate = true;
    if (first.current) {
      first.current = false;
      requestAnimationFrame(() => props.ready(true));
    }
  });
  return (
    <>
      <Environment resolution={128} frames={1}>
        <Lightformer
          position={[0, 6, 0]}
          rotation-x={Math.PI / 2}
          scale={[9, 5, 1]}
          intensity={1.8}
        />
        <Lightformer
          position={[-5, 1, 0]}
          rotation-y={Math.PI / 2}
          scale={[4, 8, 1]}
          intensity={2}
        />
        <Lightformer position={[1, 2, -6]} scale={[10, 2, 1]} intensity={4} />
      </Environment>
      <directionalLight position={[-4, 9, 5]} intensity={2.3} />
      <directionalLight position={[2, 4, -5]} intensity={3.4} color="#d6e2f4" />
      <directionalLight position={[5, 1, 4]} intensity={0.9} />
      <group ref={stack}>
        {layers.map(([name], i) => (
          <group
            key={name}
            onPointerOver={(event) => {
              if (props.chapter !== 1) return;
              event.stopPropagation();
              props.inspect(i);
            }}
            onPointerOut={() => props.inspect(-1)}
          >
            <Plate index={i} top={top} />
          </group>
        ))}
        <instancedMesh
          ref={units}
          args={[undefined, undefined, 16]}
          frustumCulled={false}
        >
          <boxGeometry args={[0.135, 0.19, 0.135]} />
          <meshBasicMaterial toneMapped={false} />
        </instancedMesh>
      </group>
    </>
  );
}
export default function Scene(props: Props) {
  const supported = useMemo(() => {
    try {
      const probe = document.createElement("canvas").getContext("webgl2");
      probe?.getExtension("WEBGL_lose_context")?.loseContext();
      return !!probe;
    } catch {
      return false;
    }
  }, []);
  useEffect(() => {
    if (!supported) props.fail(true);
  }, [supported, props.fail]);
  return supported ? (
    <Canvas
      dpr={[1, 2]}
      frameloop={!props.active ? "never" : props.reduced ? "demand" : "always"}
      gl={{ antialias: true, alpha: true }}
    >
      <World {...props} />
    </Canvas>
  ) : null;
}
