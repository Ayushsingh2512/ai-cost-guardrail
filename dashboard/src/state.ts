import { create } from "zustand";
import { persist } from "zustand/middleware";

export const defaultBase = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";
export const devBuild = import.meta.env.DEV;
type Theme = "dark" | "light";
type Preferences = {
  theme: Theme;
  base: string;
  demo: boolean;
  setTheme(theme: Theme): void;
  setBase(base: string): void;
  setDemo(demo: boolean): void;
};
export const usePreferences = create<Preferences>()(persist((set) => ({
  theme: "dark", base: defaultBase, demo: false,
  setTheme: (theme) => set({ theme }),
  setBase: (base) => set({ base }),
  setDemo: (demo) => set({ demo }),
}), { name: "guardrail-preferences" }));

type Session = { token: string | null; notice: string; start(token: string): void; end(notice?: string): void };
export const useSession = create<Session>((set) => ({
  token: sessionStorage.getItem("guardrail-session"), notice: "",
  start: (token) => {
    sessionStorage.setItem("guardrail-session", token);
    set({ token, notice: "" });
  },
  end: (notice = "") => {
    sessionStorage.removeItem("guardrail-session");
    set({ token: null, notice });
  },
}));

export function validBase(value: string) {
  if (/^\/(?!\/)[\w/-]+$/.test(value)) return true;
  try { const url = new URL(value); return ["http:", "https:"].includes(url.protocol) && !url.username && !url.password && !url.hash && !url.search; }
  catch { return false; }
}
