import { isAxiosError } from "axios";
import { useEffect, useState, type FormEvent } from "react";
import { api, describeError } from "./api";
import { Button } from "./components/ui/button";
import {
  Captcha,
  CodeField,
  Resend,
  markSent,
  useAuthConfig,
} from "./verification";
type Providers = { available: string[]; linked: string[] };
function Challenge({
  action,
}: {
  action: "email" | "delete" | "organisation";
}) {
  const config = useAuthConfig();
  const [mode, change] = useState("start");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [version, bump] = useState(0);
  const purpose = action === "email" ? "reauth" : "delete";
  useEffect(() => {
    if (config?.pending === purpose) change("confirm");
    else if (action === "email" && config?.pending === "change")
      change("change");
  }, [config, purpose, action]);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    const form = e.currentTarget,
      data = Object.fromEntries(new FormData(form));
    setBusy(true);
    setError("");
    try {
      if (mode === "start") {
        await api.post("/auth/confirm", { ...data, purpose });
        markSent(config?.cooldown);
        change("confirm");
      } else if (action === "email" && mode === "confirm") {
        await api.post("/auth/email", data);
        markSent(config?.cooldown);
        form.reset();
        change("change");
      } else if (action === "email") {
        await api.post("/auth/email/verify", data);
        location.reload();
      } else if (action === "delete") {
        await api.delete("/auth/account", { data });
        location.replace("/app/login");
      }
    } catch (e) {
      setError(describeError(e).text);
    } finally {
      setBusy(false);
      bump((v) => v + 1);
    }
  }
  return (
    <div className="grid gap-2">
      {action !== "organisation" && (
        <h3>{action === "email" ? "Change email" : "Delete account"}</h3>
      )}
      {mode !== "start" && (
        <p role="status">
          {mode === "change"
            ? "Check your new address for a code."
            : "Check your current email for a code."}
        </p>
      )}
      {(action !== "organisation" || mode === "start") && (
        <form onSubmit={submit} className="grid gap-2">
          {action === "email" && mode === "confirm" && (
            <label className="field">
              New email
              <input required name="email" type="email" />
            </label>
          )}
          {mode !== "start" && <CodeField />}
          {(mode === "start" || (action === "email" && mode === "confirm")) && (
            <Captcha key={version} sitekey={config?.captcha} />
          )}
          <Button type="submit" disabled={busy}>
            {mode === "start"
              ? action === "email"
                ? "Send confirmation code"
                : "Send deletion code"
              : action === "email"
                ? mode === "confirm"
                  ? "Verify new address"
                  : "Confirm email change"
                : "Permanently delete account"}
          </Button>
        </form>
      )}
      {mode !== "start" && (
        <>
          <Resend waiting={busy} />
          <button
            className="link"
            type="button"
            onClick={() => change("start")}
          >
            Start again
          </button>
        </>
      )}
      {error && <p role="alert">{error}</p>}
    </div>
  );
}
export function DeleteChallenge() {
  return <Challenge action="organisation" />;
}
export function SecuritySettings({ owner }: { owner: boolean }) {
  const [providers, setProviders] = useState<Providers>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api
      .get<Providers>("/auth/providers")
      .then((r) => setProviders(r.data))
      .catch((e) => setError(describeError(e).text));
  }, []);
  async function update(name: string, linked = false) {
    setBusy(true);
    setError("");
    try {
      if (name === "logout-all") {
        await api.post("/auth/logout-all");
        location.replace("/app/login");
      } else if (linked) {
        await api.delete("/auth/providers/" + name);
        location.reload();
      } else {
        const result = await api.post("/auth/providers/" + name);
        location.assign(result.data.url);
      }
    } catch (e) {
      setError(
        linked && isAxiosError(e) && e.response?.status === 409
          ? "Add another sign-in method before unlinking this provider."
          : describeError(e).text,
      );
      setBusy(false);
    }
  }
  return (
    <section className="panel form-body">
      <h2>Sign-in and security</h2>
      {providers &&
        ["google", "github"].map((p) => {
          const linked = providers.linked.includes(p);
          return (
            <Button
              key={p}
              disabled={busy || (!linked && !providers.available.includes(p))}
              onClick={() => update(p, linked)}
            >
              {linked ? "Unlink " : "Link "}
              {p === "google" ? "Google" : "GitHub"}
            </Button>
          );
        })}
      <Button disabled={busy} onClick={() => update("logout-all")}>
        Log out of all devices
      </Button>
      {error && <p role="alert">{error}</p>}
      <Challenge action="email" />
      {!owner && <Challenge action="delete" />}
    </section>
  );
}
