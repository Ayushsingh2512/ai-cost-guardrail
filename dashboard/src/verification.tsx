import { useEffect, useRef, useState } from "react";
import axios from "axios";
import { api, describeError } from "./api";

type Config = {
  providers: string[];
  signup: boolean;
  captcha: string;
  cooldown: number;
  pending: string | null;
};
export function useAuthConfig() {
  const [config, setConfig] = useState<Config>();
  useEffect(() => {
    const controller = new AbortController();
    api
      .get<Config>("/auth/config", { signal: controller.signal })
      .then((r) => {
        if (r.data && Array.isArray(r.data.providers)) setConfig(r.data);
      })
      .catch(() => {});
    return () => controller.abort();
  }, []);
  return config;
}

declare global {
  interface Window {
    turnstile?: {
      render: (el: HTMLElement, options: Record<string, unknown>) => string;
      remove: (id: string) => void;
    };
  }
}
export function Captcha({ sitekey }: { sitekey?: string }) {
  const target = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (!sitekey) return;
    let id: string | undefined;
    const render = () => {
      if (target.current && window.turnstile) {
        id = window.turnstile.render(target.current, {
          sitekey,
          theme: "auto",
          size: "flexible",
          "response-field-name": "captcha",
          "error-callback": () => setFailed(true),
        });
      }
    };
    let script =
      document.querySelector<HTMLScriptElement>("#guardrail-captcha");
    if (!script) {
      script = document.createElement("script");
      script.id = "guardrail-captcha";
      script.src =
        "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
      script.async = true;
      document.head.append(script);
    }
    const fail = () => setFailed(true);
    if (window.turnstile) render();
    else script.addEventListener("load", render);
    script.addEventListener("error", fail);
    return () => {
      script.removeEventListener("load", render);
      script.removeEventListener("error", fail);
      if (id != null) window.turnstile?.remove(id);
    };
  }, [sitekey]);
  return sitekey ? (
    <div>
      <div ref={target} />
      {failed && (
        <p role="alert">Security check unavailable. Reload to try again.</p>
      )}
    </div>
  ) : null;
}
export const markSent = (seconds = 60) =>
  sessionStorage.setItem(
    "guardrail-resend",
    String(Date.now() + seconds * 1000),
  );
export function CodeField({
  auto = false,
  disabled = false,
}: {
  auto?: boolean;
  disabled?: boolean;
}) {
  return (
    <div>
      <label className="field" htmlFor="otp">
        Verification code
      </label>
      <input
        id="otp"
        className="otp"
        name="token"
        inputMode="numeric"
        autoComplete="one-time-code"
        pattern="[0-9]{6}"
        required
        disabled={disabled}
        aria-describedby="code-help"
        onInput={(event) => {
          const input = event.currentTarget;
          input.value = input.value.replace(/\D/g, "").slice(0, 6);
          if (auto && input.value.length === 6) input.form?.requestSubmit();
        }}
      />
      <p className="auth-hint" id="code-help">
        Enter the six digits from the email in this browser.
      </p>
    </div>
  );
}
export function Resend({ waiting = false }: { waiting?: boolean }) {
  const config = useAuthConfig();
  const [now, setNow] = useState(Date.now);
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [version, setVersion] = useState(0);
  const remaining = Math.max(
    0,
    Math.ceil(
      (Number(sessionStorage.getItem("guardrail-resend")) - now) / 1000,
    ),
  );
  useEffect(() => {
    if (!remaining) return;
    const timer = setTimeout(() => setNow(Date.now()), 1000);
    return () => clearTimeout(timer);
  }, [now, remaining]);
  return (
    <form
      className="resend"
      onSubmit={async (e) => {
        e.preventDefault();
        if (busy || remaining || waiting) return;
        setBusy(true);
        setNotice("");
        const fields = Object.fromEntries(new FormData(e.currentTarget));
        try {
          const result = await api.post("/auth/resend", fields);
          markSent(config?.cooldown);
          setNotice(result.data.message);
        } catch (err) {
          if (axios.isAxiosError(err) && err.response?.status === 429)
            markSent(Number(err.response.headers["retry-after"]) || 60);
          setNotice(describeError(err).text);
        } finally {
          setBusy(false);
          setNow(Date.now());
          setVersion((v) => v + 1);
        }
      }}
    >
      {!remaining && <Captcha key={version} sitekey={config?.captcha} />}
      <button className="link" disabled={!!remaining || busy || waiting}>
        {remaining
          ? "Resend code in " + remaining + "s"
          : busy
            ? "Sending…"
            : "Resend code"}
      </button>
      <span role="status">{notice}</span>
    </form>
  );
}
