import { useRef, useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import axios from "axios";
import {
  ArrowRight,
  CircleCheck,
  Circle,
  Eye,
  EyeOff,
  LockKeyhole,
  Mail,
  Moon,
  Sun,
  MonitorPlay,
  LoaderCircle,
} from "lucide-react";
import { api, describeError } from "./api";
import { Mark } from "./mark";
import { usePreferences } from "./state";
import { AuthPanel, type Reaction } from "./auth-panel";
import {
  Captcha,
  CodeField,
  Resend,
  markSent,
  useAuthConfig,
} from "./verification";
import "./auth.css";

const pages: Record<string, [string, string]> = {
  login: ["Sign in", "Manage your AI gateway, usage, and budgets."],
  signup: [
    "Create account",
    "Set up your workspace to track and limit AI spend.",
  ],
  forgot: [
    "Forgot password",
    "Enter your email to request a password reset code.",
  ],
  reset: ["Reset password", "Choose a new password for your account."],
  verify: [
    "Verify email",
    "Confirm your email to finish setting up your account.",
  ],
};

export function Theme({ compact = false }: { compact?: boolean }) {
  const { theme, setTheme } = usePreferences();
  const dark = theme === "dark";
  const label = dark ? "Light theme" : "Dark theme";
  return (
    <button
      type="button"
      className={compact ? "button auth-theme" : "button button-secondary"}
      aria-label={label}
      title={label}
      onClick={() => setTheme(dark ? "light" : "dark")}
    >
      {compact ? dark ? <Sun size={19} /> : <Moon size={19} /> : label}
    </button>
  );
}

function validation(field: HTMLInputElement) {
  if (field.validity.valid) return "";
  if (field.name === "token") return "Enter the six-digit code.";
  if (field.name === "email")
    return field.validity.valueMissing
      ? "Enter your email address."
      : "Enter a valid email address.";
  return field.validity.valueMissing
    ? "Enter your password."
    : "Use at least 12 characters.";
}

function githubMark() {
  return (
    <svg
      viewBox="0 0 16 16"
      width="19"
      height="19"
      fill="currentColor"
      aria-hidden="true"
    >
      <path d="M8 0C3.58 0 0 3.58 0 8a8 8 0 0 0 5.47 7.59c.4.07.55-.17.55-.38v-1.49c-2.23.49-2.7-.95-2.7-.95-.36-.93-.89-1.17-.89-1.17-.73-.5.05-.49.05-.49.81.06 1.23.83 1.23.83.72 1.23 1.88.88 2.34.67.07-.52.28-.88.51-1.08-1.78-.2-3.65-.89-3.65-3.96 0-.87.31-1.59.82-2.15-.08-.2-.35-1.02.08-2.12 0 0 .67-.21 2.2.82A7.7 7.7 0 0 1 8 3.85c.68 0 1.36.09 2 .27 1.53-1.03 2.2-.82 2.2-.82.43 1.1.16 1.92.08 2.12.51.56.82 1.28.82 2.15 0 3.08-1.87 3.75-3.66 3.95.29.25.55.74.55 1.49v2.2c0 .21.14.46.55.38A8 8 0 0 0 16 8c0-4.42-3.58-8-8-8Z" />
    </svg>
  );
}

export function Login() {
  const { pathname, search } = useLocation();
  const navigate = useNavigate();
  const config = useAuthConfig();
  const [captchaVersion, setCaptchaVersion] = useState(0);
  const providerError: Record<string, string> = {
    denied: "Sign-in was cancelled. Try again when ready.",
    unverified: "Your provider must confirm a verified primary email first.",
    unavailable:
      "Provider sign-in is unavailable. Try again or sign in with email.",
    link: "Use your original sign-in method, then link this provider in Settings.",
  };
  const mode = pathname.slice(1);
  const [title, subtitle] =
    pages[mode.toLowerCase().replace(/\/$/, "")] ?? pages.login;
  const login = mode === "login",
    signup = mode === "signup";
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState(
    search.includes("expired")
      ? "Your session expired. Sign in again."
      : (providerError[new URLSearchParams(search).get("oauth") ?? ""] ?? ""),
  );
  const [offline, setOffline] = useState(false);
  const [shown, setShown] = useState(false);
  const [met, setMet] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const reaction = useRef<Reaction>({
    focused: false,
    failed: 0,
    success: 0,
    ready: false,
  });

  function check(input: HTMLInputElement) {
    setErrors((previous) => ({ ...previous, [input.name]: validation(input) }));
  }
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    if (busy) return;
    if (!form.checkValidity()) {
      for (const field of form.querySelectorAll("input:invalid"))
        check(field as HTMLInputElement);
      if (
        !form.elements.namedItem("token") ||
        form.querySelector("#otp:invalid") === null
      )
        setError("");
      else setError("Enter the six-digit code.");
      form.querySelector<HTMLInputElement>("input:invalid")?.focus();
      return;
    }
    setBusy(true);
    setError("");
    setOffline(false);
    const data = Object.fromEntries(new FormData(form));
    try {
      const response = await api.post("/auth/" + mode, data);
      if (signup || mode === "forgot") {
        markSent(config?.cooldown);
        // Both code screens are already loaded. Avoid a second document load.
        navigate(signup ? "/verify" : "/reset", { replace: true });
        return;
      }
      if (mode === "verify" || login) {
        if (login && reaction.current.ready) {
          reaction.current.success = performance.now();
          await new Promise((resolve) => setTimeout(resolve, 320));
        }
        location.replace("/app/" + (mode === "verify" ? "onboarding" : ""));
        return;
      }
      setMessage(response.data.message);
    } catch (err) {
      setCaptchaVersion((v) => v + 1);
      const failure = describeError(err);
      let text = failure.text;
      if (axios.isAxiosError(err)) {
        const status = err.response?.status;
        const retry = err.response?.headers["retry-after"];
        if (status === 429) {
          const hint = err.response?.data?.detail;
          if (retry && /^\d+$/.test(retry))
            text += " Try again in " + retry + " seconds.";
          else if (
            typeof hint === "string" &&
            /^Try again in \d+ (minutes|seconds)\.?$/i.test(hint)
          )
            text = "Rate limit reached. " + hint;
        }
        if (login && status === 401)
          text += " If you just signed up, verify your email first.";
      }
      if (mode === "verify" || mode === "reset") {
        const field = form.querySelector<HTMLInputElement>("#otp");
        if (field && !failure.offline) {
          field.value = "";
          field.focus();
        }
      }
      if (login) reaction.current.failed = performance.now();
      setError(text);
      setOffline(failure.offline);
    }
    setBusy(false);
  }
  return (
    <div className="auth">
      <main className="auth-main">
        <div className="auth-content">
          <h1>{title}</h1>
          {signup && config?.signup === false ? (
            <p role="status" className="auth-status">
              Registration is closed.{" "}
              <a className="link" href="/app/demo/">
                Try the live demo
              </a>
            </p>
          ) : message ? (
            <p className="auth-status" role="status">
              {message}
            </p>
          ) : (
            <>
              <p className="auth-sub">
                {mode === "verify" || mode === "reset"
                  ? "Check your email. If the address is eligible, a code was sent."
                  : subtitle}
              </p>
              <form noValidate onSubmit={submit}>
                {(login || signup || mode === "forgot") && (
                  <div>
                    <label htmlFor="email">Email</label>
                    <div className="auth-control">
                      <Mail size={18} />
                      <input
                        id="email"
                        name="email"
                        type="email"
                        placeholder="you@company.com"
                        autoComplete="email"
                        required
                        aria-invalid={!!errors.email}
                        aria-describedby={
                          errors.email ? "email-error" : undefined
                        }
                        onFocus={() => (reaction.current.focused = true)}
                        onBlur={(e) => {
                          reaction.current.focused = false;
                          check(e.currentTarget);
                        }}
                        onInput={() =>
                          errors.email && setErrors({ ...errors, email: "" })
                        }
                      />
                    </div>
                    {errors.email && (
                      <p role="alert" id="email-error">
                        {errors.email}
                      </p>
                    )}
                  </div>
                )}
                {["reset", "verify"].includes(mode) && (
                  <CodeField auto={mode === "verify"} />
                )}
                {(login || signup || mode === "reset") && (
                  <div>
                    <label htmlFor="password">Password</label>
                    <div className="auth-control">
                      <LockKeyhole size={18} />
                      <input
                        id="password"
                        name="password"
                        type={shown ? "text" : "password"}
                        autoComplete={
                          login ? "current-password" : "new-password"
                        }
                        placeholder={
                          login ? "Enter your password" : "Create a password"
                        }
                        required
                        minLength={12}
                        maxLength={256}
                        aria-invalid={!!errors.password}
                        aria-describedby={
                          errors.password ? "password-error" : "password-hint"
                        }
                        onBlur={(e) => check(e.currentTarget)}
                        onInput={(e) => {
                          setMet(e.currentTarget.value.length >= 12);
                          if (errors.password)
                            setErrors({ ...errors, password: "" });
                        }}
                      />
                      <button
                        type="button"
                        aria-label={shown ? "Hide password" : "Show password"}
                        onClick={() => setShown(!shown)}
                      >
                        {shown ? <EyeOff size={18} /> : <Eye size={18} />}
                      </button>
                    </div>
                    {errors.password ? (
                      <p role="alert" id="password-error">
                        {errors.password}
                      </p>
                    ) : (
                      <p
                        className="auth-hint"
                        id="password-hint"
                        data-met={signup && met}
                        aria-live="polite"
                      >
                        {signup &&
                          (met ? (
                            <CircleCheck size={15} />
                          ) : (
                            <Circle size={13} />
                          ))}
                        {signup && met && (
                          <span className="sr-only">Requirement met. </span>
                        )}
                        At least 12 characters
                      </p>
                    )}
                  </div>
                )}
                {(signup || mode === "forgot") && (
                  <Captcha key={captchaVersion} sitekey={config?.captcha} />
                )}
                {error && (
                  <div role="alert">
                    {error} {offline && <button type="submit">Retry</button>}
                  </div>
                )}
                <button
                  className="auth-action auth-primary"
                  type="submit"
                  disabled={busy}
                >
                  {busy ? (
                    <>
                      <LoaderCircle className="auth-spinner" size={18} />
                      Working…
                    </>
                  ) : (
                    <>
                      {title}
                      <ArrowRight size={18} />
                    </>
                  )}
                </button>
              </form>
              {(mode === "verify" || mode === "reset") && (
                <Resend waiting={busy} />
              )}
              {login && (
                <a className="auth-action auth-demo" href="/app/demo/">
                  <MonitorPlay size={19} />
                  Try the live demo
                </a>
              )}
              {(login || signup) && (
                <>
                  <div className="auth-divider">or</div>
                  {config?.providers.includes("google") ? (
                    <a
                      href="/api/auth/google"
                      className="auth-action auth-github"
                    >
                      <strong aria-hidden="true">G</strong> Continue with Google
                    </a>
                  ) : (
                    <button
                      type="button"
                      className="auth-action auth-github"
                      disabled
                    >
                      Continue with Google
                    </button>
                  )}
                  {config?.providers.includes("github") ? (
                    <a
                      className="auth-action auth-github"
                      href="/api/auth/github"
                    >
                      {githubMark()}Continue with GitHub
                    </a>
                  ) : (
                    <button
                      type="button"
                      className="auth-action auth-github"
                      disabled
                    >
                      {githubMark()}Continue with GitHub
                    </button>
                  )}
                  {config && config.providers.length < 2 && (
                    <p className="auth-hint">
                      Unavailable providers need setup on this server.
                    </p>
                  )}
                </>
              )}
            </>
          )}
          <nav aria-label="Account options">
            {login ? (
              <>
                {config?.signup !== false && (
                  <Link to="/signup">Create account</Link>
                )}
                <Link to="/forgot">Forgot password?</Link>
              </>
            ) : (
              <Link to="/login">Sign in</Link>
            )}
          </nav>
        </div>
      </main>
      <header>
        <a href="/" className="brand">
          <Mark />
          Guardrail
        </a>
        <Theme compact />
      </header>
      <AuthPanel reaction={reaction} />
    </div>
  );
}
