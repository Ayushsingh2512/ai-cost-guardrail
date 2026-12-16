import "@fontsource-variable/geist";
import "@fontsource-variable/geist-mono";
import "./styles.css";
import { StrictMode, Suspense, lazy, useLayoutEffect } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Login } from "./account";
import { demo, usePreferences } from "./state";
const ConsoleShell = lazy(() => import("./console-shell"));
function App() {
  const theme = usePreferences((s) => s.theme);
  useLayoutEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);
  return (
    <BrowserRouter basename={demo ? "/app/demo" : "/app"}>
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
    </BrowserRouter>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
