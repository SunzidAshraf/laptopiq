import { useEffect, useState } from "react";
import { cached, get } from "./api";

/** Loads an address. While a new one loads, the last result stays, marked as busy. */
export function useGet<T>(url: string) {
  const [last, setLast] = useState<{ url: string; data?: T; error?: string }>({ url: "" });
  const [tries, setTries] = useState(0);
  const now = last.url === url ? last : { url, data: cached<T>(url) };
  const ready = now.data !== undefined || now.error !== undefined;

  useEffect(() => {
    const known = cached<T>(url);
    if (known !== undefined) {
      setLast({ url, data: known });
      return;
    }
    const stop = new AbortController();
    get<T>(url, stop.signal).then(
      (data) => setLast({ url, data }),
      (error: unknown) => {
        if (!stop.signal.aborted) {
          setLast({ url, error: error instanceof Error ? error.message : "Something went wrong." });
        }
      });
    return () => stop.abort();
  }, [url, tries]);

  return {
    data: ready ? now.data : last.data, error: now.error, busy: !ready,
    retry: () => { setLast({ url: "" }); setTries((n) => n + 1); },
  };
}
