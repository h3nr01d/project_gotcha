"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { SessionExpiredError } from "@/lib/backend";

type Result<T> = { key: string; data?: T; error?: unknown };

/**
 * Load data from the backend for the current `key` (any value that identifies the request,
 * e.g. upload id + filters). Stale responses are dropped; a lapsed session is left to the
 * redirect in backendFetch instead of showing an error.
 */
export function useApi<T>(key: string, load: () => Promise<T>) {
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
  return {
    data: fresh ? result.data : undefined,
    error: fresh ? result.error : undefined,
    loading: !fresh,
    reload,
  };
}
