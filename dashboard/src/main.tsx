import "@fontsource-variable/geist";
import "@fontsource-variable/geist-mono";
import "./styles.css";
import {
  Braces,
  ChevronRight,
  FlaskConical,
  LayoutDashboard,
  Menu,
  Moon,
  ReceiptText,
  Settings2,
  Sun,
  UsersRound,
  X,
} from "lucide-react";
import { Dialog } from "radix-ui";
import { LazyMotion, MotionConfig, domAnimation } from "motion/react";
import * as m from "motion/react-m";
import { StrictMode, Suspense, lazy, useLayoutEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  BrowserRouter,
  Link,
  Navigate,
  NavLink,
  Outlet,
  Route,
  Routes,
  useLocation,
} from "react-router-dom";
import { Login } from "./account";
import { demo, usePreferences } from "./state";
import { Button } from "./components/ui/button";
import { Workspace, tools } from "./workspace";
import { identity } from "./api";
import { useReport } from "./report";
import { Load, Mark } from "./ui";

const Overview = lazy(() =>
  import("./overview").then(({ Overview }) => ({ default: Overview })),
);
const Ledger = lazy(() =>
  import("./ledger").then(({ Ledger }) => ({ default: Ledger })),
);
const Playground = lazy(() =>
  import("./playground").then(({ Playground }) => ({ default: Playground })),
);

const navigation = [
  { to: "/", name: "Overview", Icon: LayoutDashboard },
  { to: "/usage", name: "Usage ledger", Icon: ReceiptText },
  { to: "/rag", name: "RAG playground", Icon: FlaskConical },
  ...tools.map(([id, name]) => ({ to: "/" + id, name, Icon: UsersRound })),
  { to: "/settings", name: "Settings", Icon: Settings2 },
];

function Brand() {
  return (
    <Link to="/" className="brand">
      <Mark />
      <span>
        Guardrail<small>Gateway console</small>
      </span>
    </Link>
  );
}
function Navigation({ close }: { close?: () => void }) {
  return (
    <nav className="navigation" aria-label="Primary navigation">
      <span className="nav-label">Workspace</span>
      {navigation
        .filter((item) => item.to !== "/settings")
        .map(({ to, name, Icon }) => (
          <NavLink key={to} to={to} end onClick={close}>
            <Icon size={18} />
            {name}
          </NavLink>
        ))}
      <span className="nav-label nav-config">Configuration</span>
      <NavLink to="/settings" onClick={close}>
        <Settings2 size={18} /> Settings
      </NavLink>
    </nav>
  );
}
function Shell() {
  const { result, retry } = useReport(identity);
  const theme = usePreferences((s) => s.theme);
  const toggle = usePreferences((s) => s.setTheme);

  const location = useLocation();
  const [menu, setMenu] = useState(false);
  const current =
    navigation.find(({ to }) => to === location.pathname)?.name ?? "Console";
  if (result.state === "loading") return <Load />;
  if (result.state === "error")
    return <Button onClick={retry}>Retry connection</Button>;
  const me = result.value;
  const themeLabel = theme === "dark" ? "Use light theme" : "Use dark theme";
  return (
    <div className="shell">
      <a className="skip-link" href="#main-content">
        Skip to content
      </a>
      <aside className="sidebar">
        <Brand />
        <Navigation />
        <div className="sidebar-footer">
          <span className="workspace-avatar">
            <Braces size={17} />
          </span>
          <div>
            <strong>
              {me.organisations.find((o) => o.id === me.tenant_id)?.name}
            </strong>
            <small>{demo ? "Live demo" : "Live session"}</small>
          </div>
        </div>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <Dialog.Root open={menu} onOpenChange={setMenu}>
            <Dialog.Trigger asChild>
              <Button
                variant="ghost"
                className="menu-button icon-button"
                aria-label="Open navigation"
              >
                <Menu size={20} />
              </Button>
            </Dialog.Trigger>
            <Dialog.Portal>
              <Dialog.Overlay className="overlay" />
              <Dialog.Content className="mobile-drawer">
                <div className="mobile-drawer-header">
                  <Dialog.Title>Guardrail</Dialog.Title>
                  <Dialog.Description className="sr-only">
                    Workspace navigation
                  </Dialog.Description>
                  <Dialog.Close asChild>
                    <Button
                      variant="ghost"
                      className="icon-button"
                      aria-label="Close navigation"
                    >
                      <X size={18} />
                    </Button>
                  </Dialog.Close>
                </div>
                <Navigation close={() => setMenu(false)} />
              </Dialog.Content>
            </Dialog.Portal>
          </Dialog.Root>
          <div className="breadcrumbs">
            <span>Workspace</span>
            <ChevronRight size={13} />
            <strong>{current}</strong>
          </div>
          <div className="top-actions">
            <span className="connection">
              <i />
              {demo ? "Live demo" : "Live session"}
            </span>
            <Button
              variant="ghost"
              className="icon-button"
              title={themeLabel}
              aria-label={themeLabel}
              onClick={() => toggle(theme === "dark" ? "light" : "dark")}
            >
              {theme === "dark" ? <Sun size={17} /> : <Moon size={17} />}
            </Button>
          </div>
        </header>
        {demo && (
          <div className="demo-banner">
            <div>
              <Braces size={16} />
              <strong>Live demo</strong>
              <span>Read-only sandbox</span>
            </div>
            <a href="/app/signup">
              Start free <ChevronRight size={13} />
            </a>
          </div>
        )}
        <main className="main" id="main-content" tabIndex={-1}>
          <m.div
            className="page"
            key={location.pathname + (demo ? "-demo" : "-live")}
            initial={{ opacity: 0.82, y: 3 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.18 }}
          >
            <Suspense
              fallback={
                <div className="panel">
                  <Load label={"Loading " + current.toLowerCase()} />
                </div>
              }
            >
              <Outlet context={me} />
            </Suspense>
          </m.div>
        </main>
      </div>
    </div>
  );
}

function App() {
  const theme = usePreferences((s) => s.theme);
  useLayoutEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);
  return (
    <MotionConfig reducedMotion="user">
      <LazyMotion features={domAnimation} strict>
        <BrowserRouter basename={demo ? "/app/demo" : "/app"}>
          <Routes>
            {!demo &&
              ["login", "signup", "forgot", "reset", "verify"].map((path) => (
                <Route key={path} path={path} element={<Login key={path} />} />
              ))}
            <Route element={<Shell />}>
              <Route index element={<Overview />} />
              <Route path="/usage" element={<Ledger />} />
              <Route path="/rag" element={<Playground />} />
              {tools.map(([id, name]) => (
                <Route
                  key={id}
                  path={id}
                  element={<Workspace key={id} id={id} name={name} />}
                />
              ))}
              <Route
                path="/settings"
                element={<Workspace id="settings" name="Settings" />}
              />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Route>
          </Routes>
        </BrowserRouter>
      </LazyMotion>
    </MotionConfig>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
