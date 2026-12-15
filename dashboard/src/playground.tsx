import {
  ArrowUpRight,
  FileText,
  FlaskConical,
  Search,
  ShieldAlert,
  Timer,
} from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { demoQuery, money, count, type RagResult } from "./data";
import { describeError, queryGateway } from "./api";
import { demo } from "./state";
import { Button } from "./components/ui/button";
import { CopyButton, Empty, ErrorBox, Load, PageTitle, Status } from "./ui";

const example = "How does the gateway reserve and settle request costs?";
const phases = [
  ["embed", "Embedding"],
  ["retrieve", "Retrieval"],
  ["generate", "Generation"],
] as const;

export function Playground() {
  const [query, setQuery] = useState("");
  const [topK, setTopK] = useState("5");
  const [scenario, setScenario] = useState<RagResult["status"]>("answered");
  const [result, setResult] = useState<RagResult>();
  const [error, setError] = useState<ReturnType<typeof describeError>>();
  const [loading, setLoading] = useState(false);
  const controller = useRef<AbortController | null>(null);
  useEffect(() => () => controller.current?.abort(), []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (controller.current || !query.trim()) return;
    const request = new AbortController();
    controller.current = request;
    setLoading(true);
    setResult(undefined);
    setError(undefined);
    try {
      const response = demo
        ? await demoQuery(query.trim(), Number(topK), scenario)
        : await queryGateway(query.trim(), Number(topK), request.signal);
      if (!request.signal.aborted) setResult(response);
    } catch (err) {
      if (!request.signal.aborted) setError(describeError(err));
    } finally {
      if (controller.current === request) controller.current = null;
      if (!request.signal.aborted) setLoading(false);
    }
  }

  return (
    <>
      <PageTitle
        title="RAG playground"
        description="Run a grounded query and inspect the answer, sources, and cost."
      />
      <div className="playground-grid">
        <section className="panel query-panel">
          <div className="panel-heading">
            <div>
              <h2>
                <FlaskConical size={17} /> Query
              </h2>
              <p>Search the tenant knowledge base</p>
            </div>
          </div>
          <form
            className="form-body"
            onSubmit={submit}
            onKeyDown={(event) => {
              if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
                event.preventDefault();
                event.currentTarget.requestSubmit();
              }
            }}
          >
            <label className="field">
              Question
              <textarea
                required
                value={query}
                maxLength={4000}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Ask a question about your documents…"
                rows={7}
              />
            </label>
            <div className="query-hint">
              <button
                type="button"
                className="text-button"
                onClick={() => setQuery(example)}
              >
                Use example question
              </button>
              <span className="mono">{count(query.length)} / 4,000</span>
            </div>
            <div className="query-options">
              <label className="field">
                Top K
                <input
                  type="number"
                  min={1}
                  max={20}
                  step={1}
                  required
                  value={topK}
                  onChange={(e) => setTopK(e.target.value)}
                />
              </label>
              {demo && (
                <label className="field">
                  <span id="demo-outcome-label">Demo outcome</span>
                  <select
                    aria-labelledby="demo-outcome-label"
                    value={scenario}
                    onChange={(e) =>
                      setScenario(e.target.value as RagResult["status"])
                    }
                  >
                    <option value="answered">Answered</option>
                    <option value="no_context">No context</option>
                    <option value="blocked">Blocked</option>
                  </select>
                </label>
              )}
            </div>
            <div className="form-actions">
              <Button
                type="submit"
                variant="primary"
                disabled={loading || !query.trim()}
              >
                {loading ? "Running query…" : "Run query"}{" "}
                <ArrowUpRight size={16} />
              </Button>
              <kbd>Ctrl / ⌘ + Enter</kbd>
            </div>
          </form>
        </section>
        <section className="panel response-panel" aria-label="Query response">
          <div className="panel-heading">
            <div>
              <h2>Response</h2>
              <p>Answer and source citations</p>
            </div>
            <div role="status">
              {result && <Status value={result.status} />}
            </div>
          </div>
          {loading && <Load label="Running query" rows={5} />}
          {error && (
            <div className="response-body">
              <ErrorBox error={error} />
            </div>
          )}
          {!loading && !error && !result && (
            <Empty
              icon={<Search />}
              title="Ready for a query"
              detail="Run a question to see the answer, citations, and request trace."
            />
          )}
          {result && (
            <div className="response-body">
              {result.status === "answered" && (
                <p className="answer">
                  {result.answer || "The gateway returned an empty answer."}
                </p>
              )}
              {result.status === "no_context" && (
                <div className="message warn">
                  <Search size={19} />
                  <div>
                    <strong>No matching context</strong>
                    <p>
                      Try a more specific question, increase Top K, or check
                      that relevant documents have been indexed.
                    </p>
                  </div>
                </div>
              )}
              {result.status === "blocked" && (
                <div className="message error">
                  <ShieldAlert size={19} />
                  <div>
                    <strong>Generation blocked</strong>
                    <p>
                      The provider withheld the answer. Rephrase the question
                      before trying again. You can use the request ID to
                      investigate.
                    </p>
                  </div>
                </div>
              )}
              {result.citations.length > 0 && (
                <div className="citations">
                  <h3>Sources</h3>
                  <div>
                    {result.citations.map((citation, index) => (
                      <span className="pill" key={index}>
                        <FileText size={14} />
                        {citation.source ?? citation.ref[0]} · p.{" "}
                        {citation.page ?? citation.ref[1]}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </section>
      </div>
      {result && <Trace result={result} />}
    </>
  );
}

function Trace({ result }: { result: RagResult }) {
  const timings = phases.map(([key, label]) => ({
    key,
    label,
    value: result.timings_ms[key] ?? 0,
  }));
  const total = timings.reduce((sum, phase) => sum + phase.value, 0);
  let elapsed = 0;
  return (
    <section className="panel trace-panel">
      <div className="panel-heading">
        <div>
          <h2>
            <Timer size={17} /> Request trace
          </h2>
          <p>Measured pipeline stages</p>
        </div>
        <span className="pill mono">{count(total)} ms</span>
      </div>
      <div className="trace-grid">
        <div className="waterfall">
          {timings.map((stage) => {
            const start = elapsed;
            elapsed += stage.value;
            return (
              <div className="waterfall-row" key={stage.key}>
                <span>{stage.label}</span>
                <div className="waterfall-track">
                  <i
                    className={stage.key}
                    style={{
                      left: (total ? (start / total) * 100 : 0) + "%",
                      width: (total ? (stage.value / total) * 100 : 0) + "%",
                    }}
                  />
                </div>
                <strong className="mono">{count(stage.value)} ms</strong>
              </div>
            );
          })}
        </div>
        <dl className="detail-list trace-metrics">
          <div>
            <dt>Embedding tokens</dt>
            <dd className="mono">
              {result.embedding_tokens == null
                ? "—"
                : count(result.embedding_tokens)}
            </dd>
          </div>
          <div>
            <dt>Retrieved chunks</dt>
            <dd className="mono">{count(result.retrieved_count)}</dd>
          </div>
          <div>
            <dt>Total cost</dt>
            <dd className="mono">{money(result.total_cost, 6)}</dd>
          </div>
        </dl>
      </div>
      {result.request_id && (
        <div className="detail-id trace-id">
          <div>
            <span className="muted">Request ID</span>
            <p className="mono">{result.request_id}</p>
          </div>
          <CopyButton value={result.request_id} />
        </div>
      )}
    </section>
  );
}
