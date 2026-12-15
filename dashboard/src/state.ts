import { create } from "zustand";
import { persist } from "zustand/middleware";
export const demo = /^\/app\/demo(?:\/|$)/.test(location.pathname);
type Theme = "light" | "dark";
export const usePreferences = create<{
  theme: Theme;
  setTheme: (theme: Theme) => void;
}>()(
  persist((set) => ({ theme: "dark", setTheme: (theme) => set({ theme }) }), {
    name: "guardrail-appearance",
  }),
);
