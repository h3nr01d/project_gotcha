"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { SessionExpiredError } from "@/lib/backend";

type Result<T> = { key: string; data?: T; error?: unknown };

/**
 * Load data from the backend for the current `key` (any value that identifies the request,
 * e.g. upload id + filters). Stale responses are dropped; a lapsed session is left to the
 * redirect in backendFetch instead of showing an error.
 *
 * `keepPrevious` keeps showing the last data while a refresh or the next page loads
 * (used for polling, so the table does not flash back to a skeleton).
 */
export function useApi<T>(key: string, load: () => Promise<T>, { keepPrevious = false } = {}) {
  const [nonce, setNonce] = useState(0);
  const requestKey = `${key}#${nonce}`;
  const [result, setResult] = useState<Result<T>>({ key: "" });
  const loadRef = useRef(load);

  useEffect(() => {
    loadRef.current = load;
  });

  useEffect(() => {
    let current = true;
    loadRef.current().then(
      (data) => current && setResult({ key: requestKey, data }),
      (error) => current && !(error instanceof SessionExpiredError) && setResult({ key: requestKey, error }),
    );
    return () => {
      current = false;
    };
  }, [requestKey]);

  const reload = useCallback(() => setNonce((n) => n + 1), []);
  const fresh = result.key === requestKey;
  const data = fresh || keepPrevious ? result.data : undefined;
  return {
    data,
    error: fresh ? result.error : undefined,
    loading: !fresh && data === undefined,
    refreshing: !fresh && data !== undefined,
    reload,
  };
}
