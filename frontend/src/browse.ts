import type { Facets } from "./api";

/** Changes one filter in the address. Goes back to page 1, unless the page itself is changed. */
export function change(query: string, name: string, value: string | string[] | null): string {
  const next = new URLSearchParams(query);
  next.delete(name);
  for (const one of value === null ? [] : [value].flat()) if (one !== "") next.append(name, one);
  if (name !== "page") next.delete("page");
  return next.toString();
}

export function toggle(query: string, name: string, value: string): string {
  const now = new URLSearchParams(query).getAll(name);
  return change(query, name, now.includes(value) ? now.filter((v) => v !== value) : [...now, value]);
}

/** Switches the currency and keeps the budget the same amount of money. */
export function switchCurrency(query: string, to: "usd" | "bdt", rate: number): string {
  const old = new URLSearchParams(query);
  if ((old.get("currency") ?? "usd") === to) return query;
  let next = change(query, "currency", to === "usd" ? null : to);
  for (const name of ["price_min", "price_max"]) {
    const amount = Number(old.get(name));
    if (amount) next = change(next, name, String(Math.round(to === "bdt" ? amount * rate : amount / rate)));
  }
  return next;
}

export const SCREENS: [string, string, string][] = [
  ["Up to 13.9 inches", "", "13.9"], ["14 to 14.9 inches", "14", "14.9"],
  ["15 to 16.9 inches", "15", "16.9"], ["17 inches and more", "17", ""]];

export function screen(query: string, choice: string): string {
  const [, min = "", max = ""] = SCREENS.find(([name]) => name === choice) ?? [];
  return change(change(query, "screen_min", min), "screen_max", max);
}

export function chosenScreen(query: string): string {
  const now = new URLSearchParams(query);
  return SCREENS.find(([, min, max]) => (min || max)
    && min === (now.get("screen_min") ?? "") && max === (now.get("screen_max") ?? ""))?.[0] ?? "";
}

export const NAMES: Record<string, string> = {
  windows: "Windows", dos: "DOS (no Windows)", chromeos: "ChromeOS", macos: "macOS", linux: "Linux",
  android: "Android", eshell: "EFI shell (no Windows)",
  dedicated: "Dedicated graphics", integrated: "Integrated graphics",
};
export const nameOf = (value: string) => NAMES[value] ?? value;

/** One removable tag for each filter in the address, with the address that is left without it. */
export function activeFilters(query: string, facets: Facets | null): { label: string; without: string }[] {
  const now = new URLSearchParams(query);
  const money = (amount: string) =>
    (now.get("currency") === "bdt" ? "৳" : "$") + Number(amount).toLocaleString("en-US");
  const found: { label: string; without: string }[] = [];
  const one = (name: string, label: (value: string) => string) => {
    const value = now.get(name);
    if (value) found.push({ label: label(value), without: change(query, name, null) });
  };
  one("q", (v) => `“${v}”`);
  one("price_min", (v) => `From ${money(v)}`);
  one("price_max", (v) => `Up to ${money(v)}`);
  for (const name of ["brand", "cpu", "panel", "os"]) {
    for (const value of now.getAll(name)) {
      found.push({ label: nameOf(value), without: toggle(query, name, value) });
    }
  }
  one("graphics", nameOf);
  one("ram_min", (v) => `${v} GB RAM or more`);
  one("storage_min", (v) => `${Number(v) >= 1024 ? `${Number(v) / 1024} TB` : `${v} GB`} storage or more`);
  const inches = chosenScreen(query);
  if (inches) found.push({ label: inches, without: screen(query, "") });
  else {
    one("screen_min", (v) => `${v} inches or more`);
    one("screen_max", (v) => `Up to ${v} inches`);
  }
  one("weight_max", (v) => `Up to ${v} kg`);
  if (now.get("touch") === "true") found.push({ label: "Touchscreen", without: change(query, "touch", null) });
  if (now.get("reviewed") === "true") {
    found.push({ label: `With a review${facets ? ` (${facets.reviewed.toLocaleString("en-US")})` : ""}`,
      without: change(query, "reviewed", null) });
  }
  return found;
}

/** Keeps what is not a filter: the use, the order and the currency. */
export function clearFilters(query: string): string {
  const old = new URLSearchParams(query);
  const next = new URLSearchParams();
  for (const name of ["use", "sort", "currency"]) if (old.get(name)) next.set(name, old.get(name)!);
  return next.toString();
}

/** The address of a laptop's own page, keeping the use and the currency. */
export function laptopAddress(id: number, query = ""): string {
  const old = new URLSearchParams(query);
  const next = new URLSearchParams();
  for (const name of ["use", "currency"]) if (old.get(name)) next.set(name, old.get(name)!);
  return `/laptops/${id}${next.size ? `?${next}` : ""}`;
}
