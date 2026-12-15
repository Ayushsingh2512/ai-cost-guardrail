import { useState, type FormEvent } from "react";
import { Link, useLocation } from "react-router-dom";
import { api, describeError } from "./api";
import { Button } from "./components/ui/button";
import { Mark, ErrorBox } from "./ui";
import { usePreferences } from "./state";
const titles: Record<string, string> = {
  login: "Sign in",
  signup: "Create account",
  forgot: "Forgot password",
  reset: "Reset password",
  verify: "Verify email",
};
export function Theme() {
  const { theme, setTheme } = usePreferences();
  return (
    <Button onClick={() => setTheme(theme === "dark" ? "light" : "dark")}>
      {theme === "dark" ? "Light" : "Dark"} theme
    </Button>
  );
}
export function Login() {
  const { pathname, hash, search } = useLocation();
  const mode = pathname.slice(1);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState(
    search.includes("expired") ? "Your session expired. Sign in again." : "",
  );
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
    const data = Object.fromEntries(new FormData(e.currentTarget));
    try {
      const response = await api.post("/auth/" + mode, data);
      if (mode === "verify" || mode === "login")
        location.replace("/app/" + (mode === "verify" ? "onboarding" : ""));
      else setMessage(response.data.message);
    } catch (err) {
      setError(describeError(err).text);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="login-page">
      <header className="login-top">
        <a className="brand" href="/">
          <Mark />
          Guardrail
        </a>
        <Theme />
      </header>
      <main className="login-main">
        <div className="login-intro">
          <h1>{titles[mode]}</h1>
        </div>
        <section className="panel login-panel">
          {message ? (
            <div role="status">{message}</div>
          ) : (
            <form onSubmit={submit}>
              {["login", "signup", "forgot"].includes(mode) && (
                <label className="field">
                  Email
                  <input
                    required
                    autoComplete="email"
                    type="email"
                    name="email"
                  />
                </label>
              )}
              {["reset", "verify"].includes(mode) && (
                <input type="hidden" name="token" value={hash.slice(1)} />
              )}
              {["signup", "login", "reset"].includes(mode) && (
                <label className="field">
                  Password
                  <input
                    type="password"
                    autoComplete={
                      mode === "login" ? "current-password" : "new-password"
                    }
                    required
                    name="password"
                    minLength={12}
                    maxLength={256}
                  />
                  <small>At least 12 characters</small>
                </label>
              )}
              {error && <ErrorBox error={{ text: error, offline: false }} />}
              <Button type="submit" variant="primary" disabled={busy}>
                {busy ? "Working…" : titles[mode]}
              </Button>
            </form>
          )}
          <div className="login-demo grid gap-3">
            {["login", "signup"].includes(mode) && (
              <a className="button button-secondary" href="/api/auth/github">
                Continue with GitHub
              </a>
            )}
            {mode === "login" ? (
              <>
                <Link className="link" to="/signup">
                  Create account
                </Link>
                <Link to="/forgot">Forgot password?</Link>
                <a href="/app/demo/">Live demo</a>
              </>
            ) : (
              <Link className="link" to="/login">
                Sign in
              </Link>
            )}
          </div>
        </section>
      </main>
    </div>
  );
}
