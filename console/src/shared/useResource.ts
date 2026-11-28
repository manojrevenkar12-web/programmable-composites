import { useCallback, useEffect, useRef, useState } from "react";

export type Resource<T> =
  | { status: "loading"; data?: undefined; error?: undefined }
  | { status: "error"; data?: T; error: Error }
  | { status: "ready"; data: T; error?: undefined };

/** Loads, keeps the last good data while refreshing, refreshes on an interval if asked. */
export function useResource<T>(load: () => Promise<T>, deps: unknown[] = [], refreshMs?: number) {
  const [state, setState] = useState<Resource<T>>({ status: "loading" });
  const ref = useRef(load);
  ref.current = load;
  const reload = useCallback(() => {
    ref
      .current()
      .then((data) => setState({ status: "ready", data }))
      .catch((error: Error) => setState((s) => ({ status: "error", error, data: s.data })));
  }, []);
  useEffect(() => {
    setState({ status: "loading" });
    reload();
    if (!refreshMs) return;
    const t = setInterval(reload, refreshMs);
    return () => clearInterval(t);
  }, [reload, refreshMs, ...deps]);
  return { ...state, reload };
}
