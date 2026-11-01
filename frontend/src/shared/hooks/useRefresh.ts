import { useCallback, useEffect, useRef, useState } from "react";

/**
 * A refresh keeps its spinner up for at least this long. That makes the
 * animation readable on fast backends and doubles as the cooldown that stops
 * a second click from starting another request.
 */
const MIN_BUSY_MS = 1_000;

export interface RefreshControl {
  busy: boolean;
  refresh: () => Promise<void>;
}

export function useRefresh(run: () => Promise<unknown>): RefreshControl {
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);
  const timerRef = useRef<number | null>(null);
  const runRef = useRef(run);
  const mountedRef = useRef(true);

  useEffect(() => {
    runRef.current = run;
  }, [run]);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      if (timerRef.current !== null) window.clearTimeout(timerRef.current);
      busyRef.current = false;
    };
  }, []);

  const refresh = useCallback(async () => {
    if (busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    const started = performance.now();
    try {
      await runRef.current();
    } finally {
      if (mountedRef.current) {
        const wait = Math.max(0, MIN_BUSY_MS - (performance.now() - started));
        timerRef.current = window.setTimeout(() => {
          timerRef.current = null;
          busyRef.current = false;
          setBusy(false);
        }, wait);
      }
    }
  }, []);

  return { busy, refresh };
}

/**
 * Refreshes once when a page mounts, so switching pages never lands on data
 * that went stale while the page was closed.
 */
export function useRefreshOnMount(refresh: () => Promise<void>): void {
  const fired = useRef(false);

  useEffect(() => {
    if (fired.current) return;
    fired.current = true;
    void refresh();
  }, [refresh]);
}
