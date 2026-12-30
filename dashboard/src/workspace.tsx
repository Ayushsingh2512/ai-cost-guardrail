import { SecuritySettings, DeleteChallenge } from "./security-settings";
import { useState, useEffect, type FormEvent } from "react";
import { Link, useOutletContext } from "react-router-dom";
import { Button } from "./components/ui/button";
import { api, describeError, type Identity } from "./api";
import { demo } from "./state";
import { PageTitle, Load, CopyButton } from "./ui";
import { Theme } from "./account";
export const tools = demo
  ? []
  : [
      ["onboarding", "Get started"],
      ["keys", "API keys"],
      ["provider", "Provider key"],
      ["budget", "Budget & alerts"],
      ["members", "Team members"],
      ["billing", "Billing"],
    ];
type Data = {
  keys: { id: number; prefix: string; last_used: string | null }[];
  provider: { configured: boolean };
  budget: { budget: string; thresholds: number[] };
  members: { email: string; role: string; user_id: number }[];
  billing: {
    plan: string;
    used: number;
    limit: number;
    status: string;
    portal: boolean;
    billing_enabled: boolean;
  };
};
export function Workspace({ id, name }: { id: string; name: string }) {
  const me = useOutletContext<Identity>();
  const [data, setData] = useState<Partial<Data>>({});
  const [busy, setBusy] = useState(false),
    [loading, setLoading] = useState(true);
  const [error, setError] = useState(""),
    [message, setMessage] = useState(""),
    [key, setKey] = useState("");
  const owner = me.role === "owner",
    admin = me.role !== "member",
    onboard = id === "onboarding";
  async function load() {
    setLoading(true);
    try {
      const names =
        demo || id === "settings" ? [] : onboard ? ["provider", "keys"] : [id];
      setData(
        Object.fromEntries(
          await Promise.all(
            names.map(async (path) => [path, (await api.get("/" + path)).data]),
          ),
        ),
      );
    } catch (err) {
      setError(describeError(err).text);
    } finally {
      setLoading(false);
    }
  }
  useEffect(() => {
    void load();
  }, [id]);
  async function run(action: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await action();
      await load();
    } catch (err) {
      setError(describeError(err).text);
    } finally {
      setBusy(false);
    }
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = Object.fromEntries(new FormData(form)) as Record<
      string,
      string
    >;
    void run(async () => {
      switch (form.name) {
        case "provider":
          await api.put("/provider", values);
          form.reset();
          setMessage("Provider key saved.");
          break;
        case "budget":
          await api.put("/budget", {
            budget: values.budget,
            thresholds: values.thresholds
              ? values.thresholds.split(",").map(Number)
              : [],
          });
          setMessage("Budget updated.");
          break;
        case "members":
          await api.post("/members", values);
          setMessage("Member added.");
          break;
        case "org": {
          const res = await api.post("/orgs", values);
          await api.post("/active", res.data);
          location.assign("/app/onboarding");
          break;
        }
        case "delete":
          await api.delete("/organisation", { data: values });
          location.replace("/app/login");
          break;
      }
    });
  }
  function issue(path = "/keys") {
    void run(async () => {
      setKey((await api.post(path)).data.key);
    });
  }
  async function pay(plan?: string) {
    const response = await api.post(plan ? "/checkout" : "/portal", { plan });
    location.assign(response.data.url);
  }
  const snippet =
    "curl " +
    location.origin +
    "/api/v1/chat \\\n  -H 'Authorization: Bearer " +
    key +
    '\' \\\n  -H \'Content-Type: application/json\' \\\n  -d \'{"message":"Hello","model":"gemini-2.5-flash","max_tokens":128}\'';
  return (
    <>
      <PageTitle
        title={name}
        description={
          onboard ? "Connect Gemini and send a metered request." : me.email
        }
      />
      {error && (
        <div className="message error" role="alert">
          {error}
          <Button
            onClick={() => {
              setError("");
              void load();
            }}
          >
            Retry
          </Button>
        </div>
      )}
      {message && (
        <p role="status" className="message good">
          {message}
        </p>
      )}
      <fieldset disabled={busy} className="settings-list min-w-0">
        {loading && <Load />}
        {onboard && (
          <section className="panel form-body">
            <h2>1 · Organisation created</h2>
            {me.organisations.find((o) => o.id === me.tenant_id)?.name}
            <Link className="link" to="/settings">
              Manage organisations
            </Link>
          </section>
        )}
        {data.provider && (
          <section className="panel form-body">
            <h2>{onboard ? "2 · " : ""}Gemini provider key</h2>
            <p>
              {data.provider.configured
                ? "Key configured"
                : "Connect your own provider account."}
            </p>
            {admin && (
              <form className="grid gap-3" name="provider" onSubmit={submit}>
                <label className="field">
                  Gemini API key
                  <input
                    required
                    name="key"
                    type="password"
                    autoComplete="off"
                    minLength={12}
                  />
                </label>
                <Button type="submit">Save provider key</Button>
              </form>
            )}
            {admin && data.provider.configured && !onboard && (
              <Button
                onClick={() =>
                  run(async () => {
                    await api.delete("/provider");
                  })
                }
              >
                Remove key
              </Button>
            )}
          </section>
        )}
        {data.keys && (
          <section className="panel form-body">
            <h2>{onboard ? "3 · " : ""}Gateway API keys</h2>
            {!data.keys.length && <p className="muted">No active keys.</p>}
            {data.keys.map((k) => (
              <div className="flex flex-wrap gap-3 items-center" key={k.id}>
                <code>{k.prefix}…</code>
                <small>{k.last_used ?? "Never used"}</small>
                <Button
                  onClick={() => {
                    if (confirm("Revoke this key and issue a replacement?"))
                      issue("/keys/" + k.id + "/rotate");
                  }}
                >
                  Rotate
                </Button>
                <Button
                  onClick={() => {
                    if (confirm("Revoke this key immediately?"))
                      void run(async () => {
                        await api.delete("/keys/" + k.id);
                        setKey("");
                      });
                  }}
                >
                  Revoke
                </Button>
              </div>
            ))}
            <Button
              variant="primary"
              onClick={() => issue()}
              disabled={onboard && !data.provider?.configured}
            >
              Create API key
            </Button>
            {key && (
              <>
                <p>Copy this key now. It is shown once.</p>
                <div className="detail-id">
                  <code>{key}</code>
                  <CopyButton value={key} />
                </div>
              </>
            )}
          </section>
        )}
        {onboard && (
          <section className="panel form-body">
            <h2>4 · Send your first request</h2>
            {key ? (
              <>
                <pre>{snippet}</pre>
                <Button onClick={() => navigator.clipboard.writeText(snippet)}>
                  Copy curl
                </Button>
                <Button
                  variant="primary"
                  onClick={() =>
                    run(async () => {
                      const response = await api.post(
                        "/v1/chat",
                        {
                          message: "Hello",
                          model: "gemini-2.5-flash",
                          max_tokens: 128,
                        },
                        { headers: { Authorization: "Bearer " + key } },
                      );
                      setMessage("Completed · " + response.data.request_id);
                    })
                  }
                >
                  Send test request
                </Button>
              </>
            ) : (
              <p>Create a key to prepare your curl command.</p>
            )}
            <Link className="link" to="/usage">
              View usage ledger
            </Link>
          </section>
        )}
        {data.budget && (
          <form name="budget" onSubmit={submit} className="panel form-body">
            <label className="field">
              Monthly budget (USD)
              <input
                readOnly={!admin}
                name="budget"
                required
                type="number"
                min="0.000001"
                step="0.000001"
                defaultValue={data.budget.budget}
              />
            </label>
            <label className="field">
              Alert percentages, separated by commas
              <input
                readOnly={!admin}
                name="thresholds"
                defaultValue={data.budget.thresholds.join(", ")}
              />
            </label>
            {admin && (
              <Button type="submit" variant="primary">
                Save budget
              </Button>
            )}
          </form>
        )}
        {data.members && (
          <section className="panel form-body">
            {data.members.map((m) => (
              <div
                className="flex gap-3 items-center flex-wrap"
                key={m.user_id}
              >
                {m.email}
                <span className="pill">{m.role}</span>
                {owner && m.role !== "owner" && (
                  <Button
                    onClick={() =>
                      run(async () => {
                        await api.delete("/members/" + m.user_id);
                      })
                    }
                  >
                    Remove
                  </Button>
                )}
              </div>
            ))}
            {owner && (
              <form name="members" className="grid gap-3" onSubmit={submit}>
                <label className="field">
                  Existing verified account
                  <input name="email" type="email" required />
                </label>
                <label className="field">
                  Role
                  <select name="role">
                    <option>member</option>
                    <option>admin</option>
                  </select>
                </label>
                <Button type="submit">Add member</Button>
              </form>
            )}
          </section>
        )}
        {data.billing && (
          <section className="panel form-body">
            <h2>
              {data.billing.plan} · {data.billing.status}
            </h2>
            <p className="mono">
              {data.billing.used} / {data.billing.limit} requests this month
            </p>
            <progress max={data.billing.limit} value={data.billing.used} />
            {owner &&
              data.billing.billing_enabled &&
              data.billing.plan === "Free" &&
              ["Pro", "Team"].map((plan) => (
                <Button key={plan} onClick={() => run(() => pay(plan))}>
                  Upgrade to {plan}
                </Button>
              ))}
            {owner && data.billing.portal && (
              <Button onClick={() => run(() => pay())}>Manage billing</Button>
            )}
          </section>
        )}
        {id === "settings" && (
          <>
            <section className="panel form-body">
              <h2>Appearance</h2>
              <Theme />
            </section>
            {!demo && (
              <>
                <section className="panel form-body">
                  <label className="field">
                    Active organisation
                    <select
                      value={me.tenant_id}
                      onChange={(e) => {
                        const tenant_id = Number(e.target.value);
                        void run(async () => {
                          await api.post("/active", { tenant_id });
                          location.reload();
                        });
                      }}
                    >
                      {me.organisations.map((o) => (
                        <option key={o.id} value={o.id}>
                          {o.name}
                        </option>
                      ))}
                    </select>
                  </label>
                  <form name="org" className="grid gap-3" onSubmit={submit}>
                    <label className="field">
                      New organisation name
                      <input required name="name" />
                    </label>
                    <Button type="submit">Create organisation</Button>
                  </form>
                  <Button
                    onClick={() =>
                      run(async () => {
                        await api.post("/auth/logout");
                        location.replace("/app/login");
                      })
                    }
                  >
                    Log out
                  </Button>
                </section>
                <SecuritySettings owner={owner} />
                {owner && (
                  <section className="panel form-body">
                    <h2>Organisation data</h2>
                    <a
                      className="link"
                      download="guardrail-export.json"
                      href="/api/export"
                    >
                      Export data
                    </a>
                    <DeleteChallenge />
                    <form
                      className="grid gap-3"
                      name="delete"
                      onSubmit={submit}
                    >
                      <label className="field">
                        Type DELETE to permanently erase this organisation and
                        your account if this is your last membership
                        <input required name="confirm" pattern="DELETE" />
                      </label>
                      <label className="field">
                        Verification code
                        <input
                          name="token"
                          pattern="[0-9]{6}"
                          autoComplete="one-time-code"
                          inputMode="numeric"
                          required
                        />
                      </label>
                      <Button type="submit">Delete organisation</Button>
                    </form>
                  </section>
                )}
              </>
            )}
          </>
        )}
      </fieldset>
    </>
  );
}
