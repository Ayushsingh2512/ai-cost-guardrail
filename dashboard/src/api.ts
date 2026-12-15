import axios from "axios";
import { demo } from "./state";
import { sampleRepository, type Usage, type RagResult } from "./data";
const messages: Record<number, string> = {
  401: "Sign in again or check your credentials.",
  402: "Monthly plan limit reached. Review Billing.",
  403: "You don’t have permission for this action.",
  409: "This change conflicts with your current organisation settings.",
  422: "Check the fields and try again.",
  429: "Rate limit reached. Wait before retrying.",
  502: "Provider unavailable. Retry shortly.",
  504: "Provider timed out. Try a shorter query.",
};
export function describeError(error: unknown) {
  if (!axios.isAxiosError(error))
    return { text: "Unable to complete the request.", offline: false };
  const status = error.response?.status;
  const detail = error.response?.data?.detail;
  return {
    text: status
      ? (messages[status] ??
        (typeof detail === "string" ? detail : "Service unavailable."))
      : "Cannot reach the gateway.",
    offline: !status,
  };
}
export const api = axios.create({
  baseURL: "/api",
  timeout: 65000,
  headers: { "X-Guardrail": "1" },
});
api.interceptors.request.use((config) => {
  if (demo) throw Error("Read-only demo");
  return config;
});
let refreshing: Promise<unknown> | undefined;
api.interceptors.response.use(undefined, async (error) => {
  const config = error.config;
  if (
    error.response?.status !== 401 ||
    !config ||
    config.url.startsWith("/auth/")
  )
    throw error;
  if (!config.retried && !config.headers.Authorization) {
    config.retried = true;
    try {
      refreshing ??= api.post("/auth/refresh").finally(() => {
        refreshing = undefined;
      });
      await refreshing;
      return api(config);
    } catch {
      /* A rejected refresh ends the browser session. */
    }
  }
  location.replace("/app/login?expired=1");
  throw error;
});
export async function queryGateway(
  query: string,
  top_k: number,
  signal: AbortSignal,
) {
  return (
    await api.post<RagResult>("/v1/rag/query", { query, top_k }, { signal })
  ).data;
}
export type Summary = {
  budget: string;
  spent: string;
  reserved: string;
  active: number;
  rag: number;
  daily: { day: string; cost: string }[];
  breakdown: { operation: string; cost: string }[];
};
export async function report(all = false) {
  if (demo) return sampleRepository.report();
  const [summary, first] = await Promise.all([
    api.get<Summary>("/summary"),
    api.get<{ items: Usage[]; total: number }>("/usage", {
      params: { size: all ? 500 : 5 },
    }),
  ]);
  const records = first.data.items;
  if (all)
    for (let page = 2; page <= Math.ceil(first.data.total / 500); page++) {
      records.push(
        ...(await api.get("/usage", { params: { size: 500, page } })).data
          .items,
      );
    }
  const ragIds = new Set(
    records.filter((r) => r.operation === "embed").map((r) => r.request_id),
  );
  records.forEach((r) => (r.kind = ragIds.has(r.request_id) ? "rag" : "chat"));
  return {
    summary: summary.data,
    records,
    budget: summary.data.budget,
    asOf: new Date(),
  };
}
export const ledgerReport = () => report(true);
export type Identity = {
  email: string;
  tenant_id: number;
  role: string;
  organisations: { id: number; name: string; role: string }[];
};
export async function identity(): Promise<Identity> {
  if (demo)
    return {
      email: "Live demo",
      tenant_id: 0,
      role: "member",
      organisations: [{ id: 0, name: "Atlas Workspace", role: "member" }],
    };
  const user = (await api.get<Identity>("/me")).data;
  api.defaults.headers.common["X-Organisation"] = String(user.tenant_id);
  return user;
}
