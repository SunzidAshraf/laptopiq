import { useSyncExternalStore } from "react";

/** The page addresses: "/" is the chat, "/laptops" the list, "/laptops/12" one laptop. */
const CHANGED = "laptopiq-address";
const scrolls = new Map<string, number>();
let current = address();

function address() {
  return typeof window === "undefined" ? "/" : window.location.pathname + window.location.search;
}

if (typeof window !== "undefined") {
  window.history.scrollRestoration = "manual";
  window.addEventListener("popstate", () => {
    scrolls.set(current, window.scrollY);
    current = address();
    window.dispatchEvent(new Event(CHANGED));
  });
}

export function navigate(to: string, { replace = false, stay = false } = {}) {
  if (to === current) return;
  scrolls.set(current, window.scrollY);
  window.history[replace ? "replaceState" : "pushState"](null, "", to);
  current = to;
  if (stay) scrolls.delete(to); else scrolls.set(to, 0);
  window.dispatchEvent(new Event(CHANGED));
}

/** Where this address was scrolled to when it was left, for the Back button. */
export function restoreScroll(of: string) {
  const top = scrolls.get(of);
  if (top !== undefined) window.scrollTo(0, top);
  scrolls.delete(of);
}

const subscribe = (tell: () => void) => {
  window.addEventListener(CHANGED, tell);
  return () => window.removeEventListener(CHANGED, tell);
};
export const useAddress = () => useSyncExternalStore(subscribe, () => current);

export type Route = { page: "chat" } | { page: "browse"; query: string }
  | { page: "laptop"; id: string; query: string } | { page: "missing" };

export function route(of: string): Route {
  const [path = "/", query = ""] = of.split(/\?(.*)/s);
  const parts = path.split("/").filter(Boolean);
  if (!parts.length) return { page: "chat" };
  if (parts[0] === "laptops" && parts.length === 1) return { page: "browse", query };
  if (parts[0] === "laptops" && parts.length === 2 && /^\d+$/.test(parts[1]!)) {
    return { page: "laptop", id: parts[1]!, query };
  }
  return { page: "missing" };
}
