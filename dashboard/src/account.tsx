import { Braces, LogIn, Monitor, Server, Sun, Moon, LogOut, UsersRound, Plus, ShieldCheck, ArrowRight } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import Decimal from "decimal.js";
import { checkGateway, createGatewayTenant, describeError, issueToken } from "./api";
import { money, sampleRepository, type Tenant } from "./data";
import { defaultBase, devBuild, usePreferences, useSession, validBase } from "./state";
import { Button } from "./components/ui/button";
import { Empty, ErrorBox, Load, Mark, PageTitle, Sample } from "./ui";
import { useReport } from "./report";

export function Login() {
  const navigate = useNavigate();
  const { base, setBase, demo, setDemo, theme, setTheme } = usePreferences();
  const { token, start, notice } = useSession();
  const [address, setAddress] = useState(base);
  const [mode, setMode] = useState<"token" | "dev">("token");
  const [bearer, setBearer] = useState("");
  const [tenant, setTenant] = useState("");
  const [user, setUser] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ReturnType<typeof describeError>>();
  if (demo || token) return <Navigate to="/" replace />;
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!validBase(address.trim())) { setError({ text: "Enter an HTTP(S) address or a relative proxy path.", offline: false }); return; }
    const supplied = bearer.trim().replace(/^Bearer\s+/i, "");
    if (mode === "token" && !/^[\w-]+\.[\w-]+\.[\w-]+$/.test(supplied)) {
      setError({ text: "Paste a valid JWT from your gateway.", offline: false });
      return;
    }
    setBase(address.trim().replace(/\/$/, ""));
    setBusy(true);
    setError(undefined);
    try {
      if (mode === "token") await checkGateway();
      start(mode === "dev" ? await issueToken(tenant.trim(), user.trim()) : supplied);
      navigate("/", { replace: true });
    } catch (err) { setError(describeError(err)); } finally { setBusy(false); }
  }
  return <div className="login-page">
    <header className="login-top"><div className="brand"><Mark /><span>Guardrail<small>Gateway console</small></span></div><Button className="icon-button" aria-label={theme === "dark" ? "Use light theme" : "Use dark theme"} onClick={() => setTheme(theme === "dark" ? "light" : "dark")}>{theme === "dark" ? <Sun size={17} /> : <Moon size={17} />}</Button></header>
    <main className="login-main">
      <div className="login-intro"><span className="section-icon"><ShieldCheck size={21} /></span><h1>Connect to Guardrail</h1><p>Sign in to your gateway or explore the console with sample data.</p></div>
      <section className="panel login-panel" aria-label="Sign in">
        {devBuild && <div className="segmented login-tabs" aria-label="Sign-in method"><button aria-pressed={mode === "token"} onClick={() => { setMode("token"); setError(undefined); }}>Bearer token</button><button aria-pressed={mode === "dev"} onClick={() => { setMode("dev"); setError(undefined); }}>Development login</button></div>}
        <form onSubmit={submit}>
          <label className="field">API base URL<input value={address} onChange={(e) => setAddress(e.target.value)} autoComplete="url" required /></label>
          {mode === "token" ? <label className="field">Bearer token<input value={bearer} onChange={(e) => setBearer(e.target.value)} type="password" placeholder="Paste your JWT" autoComplete="off" required /></label> :
            <div className="form-columns"><label className="field">Tenant ID<input inputMode="numeric" pattern="[1-9][0-9]*" value={tenant} onChange={(e) => setTenant(e.target.value)} required /></label><label className="field">User ID<input inputMode="numeric" pattern="[1-9][0-9]*" value={user} onChange={(e) => setUser(e.target.value)} required /></label></div>}
          {(error || notice) && <ErrorBox error={error ?? { text: notice, offline: false }} />}
          <Button className="login-submit" type="submit" variant="primary" disabled={busy}>{busy ? "Connecting…" : "Sign in"} <LogIn size={16} /></Button>
        </form>
        <div className="login-demo"><Button variant="ghost" onClick={() => setDemo(true)}><Braces size={17} /> Explore Demo Mode <ArrowRight size={16} /></Button></div>
      </section>
    </main>
  </div>;
}

export function Settings() {
  const { base, setBase, demo, setDemo, theme, setTheme } = usePreferences();
  const end = useSession((s) => s.end);
  const navigate = useNavigate();
  const [address, setAddress] = useState(base);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const logout = () => { end(); setDemo(false); navigate("/login", { replace: true }); };
  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const value = address.trim().replace(/\/$/, "");
    setMessage("");
    setError("");
    if (!validBase(value)) { setError("Enter an HTTP(S) address or a relative proxy path."); return; }
    if (value !== base) {
      end();
      setBase(value);
      if (!demo) { navigate("/login", { replace: true }); return; }
    }
    setAddress(value);
    setMessage("API address saved.");
  }
  return <>
    <PageTitle title="Settings" description="Manage the connection and your console preferences." />
    <div className="settings-list">
      <section className="panel setting">
        <div className="panel-heading"><div><h2><Server size={17} /> Gateway connection</h2><p>Base address for live requests. Changing it clears your live session.</p></div></div>
        <form className="form-body setting-form" onSubmit={save}>
          <label className="field">API base URL<input value={address} onChange={(e) => setAddress(e.target.value)} placeholder={defaultBase} required /></label>
          <div className="form-actions"><Button type="submit" variant="primary">Save address</Button><Button variant="ghost" onClick={() => setAddress(defaultBase)}>Use default</Button></div>
          {error && <ErrorBox error={{ text: error, offline: false }} />}{message && <p className="setting-message" role="status">{message}</p>}
        </form>
      </section>
      <section className="panel setting">
        <div className="panel-heading"><div><h2><Monitor size={17} /> Appearance</h2><p>Choose a theme for this browser.</p></div></div>
        <div className="form-body"><div className="segmented appearance"><button aria-pressed={theme === "dark"} onClick={() => setTheme("dark")}><Moon size={15} /> Dark</button><button aria-pressed={theme === "light"} onClick={() => setTheme("light")}><Sun size={15} /> Light</button></div></div>
      </section>
      <section className="panel setting">
        <div className="panel-heading"><div><h2><Braces size={17} /> Demo Mode</h2><p>Use simulated queries and explore sample reporting.</p></div><button type="button" className="switch" role="switch" aria-label="Demo Mode" aria-checked={demo} onClick={() => setDemo(!demo)}><span /></button></div>
      </section>
      <section className="panel setting"><div className="panel-heading"><div><h2><LogOut size={17} /> Session</h2><p>Return to sign-in and clear the saved token.</p></div><Button onClick={logout}>Log out</Button></div></section>
    </div>
  </>;
}

function localTenant(name: string, monthly_budget: string): Tenant {
  return { id: crypto.randomUUID(), name, monthly_budget, spent: "0.000000", reserved: "0.000000" };
}

export function Tenants() {
  const demo = usePreferences((s) => s.demo);
  const [name, setName] = useState("");
  const [budget, setBudget] = useState("");
  const [added, setAdded] = useState<Tenant[]>([]);
  const [saved, setSaved] = useState<Tenant>();
  const [error, setError] = useState<ReturnType<typeof describeError>>();
  const [busy, setBusy] = useState(false);
  const { result, retry } = useReport(sampleRepository.tenants);
  if (!devBuild) return <Navigate to="/" replace />;
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      setError(undefined);
      setSaved(undefined);
      if (!name.trim() || !/^\d{1,6}(\.\d{1,6})?$/.test(budget.trim()) || new Decimal(budget.trim()).lte(0)) {
        setError({ text: "Enter a tenant name and a positive budget with up to six decimal places.", offline: false });
        return;
      }
      const amount = new Decimal(budget.trim()).toFixed(6);
      setBusy(true);
      const tenant = demo ? localTenant(name.trim(), amount) : await createGatewayTenant(name.trim(), amount);
      if (demo) setAdded((items) => [...items, tenant]);
      setSaved(tenant);
      setName("");
      setBudget("");
    } catch (err) { setError(describeError(err)); } finally { setBusy(false); }
  }
  const rows = result.state === "ready" ? [...result.value, ...added] : [];
  return <>
    <PageTitle title="Tenants" description="Create tenants and inspect sample workspace budgets." actions={<span className="pill">Development</span>} />
    <div className="tenant-grid">
      <section className="panel"><div className="panel-heading"><div><h2><UsersRound size={17} /> Create tenant</h2><p>{demo ? "Add a tenant for this demo session." : "Create a tenant on the connected gateway."}</p></div></div>
        <form className="form-body" onSubmit={submit}><label className="field">Tenant name<input value={name} maxLength={255} placeholder="e.g. Atlas Workspace" onChange={(e) => setName(e.target.value)} required /></label>
          <label className="field">Monthly budget (USD)<input className="mono" value={budget} inputMode="decimal" placeholder="100.00" onChange={(e) => setBudget(e.target.value)} required /></label>
          {error && <ErrorBox error={error} />}
          {saved && <p className="message good" role="status">Created {saved.name}. Tenant ID <span className="mono">{saved.id}</span>.</p>}
          <Button variant="primary" type="submit" disabled={busy}><Plus size={16} /> {busy ? "Creating…" : "Create tenant"}</Button>
        </form>
      </section>
      <section className="panel tenant-list"><div className="panel-heading"><div><h2>Workspace budgets</h2><p>Monthly spend and remaining allocation</p></div><Sample /></div>
        {result.state === "loading" && <Load label="Loading tenants" />}
        {result.state === "error" && <div className="form-body"><ErrorBox error={{ text: result.text, offline: false }} /><Button onClick={retry}>Retry</Button></div>}
        {result.state === "ready" && (rows.length ? <div className="table-scroll"><table><thead><tr><th>Tenant</th><th className="align-right">Budget</th><th className="align-right">Spent</th><th className="align-right">Remaining</th></tr></thead><tbody>{rows.map((row) => <tr key={row.id}><td>{row.name}</td><td className="mono align-right">{money(row.monthly_budget)}</td><td className="mono align-right">{money(row.spent)}</td><td className="mono align-right">{money(new Decimal(row.monthly_budget).minus(row.spent).minus(row.reserved))}</td></tr>)}</tbody></table></div> : <Empty icon={<UsersRound />} title="No tenants" detail="Create a tenant to get started." />)}
      </section>
    </div>
  </>;
}

export function Missing() { return <Empty icon={<Server />} title="Page unavailable" detail="The requested console page could not be found."><Button asChild><Link to="/">Back to overview</Link></Button></Empty>; }
