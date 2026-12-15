import { AlertCircle, Database, ShieldCheck, Copy, Check } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Button } from "./components/ui/button";
import { demo } from "./state";

export function Mark() {
  return (
    <span className="mark">
      <ShieldCheck size={21} aria-hidden="true" />
    </span>
  );
}

export function PageTitle({
  title,
  description,
  actions,
}: {
  title: string;
  description: string;
  actions?: ReactNode;
}) {
  return (
    <div className="page-title">
      <div>
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      {actions && <div className="page-actions">{actions}</div>}
    </div>
  );
}

export function Sample() {
  if (!demo) return null;
  return (
    <span className="pill sample">
      <Database size={13} aria-hidden="true" /> Sample data
    </span>
  );
}

const tones: Record<string, string> = {
  completed: "good",
  answered: "good",
  reserved: "warn",
  no_context: "warn",
  blocked: "bad",
};
export function Status({ value }: { value: string }) {
  const label =
    value === "no_context"
      ? "No context"
      : value[0]?.toUpperCase() + value.slice(1);
  return (
    <span className={"pill status " + (tones[value] ?? "neutral")}>
      <i />
      {label}
    </span>
  );
}

export function ErrorBox({
  error,
}: {
  error: { text: string; offline: boolean };
}) {
  return (
    <div className="message error" role="alert">
      <AlertCircle size={18} />
      <div>
        {error.text}
        {error.offline && !demo && (
          <div className="message-action">
            <a href="/app/demo/">Open read-only demo</a>
          </div>
        )}
      </div>
    </div>
  );
}

export function Load({
  label = "Loading",
  rows = 4,
}: {
  label?: string;
  rows?: number;
}) {
  return (
    <div className="skeletons" role="status" aria-label={label}>
      {Array.from({ length: rows }, (_, i) => (
        <div className="skeleton" key={i} />
      ))}
    </div>
  );
}

export function Empty({
  icon,
  title,
  detail,
  children,
}: {
  icon: ReactNode;
  title: string;
  detail: string;
  children?: ReactNode;
}) {
  return (
    <div className="empty">
      <span className="empty-icon">{icon}</span>
      <h3>{title}</h3>
      <p>{detail}</p>
      {children}
    </div>
  );
}

export function CopyButton({ value }: { value: string }) {
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");
  useEffect(() => {
    if (state === "idle") return;
    const timer = window.setTimeout(() => setState("idle"), 1600);
    return () => clearTimeout(timer);
  }, [state]);
  return (
    <>
      <Button
        className="icon-button"
        variant="ghost"
        title="Copy request ID"
        aria-label="Copy request ID"
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(value);
            setState("copied");
          } catch {
            setState("failed");
          }
        }}
      >
        {state === "copied" ? <Check size={15} /> : <Copy size={15} />}
      </Button>
      <span className="sr-only" role="status">
        {state === "copied"
          ? "Request ID copied"
          : state === "failed"
            ? "Copy failed. Select the ID to copy it."
            : ""}
      </span>
    </>
  );
}
