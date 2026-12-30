import "@fontsource-variable/geist";
import "@fontsource-variable/geist-mono";
import "./styles.css";
import { StrictMode, Suspense, lazy, useLayoutEffect } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, HashRouter, Route, Routes } from "react-router-dom";
import { Login } from "./account";
import { demo, publicDemo, usePreferences } from "./state";
const ConsoleShell = lazy(() => import("./console-shell"));
const Router = publicDemo ? HashRouter : BrowserRouter;
function App() {
  const theme = usePreferences((s) => s.theme);
  useLayoutEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);
  return (
    <Router basename={publicDemo ? undefined : demo ? "/app/demo" : "/app"}>
      <Routes>
        {!demo &&
          ["login", "signup", "forgot", "reset", "verify"].map((path) => (
            <Route key={path} path={path} element={<Login key={path} />} />
          ))}
        <Route
          path="*"
          element={
            <Suspense fallback={null}>
              <ConsoleShell />
            </Suspense>
          }
        />
      </Routes>
    </Router>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
