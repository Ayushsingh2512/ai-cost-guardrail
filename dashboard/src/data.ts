import Decimal from "decimal.js";

export type Operation = "embed" | "generate";
export type RecordStatus = "reserved" | "completed" | "failed" | "blocked";
export type Usage = {
  request_id: string;
  operation: Operation;
  kind: "rag" | "chat";
  model: string;
  status: RecordStatus;
  input_tokens: number;
  output_tokens: number;
  thinking_tokens: number;
  reserved_cost: string;
  actual_cost: string;
  created_at: string;
  finalized_at?: string;
};
export type Tenant = {
  id: string;
  name: string;
  monthly_budget: string;
  spent: string;
  reserved: string;
};
export interface ReportingRepository {
  report(): Promise<{ budget: string; records: Usage[]; asOf: Date }>;
  tenants(): Promise<Tenant[]>;
}
export type RagResult = {
  status: "answered" | "no_context" | "blocked";
  answer: string | null;
  citations: {
    ref: [string, number];
    source?: string | null;
    page?: number | null;
  }[];
  top_k: number;
  retrieved_count: number;
  timings_ms: Record<string, number>;
  embedding_tokens?: number | null;
  request_id?: string | null;
  total_cost: string;
};

export function money(value: Decimal.Value, places = 2) {
  const fixed = new Decimal(value).toFixed(places);
  const [whole, fraction] = fixed.replace(/^-/, "").split(".");
  return (
    (fixed.startsWith("-") ? "-$" : "$") +
    whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",") +
    (fraction ? "." + fraction : "")
  );
}

export const count = (value: number) => value.toLocaleString("en-US");
export const dateKey = (value: Date) =>
  [
    value.getFullYear(),
    String(value.getMonth() + 1).padStart(2, "0"),
    String(value.getDate()).padStart(2, "0"),
  ].join("-");
export const dateLabel = (value: Date) =>
  value.toLocaleDateString("en-US", { month: "short", day: "numeric" });
export const timeLabel = (value: string) =>
  new Date(value).toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
export const shortId = (id: string) =>
  id.length > 16 ? id.slice(0, 8) + "…" + id.slice(-4) : id;
export const sum = (items: Usage[], key: "actual_cost" | "reserved_cost") =>
  items.reduce((total, item) => total.plus(item[key]), new Decimal(0));

function generateSample(now: Date) {
  const records: Usage[] = [];
  let seed = 704127;
  const next = () => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed;
  };
  const uuid = () => {
    const h = () => next().toString(16).padStart(8, "0");
    return [
      h(),
      h().slice(0, 4),
      "4" + h().slice(0, 3),
      "8" + h().slice(0, 3),
      h() + h().slice(0, 4),
    ].join("-");
  };
  for (let offset = 47; offset >= 0; offset--) {
    const day = new Date(
      now.getFullYear(),
      now.getMonth(),
      now.getDate() - offset,
    );
    const weekday = day.getDay() > 0 && day.getDay() < 6;
    const volume =
      offset === 5 ? 23 : weekday ? 7 + (next() % 6) : 2 + (next() % 4);
    for (let index = 0; index < volume; index++) {
      const request_id = uuid();
      const rag = (index + offset) % 3 === 1;
      const clock =
        offset === 0
          ? new Date(now.getTime() - (volume - index) * 23000)
          : new Date(
              day.getFullYear(),
              day.getMonth(),
              day.getDate(),
              8 + Math.floor((index * 10) / volume),
              next() % 60,
            );
      if (offset === 0 && dateKey(clock) !== dateKey(now)) continue;
      const failed = (offset * 17 + index) % 37 === 0;
      const blocked = !failed && rag && (offset + index) % 19 === 0;
      const active = offset === 0 && index >= volume - 3;
      const input = 2400 + (next() % 14500);
      const output = 500 + (next() % 3700);
      const thinking = 300 + (next() % 4800);
      const generated = new Decimal(input * 2 + (output + thinking) * 10)
        .div(1_000_000)
        .times(offset === 5 ? "2.3" : "1");
      const add = (
        operation: Operation,
        status: RecordStatus,
        cost: Decimal,
        start: Date,
      ) => {
        records.push({
          request_id,
          operation,
          kind: rag ? "rag" : "chat",
          status,
          model:
            operation === "embed"
              ? "gemini-embedding-001"
              : "gemini-3-flash-preview",
          input_tokens: operation === "embed" ? 200 + index * 41 : input,
          output_tokens:
            operation === "generate" && status === "completed" ? output : 0,
          thinking_tokens:
            operation === "generate" && status === "completed" ? thinking : 0,
          reserved_cost: cost.times("1.38").toFixed(6),
          actual_cost: status === "completed" ? cost.toFixed(6) : "0.000000",
          created_at: start.toISOString(),
          finalized_at:
            status === "reserved"
              ? undefined
              : new Date(
                  start.getTime() +
                    (operation === "embed" ? 74 : 680 + index * 137),
                ).toISOString(),
        });
      };
      if (rag)
        add(
          "embed",
          "completed",
          new Decimal(2 + ((index * 13 + offset) % 16)).div(10000),
          clock,
        );
      add(
        "generate",
        active
          ? "reserved"
          : failed
            ? "failed"
            : blocked
              ? "blocked"
              : "completed",
        generated,
        new Date(clock.getTime() + (rag ? 84 : 0)),
      );
    }
  }
  return records.sort((a, b) => b.created_at.localeCompare(a.created_at));
}

const sampleAsOf = new Date();
const records = generateSample(sampleAsOf);
const budget = "30.000000";

export const sampleRepository: ReportingRepository = {
  async report() {
    return { budget, records, asOf: sampleAsOf };
  },
  async tenants() {
    const thisMonth = dateKey(sampleAsOf).slice(0, 7);
    const completed = records.filter(
      (r) =>
        r.status === "completed" &&
        dateKey(new Date(r.created_at)).startsWith(thisMonth),
    );
    const outstanding = records.filter((r) => r.status === "reserved");
    return [
      {
        id: "sample-primary",
        name: "Atlas Workspace",
        monthly_budget: budget,
        spent: sum(completed, "actual_cost").toFixed(6),
        reserved: sum(outstanding, "reserved_cost").toFixed(6),
      },
      {
        id: "sample-search",
        name: "Search & Retrieval",
        monthly_budget: "25.000000",
        spent: "6.248109",
        reserved: "0.000000",
      },
      {
        id: "sample-staging",
        name: "Staging",
        monthly_budget: "8.000000",
        spent: "1.630024",
        reserved: "0.000000",
      },
    ];
  },
};

export async function demoQuery(
  query: string,
  top_k: number,
  scenario: RagResult["status"],
): Promise<RagResult> {
  await new Promise((resolve) => setTimeout(resolve, 350));
  const answer = scenario === "answered";
  return {
    status: scenario,
    answer: answer
      ? "The gateway checks tenant rate and budget limits before calling the model. It reserves an estimated cost, then replaces the reservation with actual provider usage when the request completes. If the provider fails, the gateway releases the reservation.\n\nEach usage record carries a request ID and operation, so you can trace embedding and generation independently."
      : null,
    citations: answer
      ? [
          {
            ref: ["gateway-handbook.pdf", 12],
            source: "gateway-handbook.pdf",
            page: 12,
          },
          {
            ref: ["cost-accounting.pdf", 4],
            source: "cost-accounting.pdf",
            page: 4,
          },
        ]
      : [],
    top_k,
    retrieved_count: scenario === "no_context" ? 0 : Math.min(top_k, 4),
    timings_ms: {
      embed: 28,
      retrieve: 37,
      generate: scenario === "no_context" ? 0 : 214,
    },
    embedding_tokens: Math.ceil(query.length / 4),
    request_id: crypto.randomUUID(),
    total_cost: answer ? "0.001248" : "0.000036",
  };
}

export function forecast(
  budget: Decimal,
  spent: Decimal,
  reserved: Decimal,
  elapsed: number,
) {
  return spent.gt(0)
    ? budget.minus(reserved).times(elapsed).div(spent).ceil()
    : null;
}
