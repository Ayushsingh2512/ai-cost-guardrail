import * as T from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { lanes, layers, slabArtwork } from "../../shared/slabs";
import type { Reaction } from "./auth-panel";

export function mount(
  host: HTMLElement,
  canvas: HTMLCanvasElement,
  gl: WebGL2RenderingContext,
  state: Reaction,
  light: boolean,
) {
  const renderer = new T.WebGLRenderer({
    canvas,
    context: gl,
    alpha: true,
    antialias: true,
  });
  const scene = new T.Scene();
  const camera = new T.OrthographicCamera(-4.1, 4.1, 4.51, -4.51, 0.1, 60);
  const group = new T.Group();
  scene.add(group);
  let raf = 0,
    done = false,
    visible = true,
    last = 0,
    seconds = 0;
  const pointer = new T.Vector2();
  const move = (event: PointerEvent) => {
    if (event.pointerType === "mouse")
      pointer.set(
        event.clientX / innerWidth - 0.5,
        event.clientY / innerHeight - 0.5,
      );
  };
  const observer = new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    wake();
  });
  const resize = new ResizeObserver(() => wake());
  function stop() {
    if (done) return;
    done = true;
    state.ready = false;
    cancelAnimationFrame(raf);
    observer.disconnect();
    resize.disconnect();
    window.removeEventListener("pointermove", move);
    document.removeEventListener("visibilitychange", wake);
    canvas.removeEventListener("webglcontextlost", stop);
    canvas.remove();
    const assets = new Set<T.Material | T.BufferGeometry | T.Texture>();
    scene.traverse((obj) => {
      if (obj instanceof T.Mesh) {
        assets.add(obj.geometry);
        assets.add(obj.material);
        if (obj.material.map) assets.add(obj.material.map);
      }
    });
    assets.forEach((a) => a.dispose());
    renderer.dispose();
    renderer.forceContextLoss();
  }
  function wake() {
    cancelAnimationFrame(raf);
    if (!done && visible && !document.hidden)
      raf = requestAnimationFrame(render);
  }
  function mesh<G extends T.BufferGeometry, M extends T.Material>(
    geometry: G,
    material: M,
    x: number,
    y: number,
    z: number,
  ) {
    const obj = new T.Mesh(geometry, material);
    obj.position.set(x, y, z);
    group.add(obj);
    return obj;
  }
  function art(
    c: HTMLCanvasElement,
    w: number,
    h: number,
    x: number,
    y: number,
    z: number,
  ) {
    const tex = new T.CanvasTexture(c);
    tex.colorSpace = T.SRGBColorSpace;
    tex.anisotropy = 4;
    return mesh(
      new T.PlaneGeometry(w, h),
      new T.MeshBasicMaterial({
        map: tex,
        transparent: true,
        depthWrite: false,
      }),
      x,
      y,
      z,
    );
  }
  const plate = new T.MeshStandardMaterial({
    color: light ? 0xc8cdd5 : 0x464951,
    metalness: 0.18,
    roughness: 0.41,
  });
  const auth = plate.clone();
  auth.emissiveIntensity = 0;
  const orange = new T.MeshBasicMaterial({ color: 0xff7836 });
  const underside = new T.MeshStandardMaterial({
    color: light ? 0x767d85 : 0x16171b,
  });
  const units: T.Mesh<T.BoxGeometry, T.MeshBasicMaterial>[] = [];
  const halo: T.Mesh[] = [];
  const depth = 1.17;
  try {
    renderer.setPixelRatio(Math.min(1.5, devicePixelRatio));
    scene.add(new T.HemisphereLight(0xf5f7ff, 0x686970, 1.24));
    const key = new T.DirectionalLight(0xfff9f5, 2.35);
    key.position.set(-4, 6, 3);
    scene.add(key);
    const rim = new T.DirectionalLight(0xcedfff, 1.8);
    rim.position.set(3, 3, -6);
    scene.add(rim);
    const body = new RoundedBoxGeometry(5.12, 0.39, 3.2, 3, 0.085);
    const base = new RoundedBoxGeometry(5, 0.087, 3.08, 2, 0.04);
    layers.forEach(([name], i) => {
      const y = (2 - i) * depth;
      mesh(body, i ? plate : auth, 0, y, 0);
      mesh(base, underside, 0, y - 0.21, 0);
      if (!i)
        mesh(
          new RoundedBoxGeometry(5.05, 0.036, 3.14, 2, 0.018),
          orange,
          0,
          y - 0.197,
          0,
        );
      const face = slabArtwork();
      const ctx = face.getContext("2d")!;
      if (!i) {
        ctx.clearRect(319, 84, 390, 470);
        ctx.lineWidth = 18;
        ctx.strokeStyle = light ? "#bd3d08" : "#ff8347";
        ctx.lineJoin = "round";
        ctx.lineCap = "round";
        ctx.stroke(
          new Path2D(
            "M512 159 L650 217 V310 Q650 416 512 477 Q374 416 374 310 V217Z M452 304 L496 348 L574 264",
          ),
        );
      }
      const lid = art(face, 5.12, 3.2, 0, y + 0.197, 0);
      lid.rotation.x = -Math.PI / 2;
      const label = slabArtwork(name.toUpperCase());
      if (light) {
        const c = label.getContext("2d")!;
        c.globalCompositeOperation = "source-in";
        c.fillStyle = "#1b1d20";
        c.fillRect(0, 0, 1024, 64);
      }
      art(label, 4.84, 0.326, 0, y, 1.602);
      mesh(new T.BoxGeometry(0.016, 0.068, 2.6), underside, 2.563, y, 0);
      mesh(
        new T.BoxGeometry(0.019, 0.052, i ? 0.38 : 2.58),
        orange,
        2.566,
        y,
        i ? 1.1 : 0,
      );
    });
    const glow = document.createElement("canvas");
    glow.width = glow.height = 64;
    const ctx = glow.getContext("2d")!;
    const gradient = ctx.createRadialGradient(32, 32, 0, 32, 32, 32);
    gradient.addColorStop(0, "#ff813bbe");
    gradient.addColorStop(1, "#ff661000");
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, 64, 64);
    for (const [x, z] of lanes) {
      mesh(
        new T.CylinderGeometry(0.008, 0.008, 7.9, 6),
        new T.MeshBasicMaterial({
          color: 0xff8442,
          transparent: true,
          opacity: 0.4,
        }),
        x,
        0,
        z,
      );
      const unit = mesh(
        new T.BoxGeometry(0.142, 0.142, 0.142),
        new T.MeshBasicMaterial({ color: 0xff843d }),
        x,
        0,
        z,
      );
      units.push(unit);
      halo.push(art(glow, 0.86, 0.86, x, 0, z));
    }
    canvas.setAttribute("aria-hidden", "true");
    canvas.addEventListener("webglcontextlost", stop);
    window.addEventListener("pointermove", move);
    document.addEventListener("visibilitychange", wake);
    resize.observe(host);
    observer.observe(host);
    wake();
  } catch {
    stop();
  }
  function render(now: number) {
    if (done || !visible || document.hidden) return;
    if (now - last < 32) {
      wake();
      return;
    }
    try {
      if (gl.isContextLost()) {
        stop();
        return;
      }
      const dt = Math.min(0.065, (now - last) / 1000);
      seconds += dt;
      last = now;
      if (
        canvas.width !== Math.floor(host.clientWidth * renderer.getPixelRatio())
      )
        renderer.setSize(host.clientWidth, host.clientHeight, false);
      group.rotation.y = T.MathUtils.damp(
        group.rotation.y,
        -pointer.x * 0.12,
        5,
        dt,
      );
      group.position.y = Math.sin(seconds * 0.65) * 0.032;
      camera.position.setFromSphericalCoords(13, 1.14 + pointer.y * 0.08, 0.57);
      camera.lookAt(0, 0, 0);
      const failed = state.failed > 0 && now - state.failed < 1050;
      const success = state.success > 0;
      auth.emissive.setHex(0xff5a13);
      auth.emissiveIntensity = T.MathUtils.damp(
        auth.emissiveIntensity,
        failed ? 0.28 : state.focused ? 0.15 : 0,
        10,
        dt,
      );
      units.forEach((unit, i) => {
        const signal = i === 2 && (failed || success);
        let y = 3.95 - ((seconds * 0.47 + i * 3.21) % 7.9);
        if (signal)
          y = success
            ? 3.95 - 7.9 * Math.min(1, (now - state.success) / 292)
            : 2 * depth + 0.31;
        unit.scale.setScalar(signal ? 1.8 : 1);
        // Keep the passing unit visible through the narrow gap at each leading edge.
        if (i === 2) {
          unit.position.z = halo[i].position.z = success ? 1.76 : lanes[i][1];
        }
        unit.material.color.setHex(
          signal ? 0xff621c : i % 2 ? 0xff8844 : light ? 0x555960 : 0xffddb1,
        );
        unit.position.y = y;
        halo[i].position.y = y;
        halo[i].quaternion.copy(camera.quaternion);
        halo[i].scale.setScalar(signal ? 1.7 : 1);
      });
      renderer.render(scene, camera);
      if (!canvas.isConnected) {
        host.append(canvas);
        state.ready = true;
      }
      wake();
    } catch {
      stop();
    }
  }
  return stop;
}
