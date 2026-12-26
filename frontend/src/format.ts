import type { ChatState, Laptop } from "./api";

const UNKNOWN = "Not known";

export const storage = (gb: number | null) =>
  gb === null ? UNKNOWN : gb >= 1000 ? `${+(gb / 1024).toFixed(1)} TB` : `${gb} GB`;

export const SPECS: [string, (l: Laptop) => string][] = [
  ["Processor", (l) => l.cpu_name ?? UNKNOWN],
  ["Graphics", (l) => l.gpu ?? UNKNOWN],
  ["RAM", (l) => (l.ram_gb === null ? UNKNOWN : `${l.ram_gb} GB`)],
  ["Storage", (l) => storage(l.storage_gb)],
  ["Screen", (l) => {
    const parts = [
      l.screen_inches && `${l.screen_inches}"`,
      l.panel_type,
      l.resolution_width && l.resolution_height && `${l.resolution_width} × ${l.resolution_height}`,
      l.refresh_hz && `${l.refresh_hz} Hz`,
    ].filter(Boolean);
    return parts.join(" · ") || UNKNOWN;
  }],
  ["Weight", (l) => (l.weight_kg === null ? UNKNOWN : `${+l.weight_kg.toFixed(2)} kg`)],
  ["Battery", (l) => (l.battery_wh === null ? UNKNOWN : `${l.battery_wh} Wh`)],
  ["Touchscreen", (l) => (l.touchscreen === null ? UNKNOWN : l.touchscreen ? "Yes" : "No")],
];

/** Where the specs and review points come from. The public demo has labels, never review text. */
export const reviewSource = (l: Laptop) => (l.labels_only
  ? "Specs: Notebookcheck. The review points are short labels made for this demo, not quotes."
  : "Specs and review points: Notebookcheck.");

/** One removable tag for each condition, with the state that is left when it is removed. */
export function tags(state: ChatState): { label: string; without: ChatState }[] {
  return [
    ...(state.use
      ? [{ label: `For ${state.use === "creative" ? "editing and design" : state.use}`,
          without: { ...state, use: null } }]
      : []),
    ...state.filters.map((f, i) => ({
      label: f.label,
      without: { ...state, filters: state.filters.filter((_, j) => j !== i) },
    })),
    ...state.preferences.map((p, i) => ({
      label: `Prefer ${p.name}`,
      without: { ...state, preferences: state.preferences.filter((_, j) => j !== i) },
    })),
    ...(state.text
      ? [{ label: `Reviews mention: ${state.text}`, without: { ...state, text: "" } }]
      : []),
    ...(state.by_price
      ? [{ label: "Cheapest first", without: { ...state, by_price: false } }]
      : []),
    ...(state.ignore_price
      ? [{ label: "Power over price", without: { ...state, ignore_price: false } }]
      : []),
  ];
}

export const isEmpty = (s: ChatState) =>
  !s.filters.length && !s.preferences.length && !s.text && !s.use;

/** Splits '**bold** text' so it can be shown without inserting HTML. */
export const bold = (text: string) =>
  text.split(/\*\*(.+?)\*\*/).map((part, i) => ({ part, strong: i % 2 === 1 }));
