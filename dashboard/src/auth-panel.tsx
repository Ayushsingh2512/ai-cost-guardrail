import { useEffect, useRef, type RefObject } from "react";
import { layers } from "../../shared/slabs";
import { usePreferences } from "./state";

export type Reaction = {
  focused: boolean;
  failed: number;
  success: number;
  ready: boolean;
};

function StaticStack() {
  return (
    <svg
      className="still"
      viewBox="0 0 600 660"
      aria-hidden="true"
      focusable="false"
    >
      <defs>
        <linearGradient id="plate" x2="1" y2=".8">
          <stop stopColor="var(--steel-a)" />
          <stop offset="1" stopColor="var(--steel-b)" />
        </linearGradient>
        <linearGradient id="edge">
          <stop stopColor="var(--rim)" />
          <stop offset=".7" stopColor="var(--metal)" />
          <stop offset="1" stopColor="var(--rim)" />
        </linearGradient>
        <radialGradient id="aura">
          <stop stopColor="#ff6f33" stopOpacity=".65" />
          <stop offset="1" stopColor="#ff6f33" stopOpacity="0" />
        </radialGradient>
        <g id="unit">
          <circle r="25" fill="url(#aura)" />
          <path fill="#ff742e" d="M-6-4 0-7 6-4V4L0 7-6 4Z" />
          <path fill="#ffd1a8" d="M-6-4 0-7 6-4 0-1Z" />
        </g>
      </defs>
      {[115, 300, 485].map((x, i) => (
        <g key={x}>
          <path
            stroke="#ff743b"
            strokeOpacity=".48"
            strokeDasharray="3 6"
            d={`M${x} 25v600`}
          />
          <use href="#unit" x={x} y={i === 1 ? 44 : 120} />
        </g>
      ))}
      {layers
        .map(([name], i) => (
          <g key={name} transform={`translate(300 ${155 + i * 87})`}>
            <path
              fill="var(--metal)"
              stroke="var(--rim)"
              d="M-229-9v29q0 5 8 8L60 114q8 3 16-1l146-78q7-4 7-10V-4Z"
            />
            <path
              fill="url(#edge)"
              d="M-229-8v28q0 5 8 8L60 114q7 3 11 0V84Z"
            />
            <path
              d="M-222 20 63 108q5 2 11-1l148-80"
              fill="none"
              stroke={i === 0 ? "#ff763d" : "#121315"}
              strokeWidth="3"
            />
            <path
              d="M-223-16-76-94q7-4 15-2L222-9q14 5 0 12L76 82q-7 4-17 1L-222-4q-14-5-1-12Z"
              fill="url(#plate)"
              stroke="var(--shine)"
              strokeWidth="1.6"
            />
            <g transform="matrix(.94 .29 -.75 .4 -65 -96)">
              <rect
                x="13"
                y="13"
                width="285"
                height="181"
                rx="8"
                fill="none"
                stroke="var(--shine)"
              />
              {[25, 285].flatMap((x) =>
                [25, 181].map((y) => (
                  <circle
                    key={x + y}
                    cx={x}
                    cy={y}
                    r="4.5"
                    fill="#303238"
                    stroke="#a4a6aa"
                  />
                )),
              )}
              {[
                40, 50, 60, 70, 80, 90, 100, 110, 120, 130, 140, 150, 160, 170,
                180, 190, 200, 210, 220, 230, 240, 250, 260,
              ].map((x) => (
                <path
                  key={x}
                  stroke="var(--shine)"
                  d={`M${x} 20v${x % 50 ? 4 : 10}`}
                />
              ))}
              <g
                transform="translate(155 104) scale(4.8) translate(-12 -12)"
                fill="none"
                stroke="#ff773c"
                strokeWidth="1.7"
                strokeLinejoin="round"
              >
                <path d="M12 2 3 6v6c0 5 5 8 9 10 4-2 9-5 9-10V6Z" />
                <path d="m8 12 3 3 5-6" />
              </g>
            </g>
            <g
              transform="matrix(1 .31 0 1 -213 15)"
              fill="var(--ink)"
              fontSize="14"
              fontFamily="Geist Mono Variable,monospace"
            >
              <text>{name.toUpperCase()}</text>
              {[0, 1, 2, 3, 4, 5, 6].map((n) => (
                <rect
                  key={n}
                  width={n % 3 ? 2 : 4}
                  height="10"
                  x={224 + 5 * n}
                  y="-10"
                />
              ))}
            </g>
            <g transform="matrix(1 -.53 0 1 96 88)">
              <rect width="105" height="5" rx="2" fill="#131416" />
              <rect
                width={i === 0 ? 105 : 21}
                height="5"
                rx="2"
                fill="#ff793c"
              />
            </g>
            <use href="#unit" x="-150" y="-44" />
            <use href="#unit" x="146" y="-40" />
          </g>
        ))
        .reverse()}
      <use href="#unit" x="300" y="629" />
    </svg>
  );
}

export function AuthPanel({ reaction }: { reaction: RefObject<Reaction> }) {
  const holder = useRef<HTMLDivElement>(null);
  const theme = usePreferences((s) => s.theme);
  useEffect(() => {
    const node = holder.current!;
    const motion = matchMedia(
      "(min-width:1024px) and (prefers-reduced-motion:no-preference)",
    );
    const device = navigator as Navigator & {
      deviceMemory?: number;
      connection?: { saveData?: boolean };
    };
    let cancel = () => {};
    function configure() {
      cancel();
      if (
        !motion.matches ||
        device.connection?.saveData ||
        (device.deviceMemory ?? 8) < 4 ||
        (device.hardwareConcurrency || 8) < 4
      )
        return;
      let disposed = false,
        stop: (() => void) | undefined,
        timer = 0,
        frame = 0,
        idle = 0;
      async function start() {
        try {
          if (disposed || document.hidden) return;
          const canvas = document.createElement("canvas");
          const gl = canvas.getContext("webgl2", {
            alpha: true,
            antialias: true,
            powerPreference: "low-power",
            failIfMajorPerformanceCaveat: true,
          });
          if (!gl) return;
          // Some browsers allow software WebGL even with the caveat flag.
          // Keep the static stack instead of competing with the form for CPU.
          const info = gl.getExtension("WEBGL_debug_renderer_info");
          const renderer = gl.getParameter(
            info?.UNMASKED_RENDERER_WEBGL ?? gl.RENDERER,
          );
          if (
            /swiftshader|llvmpipe|softpipe|software rasterizer|microsoft basic render/i.test(
              renderer,
            )
          ) {
            gl.getExtension("WEBGL_lose_context")?.loseContext();
            return;
          }
          const { mount } = await import("./auth-scene").catch((error) => {
            gl.getExtension("WEBGL_lose_context")?.loseContext();
            throw error;
          });
          if (disposed) gl.getExtension("WEBGL_lose_context")?.loseContext();
          else
            stop = mount(node, canvas, gl, reaction.current, theme === "light");
        } catch {
          if (!disposed) {
            node.replaceChildren();
            reaction.current.ready = false;
          }
        }
      }
      function engage() {
        if (frame || document.hidden) return;
        frame = requestAnimationFrame(() => {
          if (typeof window.requestIdleCallback === "function")
            idle = window.requestIdleCallback(start);
          else timer = window.setTimeout(start, 80);
        });
      }
      window.addEventListener("pointermove", engage, { passive: true });
      window.addEventListener("focusin", engage);
      if (document.activeElement instanceof HTMLInputElement) engage();
      cancel = () => {
        disposed = true;
        window.removeEventListener("pointermove", engage);
        window.removeEventListener("focusin", engage);
        if (idle) window.cancelIdleCallback(idle);
        cancelAnimationFrame(frame);
        clearTimeout(timer);
        stop?.();
      };
    }
    configure();
    motion.addEventListener("change", configure);
    return () => {
      cancel();
      motion.removeEventListener("change", configure);
    };
  }, [theme, reaction]);
  return (
    <aside className="auth-visual">
      <div className="auth-stage" aria-hidden="true">
        <StaticStack />
        <div className="live-stack" ref={holder} />
      </div>
      <p className="auth-caption mono">
        Every gateway request is authenticated,
        <br /> rate limited, and budget-checked.
      </p>
      <span className="sr-only">
        Request stages: {layers.map((l) => l[0]).join(", ")}.
      </span>
    </aside>
  );
}
