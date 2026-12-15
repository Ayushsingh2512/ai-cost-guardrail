import axios from "axios";
import type { RagResult, Tenant } from "./data";
import { usePreferences, useSession } from "./state";

export const messages: Record<number, string> = {
  400: "The gateway rejected the request. Check your query or available budget.",
  401: "Your session is invalid or expired. Sign in again.",
  403: "The gateway did not authorize this request. Check your bearer token.",
  404: "The gateway could not find this resource. Check the tenant ID or gateway configuration.",
  422: "Check the form values and try again.",
  429: "The rate limit was reached. Wait a moment and try again.",
  502: "The model provider returned an error. Try again shortly.",
  503: "A gateway dependency is unavailable. Try again shortly.",
  504: "The model provider timed out. Try a shorter query or retry shortly.",
};
export function describeError(error: unknown) {
  if (!axios.isAxiosError(error)) return { text: error instanceof Error ? error.message : "Something went wrong. Try again.", offline: false };
  const code = error.response?.status;
  if (!code) return { text: "The gateway couldn’t be reached. Check the API address, network, and CORS configuration.", offline: true };
  const detail: unknown = error.response?.data?.detail;
  return { text: (messages[code] ?? "The gateway could not complete the request.") + (typeof detail === "string" ? " " + detail : ""), offline: false };
}

const http = axios.create({ timeout: 65000, headers: { Accept: "application/json" } });
http.interceptors.response.use(undefined, (error: unknown) => {
  if (axios.isAxiosError(error) && error.response?.status === 401) {
    usePreferences.getState().setDemo(false);
    useSession.getState().end(messages[401]);
  }
  return Promise.reject(error);
});
const base = () => usePreferences.getState().base;

export async function checkGateway() {
  await http.get("/", { baseURL: base(), timeout: 6000 });
}

export async function issueToken(tenant_id: string, user_id: string) {
  const { data } = await http.post<{ access_token: string; token_type: string }>("/token", undefined, {
    baseURL: base(), params: { tenant_id, user_id }, timeout: 10000,
  });
  if (typeof data?.access_token !== "string" || !data.access_token) throw new Error("The gateway did not return a token.");
  return data.access_token;
}

export async function queryGateway(query: string, top_k: number, token: string, signal: AbortSignal) {
  const { data } = await http.post<RagResult>("/api/v1/rag/query", { query, top_k }, {
    baseURL: base(), headers: { Authorization: "Bearer " + token }, signal,
  });
  return data;
}

export async function createGatewayTenant(name: string, monthly_budget: string): Promise<Tenant> {
  const { data } = await http.post<{ id: number; name: string; monthly_budget: number | string }>("/tenants/", undefined, {
    baseURL: base(), params: { name, monthly_budget },
  });
  return { id: String(data.id), name: data.name, monthly_budget, spent: "0.000000", reserved: "0.000000" };
}

