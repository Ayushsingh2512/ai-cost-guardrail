import {
  Activity,
  ArrowRight,
  CalendarDays,
  ChartNoAxesCombined,
  CircleCheck,
  Clock3,
  Layers3,
  TriangleAlert,
  Zap,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Link } from "react-router-dom";
import Decimal from "decimal.js";
import { useState } from "react";
import {
  forecast,
  count,
  dateKey,
  dateLabel,
  money,
  shortId,
  sum,
  timeLabel,
  type Usage,
} from "./data";
import { Button } from "./components/ui/button";
import { Empty, ErrorBox, Load, PageTitle, Sample, Status } from "./ui";
import { report, type Summary } from "./api";
import { useReport } from "./report";

function dateRange(now: Date, days: number) {
  return Array.from(
    { length: days },
    (_, index) =>
      new Date(
        now.getFullYear(),
        now.getMonth(),
        now.getDate() - days + index + 1,
      ),
  );
}

function Budget({
  now,
  budget,
  spent,
  reserved,
}: {
  now: Date;
  budget: Decimal;
  spent: Decimal;
  reserved: Decimal;
}) {
  const available = budget.minus(spent).minus(reserved);
  const percent = (value: Decimal) =>
    Decimal.min(100, Decimal.max(0, value.div(budget).times(100)));
  const spentShare = percent(spent);
  const reservedShare = Decimal.min(
    new Decimal(100).minus(spentShare),
    percent(reserved),
  );
  const elapsed = now.getDate();
  const daysInMonth = new Date(
    now.getFullYear(),
    now.getMonth() + 1,
    0,
  ).getDate();

  const runOutDay = forecast(budget, spent, reserved, elapsed);
  const risk = available.lte(0) || Boolean(runOutDay?.lte(daysInMonth));
  const estimate = available.lte(0)
    ? "Budget exhausted"
    : risk && runOutDay
      ? "Run-out " +
        dateLabel(
          new Date(
            now.getFullYear(),
            now.getMonth(),
            Math.max(elapsed, runOutDay.toNumber()),
          ),
        )
      : spent.gt(0)
        ? "On track through month end"
        : "Not enough spend to project";
  return (
    <section className="panel budget" aria-labelledby="budget-title">
      <div className="budget-heading">
        <h2 id="budget-title">
          <span className="section-icon">
            <ChartNoAxesCombined size={17} />
          </span>{" "}
          Monthly budget
        </h2>
        <span className="pill">
          {now.toLocaleDateString("en-US", { month: "long", year: "numeric" })}
        </span>
      </div>
      <div className="budget-body">
        <div>
          <p className="muted">Available budget</p>
          <div className="budget-amount mono">
            {money(available)} <span> / {money(budget)}</span>
          </div>
        </div>
        <div className={"forecast " + (risk ? "warn" : "good")}>
          <span className="forecast-icon">
            {risk ? <TriangleAlert size={17} /> : <CircleCheck size={17} />}
          </span>
          <div>
            <strong>{estimate}</strong>
            <small>Estimate based on month-to-date spend</small>
          </div>
        </div>
      </div>
      <div
        className="budget-track"
        role="img"
        aria-label={
          money(spent) +
          " spent, " +
          money(reserved) +
          " reserved, " +
          money(available) +
          " available"
        }
      >
        <div
          className="track-spent"
          style={{ width: spentShare.toFixed(3) + "%" }}
        />
        <div
          className="track-reserved"
          style={{ width: reservedShare.toFixed(3) + "%" }}
        />
      </div>
      <div className="budget-legend">
        {[
          ["spent", "Spent", spent],
          ["reserved", "Reserved", reserved],
          ["available", "Available", available],
        ].map(([style, label, amount]) => (
          <div key={String(label)}>
            <span className={"swatch " + style} /> <span>{String(label)}</span>{" "}
            <strong className="mono">{money(amount)}</strong>
          </div>
        ))}
      </div>
    </section>
  );
}

function SpendChart({
  records,
  now,
  summary,
}: {
  summary?: Summary;
  records: Usage[];
  now: Date;
}) {
  const [range, setRange] = useState(30);
  const totals = new Map<string, Decimal>();
  if (summary)
    for (const d of summary.daily)
      totals.set(d.day, (totals.get(d.day) ?? new Decimal(0)).plus(d.cost));
  else
    for (const record of records) {
      if (record.status !== "completed") continue;
      const key = dateKey(new Date(record.created_at));
      totals.set(
        key,
        (totals.get(key) ?? new Decimal(0)).plus(record.actual_cost),
      );
    }
  const data = dateRange(now, range).map((day) => {
    const exact = totals.get(dateKey(day)) ?? new Decimal(0);
    return {
      day: dateLabel(day),
      amount: exact.toNumber(),
      exact: exact.toFixed(6),
    };
  });
  const total = data.reduce(
    (value, day) => value.plus(day.exact),
    new Decimal(0),
  );
  return (
    <section className="panel spend-chart" aria-labelledby="spend-title">
      <div className="panel-heading">
        <div>
          <h2 id="spend-title">Daily spend</h2>
          <p>Completed costs by day</p>
        </div>
        <div className="segmented" aria-label="Chart period">
          {[7, 14, 30].map((days) => (
            <button
              key={days}
              aria-pressed={range === days}
              onClick={() => setRange(days)}
            >
              {days}D
            </button>
          ))}
        </div>
      </div>
      <div className="chart-stat mono">
        {money(total)} <span>Last {range} days</span>
      </div>
      <div
        className="chart"
        role="group"
        aria-label={`Daily completed spend over ${range} days, totaling ${money(total)}`}
      >
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart
            data={data}
            margin={{ top: 12, right: 34, bottom: 0, left: -15 }}
          >
            <defs>
              <linearGradient id="spend-fill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="var(--accent)" stopOpacity={0.2} />
                <stop
                  offset="100%"
                  stopColor="var(--accent)"
                  stopOpacity={0.015}
                />
              </linearGradient>
            </defs>
            <CartesianGrid
              vertical={false}
              stroke="var(--line)"
              strokeDasharray="3 4"
            />
            <XAxis
              dataKey="day"
              tickLine={false}
              axisLine={false}
              tickMargin={10}
              minTickGap={32}
              tick={{ fill: "var(--muted)", fontSize: 10 }}
            />
            <YAxis
              tickLine={false}
              axisLine={false}
              tickCount={4}
              tick={{ fill: "var(--muted)", fontSize: 10 }}
              tickFormatter={(v: number) => "$" + v}
            />
            <Tooltip
              isAnimationActive={false}
              cursor={{ stroke: "var(--line-control)" }}
              content={({ active, payload, label }) =>
                active && payload?.[0] ? (
                  <div className="chart-tooltip">
                    <span>{label}</span>
                    <strong className="mono">
                      {money(payload[0].payload.exact, 6)}
                    </strong>
                  </div>
                ) : null
              }
            />
            <Area
              type="linear"
              dataKey="amount"
              stroke="var(--accent)"
              strokeWidth={2}
              fill="url(#spend-fill)"
              isAnimationActive={false}
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}

export function Overview() {
  const { result, retry } = useReport(report);
  return (
    <>
      <PageTitle
        title="Overview"
        description="Track budget health, spend, and recent gateway activity."
        actions={
          <>
            <Sample />
            {result.state === "ready" && (
              <span className="period">
                <CalendarDays size={15} />{" "}
                {dateLabel(
                  new Date(
                    result.value.asOf.getFullYear(),
                    result.value.asOf.getMonth(),
                    1,
                  ),
                )}{" "}
                – {dateLabel(result.value.asOf)}
              </span>
            )}
          </>
        }
      />
      {result.state === "loading" && (
        <div className="panel">
          <Load label="Loading budget and usage" />
        </div>
      )}
      {result.state === "error" && (
        <>
          <ErrorBox error={{ text: result.text, offline: false }} />
          <Button onClick={retry}>Retry</Button>
        </>
      )}
      {result.state === "ready" && <OverviewReport {...result.value} />}
    </>
  );
}

function OverviewReport({
  asOf,
  budget,
  records,
  summary,
}: {
  summary?: Summary;
  asOf: Date;
  budget: string;
  records: Usage[];
}) {
  const today = dateKey(asOf);
  const month = today.slice(0, 7);
  const completed = records.filter(
    (r) =>
      r.status === "completed" &&
      dateKey(new Date(r.created_at)).startsWith(month),
  );
  const active = records.filter((r) => r.status === "reserved");
  const ragToday =
    summary?.rag ??
    new Set(
      records
        .filter(
          (r) => r.kind === "rag" && dateKey(new Date(r.created_at)) === today,
        )
        .map((r) => r.request_id),
    ).size;
  const spent = summary
    ? new Decimal(summary.spent)
    : sum(completed, "actual_cost");
  const breakdown = (["generate", "embed"] as const).map((op) => {
    const amount = summary
      ? new Decimal(
          summary.breakdown.find((b) => b.operation === op)?.cost ?? "0",
        )
      : sum(
          completed.filter((r) => r.operation === op),
          "actual_cost",
        );
    return {
      op,
      amount,
      share: spent.gt(0) ? amount.div(spent).times(100) : new Decimal(0),
    };
  });
  return (
    <>
      <Budget
        now={asOf}
        budget={new Decimal(budget)}
        spent={spent}
        reserved={
          summary ? new Decimal(summary.reserved) : sum(active, "reserved_cost")
        }
      />
      <div className="overview-grid">
        <SpendChart summary={summary} now={asOf} records={records} />
        <section className="panel breakdown">
          <div className="panel-heading">
            <div>
              <h2>Cost by operation</h2>
              <p>Month to date</p>
            </div>
            <span className="section-icon">
              <Layers3 size={16} />
            </span>
          </div>
          <div
            className="breakdown-bar"
            role="img"
            aria-label={breakdown
              .map((row) => row.op + " " + row.share.toFixed(1) + "%")
              .join(", ")}
          >
            {breakdown.map((row) => (
              <div
                key={row.op}
                className={row.op}
                style={{ width: row.share.toFixed(4) + "%" }}
              />
            ))}
          </div>
          <div className="breakdown-list">
            {breakdown.map((row) => (
              <div key={row.op}>
                <i className={row.op} />
                <span>
                  {row.op === "generate" ? "Generation" : "Embedding"}
                </span>
                <small className="mono">{row.share.toFixed(1)}%</small>
                <strong className="mono">{money(row.amount)}</strong>
              </div>
            ))}
          </div>
          <div className="quick-stats">
            <div>
              <span>
                <Clock3 size={15} /> Active requests
              </span>
              <strong className="mono">
                {count(
                  summary?.active ??
                    new Set(active.map((r) => r.request_id)).size,
                )}
              </strong>
            </div>
            <div>
              <span>
                <Zap size={15} /> RAG queries today
              </span>
              <strong className="mono">{count(ragToday)}</strong>
            </div>
          </div>
        </section>
      </div>
      <section className="panel recent">
        <div className="panel-heading">
          <div>
            <h2>Recent requests</h2>
            <p>Latest gateway operations</p>
          </div>
          <Button asChild variant="ghost">
            <Link to="/usage">
              View ledger <ArrowRight size={15} />
            </Link>
          </Button>
        </div>
        {records.length ? (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Request ID</th>
                  <th>Operation</th>
                  <th>Status</th>
                  <th className="align-right">Actual cost</th>
                  <th className="align-right">Time</th>
                </tr>
              </thead>
              <tbody>
                {records.slice(0, 5).map((r) => (
                  <tr key={r.request_id + r.operation}>
                    <td>
                      <Link
                        className="mono link"
                        to={`/usage?request=${r.request_id}&operation=${r.operation}`}
                      >
                        {shortId(r.request_id)}
                      </Link>
                    </td>
                    <td className="capitalize">{r.operation}</td>
                    <td>
                      <Status value={r.status} />
                    </td>
                    <td className="mono align-right">
                      {money(r.actual_cost, 6)}
                    </td>
                    <td className="mono muted align-right">
                      {timeLabel(r.created_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty
            icon={<Activity />}
            title="No requests yet"
            detail="Gateway operations will appear here once recorded."
          />
        )}
      </section>
    </>
  );
}
