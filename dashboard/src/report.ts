import { useCallback, useEffect, useState } from "react";

type Result<T> =
  | { state: "loading" }
  | { state: "ready"; value: T }
  | { state: "error"; text: string };

export function useReport<T>(load: () => Promise<T>) {
  const [result, setResult] = useState<Result<T>>({ state: "loading" });
  const [attempt, setAttempt] = useState(0);
  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  useEffect(() => {
    let active = true;
    setResult({ state: "loading" });
    load().then(
      (value) => {
        if (active) setResult({ state: "ready", value });
      },
      () => {
        if (active)
          setResult({
            state: "error",
            text: "Reporting data could not be loaded. Try again.",
          });
      },
    );
    return () => {
      active = false;
    };
  }, [load, attempt]);
  return { result, retry };
}
