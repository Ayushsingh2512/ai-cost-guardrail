import "@fontsource-variable/geist";
import "@fontsource-variable/geist-mono";
import "lenis/dist/lenis.css";
import "./style.css";
import {
  Component,
  lazy,
  Suspense,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { createRoot } from "react-dom/client";
import { ArrowDown, ArrowUpRight, Layers3, RotateCcw } from "lucide-react";
import { motion } from "motion/react";
import Lenis from "lenis";
import { layers, num, scenarios, type Pose } from "./story";
const Scene = lazy(() => import("./Scene"));
// TODO: Set VITE_REPO_URL at deployment.
const repo =
  import.meta.env.VITE_REPO_URL ||
  "https://github.com/Ayushsingh2512/ai-cost-guardrail";
const demo = "/app/demo/";
const ids = ["overview", "layers", "inspector", "specs"];
const specs = [
  ["Identity", "Tenant-scoped JWTs"],
  ["Enforcement", "Rate and budget checks"],
  ["Accounting", "Six-decimal costs"],
  ["Audit", "Per-request usage records"],
  ["RAG", "Citations, timings and cost"],
  ["Failures", "429 limit · 502 provider · 504 timeout"],
];
function Repository() {
  return (
    <a href={repo}>
      View on GitHub <ArrowUpRight size={19} />
    </a>
  );
}
class Boundary extends Component<{ children: ReactNode; fail: () => void }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  componentDidCatch() {
    this.props.fail();
  }
  render() {
    return this.state.failed ? null : this.props.children;
  }
}
function Diagram({ chapter, scenario, highlight }: Pose) {
  const stop = chapter === 2 ? scenarios[scenario].layer : 4;
  return (
    <div className="diagram">
      {layers.map(([name], i) => (
        <div key={name} className={i === highlight ? "lit" : ""}>
          <span>
            {num(i)} / {name}
          </span>
          {i <= stop && (
            <i className={stop < 4 && i === stop ? "blocked" : ""} />
          )}
        </div>
      ))}
    </div>
  );
}
function App() {
  const [reduced, setReduced] = useState(
    () => matchMedia("(prefers-reduced-motion: reduce)").matches,
  );
  useEffect(() => {
    const media = matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setReduced(media.matches);
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);
  const [chapter, setChapter] = useState(0),
    [highlight, setHighlight] = useState(-1),
    [scenario, setScenario] = useState(0);
  const [painted, setPainted] = useState(false);
  useEffect(() => {
    const frame = requestAnimationFrame(() =>
      requestAnimationFrame(() => setPainted(true)),
    );
    return () => cancelAnimationFrame(frame);
  }, []);
  const [ready, setReady] = useState(false),
    [failed, setFailed] = useState(false),
    [active, setActive] = useState(true);
  const stage = useRef<HTMLDivElement>(null),
    progress = useRef(0);
  const pose = { chapter, highlight, scenario, reduced },
    result = scenarios[scenario];
  useEffect(() => {
    let intersects = true;
    const update = () => setActive(intersects && !document.hidden);
    const observer = new IntersectionObserver(([entry]) => {
      intersects = entry.isIntersecting;
      update();
    });
    observer.observe(stage.current!);
    document.addEventListener("visibilitychange", update);
    return () => {
      observer.disconnect();
      document.removeEventListener("visibilitychange", update);
    };
  }, []);
  useEffect(() => {
    const sections = ids.map((id) => document.getElementById(id)!);
    function sync() {
      let value = 0;
      for (let i = 1; i < sections.length; i++) {
        const start = sections[i - 1].offsetTop;
        value += Math.min(
          1,
          Math.max(0, (scrollY - start) / (sections[i].offsetTop - start)),
        );
      }
      progress.current = value;
      setChapter(Math.round(value));
    }
    const lenis = reduced
      ? null
      : new Lenis({ autoRaf: true, anchors: true, lerp: 0.115 });
    const resize = new ResizeObserver(sync);
    sections.forEach((section) => resize.observe(section));
    window.addEventListener("scroll", sync, { passive: true });
    sync();
    return () => {
      resize.disconnect();
      lenis?.destroy();
      window.removeEventListener("scroll", sync);
    };
  }, [reduced]);
  return (
    <>
      <header>
        <a href="#overview" className="brand">
          <Layers3 size={25} />
          AI Cost Guardrail
        </a>
        <nav>
          {ids.slice(1).map((id, i) => (
            <a
              key={id}
              href={"#" + id}
              aria-current={chapter === i + 1 ? "location" : undefined}
            >
              {id}
            </a>
          ))}
        </nav>
        <div className="entry">
          <a href="/pricing/">Pricing</a>
          <a href="/docs/">Docs</a>
          <a className="repo" href="/app/login">
            Sign in
          </a>
        </div>
      </header>
      <div
        className="stage"
        ref={stage}
        aria-hidden="true"
        data-inspect={chapter === 1}
      >
        <div className="gridlines" />
        <div className="frame">
          <i />
          <i />
          <i />
          <i />
        </div>
        {painted && !failed && (
          <Boundary fail={() => setFailed(true)}>
            <Suspense fallback={null}>
              <Scene
                {...pose}
                progress={progress}
                active={active}
                inspect={setHighlight}
                ready={setReady}
                fail={setFailed}
              />
            </Suspense>
          </Boundary>
        )}
        {failed && <Diagram {...pose} />}
        {!failed && (
          <div className={"loading " + (ready ? "done" : "")}>
            Preparing gateway…
          </div>
        )}
        <div className="caption">
          <span>
            FIG. {num(chapter)} &nbsp; / &nbsp;{" "}
            {
              ["REQUEST PATH", "GATEWAY LAYERS", "REQUEST TRACE", "GATEWAY"][
                chapter
              ]
            }
          </span>
          <span
            className={chapter === 2 && result.http !== 200 ? "blocked" : ""}
          >
            {chapter === 2 ? "HTTP " + result.http : "05 LAYERS"}
          </span>
        </div>
      </div>
      <main>
        <section id="overview">
          <div>
            <div className="eyebrow">
              <span className="signal" />
              Open-source LLM gateway
            </div>
            <h1>
              Every AI call,
              <br />
              <span>under control.</span>
            </h1>
            <p>
              One FastAPI gateway checks identity, rate limits and budget before
              your app spends a cent on an LLM call.
            </p>
            <div className="actions">
              <a className="primary" href="/app/signup">
                Start free <ArrowUpRight size={17} />
              </a>
              <Repository />
              <a href="#layers">
                Open the stack <ArrowDown size={16} />
              </a>
            </div>
          </div>
        </section>
        <section id="layers">
          <div>
            <div className="eyebrow">Inside the gateway</div>
            <h2>
              Five layers. <br />
              One request.
            </h2>
            <div className="layers" onMouseLeave={() => setHighlight(-1)}>
              {layers.map(([name, desc], i) => (
                <button
                  key={name}
                  onMouseEnter={() => setHighlight(i)}
                  onFocus={() => setHighlight(i)}
                  onBlur={() => setHighlight(-1)}
                  onClick={() => setHighlight(i)}
                  aria-pressed={highlight === i}
                >
                  <span>{num(i)}</span>
                  <div>
                    <strong>{name}</strong>
                    <small>{desc}</small>
                  </div>
                </button>
              ))}
            </div>
          </div>
        </section>
        <section id="inspector">
          <div>
            <div className="eyebrow">Request inspector</div>
            <h2>Trace a call.</h2>
            <div role="group" aria-label="Request scenario" className="options">
              {scenarios.map(({ name }, i) => (
                <button
                  key={name}
                  aria-pressed={scenario === i}
                  onClick={() => setScenario(i)}
                >
                  {name}
                </button>
              ))}
            </div>
            <div aria-live="polite" aria-atomic="true">
              <motion.div
                key={scenario}
                initial={reduced ? false : { opacity: 0.4, y: 4 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.22 }}
              >
                <dl className={result.http === 200 ? "" : "reject"}>
                  <div>
                    <dt>Status</dt>
                    <dd>
                      {result.status} · HTTP {result.http}
                    </dd>
                  </div>
                  <div>
                    <dt>Decision</dt>
                    <dd>
                      {num(result.layer)} / {layers[result.layer][0]}
                    </dd>
                  </div>
                </dl>
                <p className="detail">{result.detail}</p>
              </motion.div>
            </div>
          </div>
        </section>
        <section id="specs">
          <div>
            <div className="eyebrow">Gateway specs</div>
            <h2>
              From identity <br />
              to audit.
            </h2>
            <dl className="specs">
              {specs.map(([label, value]) => (
                <div key={label}>
                  <dt>{label}</dt>
                  <dd>{value}</dd>
                </div>
              ))}
            </dl>
            <div className="actions">
              <a className="primary" href="/app/signup">
                Start free <ArrowUpRight size={17} />
              </a>
              <Repository />
              {demo && (
                <a href={demo}>
                  Live demo <ArrowUpRight size={16} />
                </a>
              )}
            </div>
            <div className="directory">
              {[
                "pricing",
                "docs",
                "about",
                "contact",
                "changelog",
                "status",
                "security",
                "terms",
                "privacy",
                "acceptable",
                "dpa",
              ].map((page) => (
                <a key={page} href={"/" + page + "/"}>
                  {page === "acceptable"
                    ? "Acceptable use"
                    : page === "dpa"
                      ? "DPA"
                      : page}
                </a>
              ))}
            </div>
          </div>
        </section>
      </main>
      <footer>
        <a href={"#" + ids[(chapter + 1) % 4]}>
          {chapter === 3 ? <RotateCcw size={14} /> : <ArrowDown size={15} />}{" "}
          {chapter === 3 ? "Back to top" : "Scroll to explore"}
        </a>
        <div className="rail">
          {ids.map((id, i) => (
            <a
              key={id}
              aria-label={id}
              href={"#" + id}
              aria-current={i === chapter ? "step" : undefined}
            />
          ))}
        </div>
        <span>{num(chapter)} / 04</span>
      </footer>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
