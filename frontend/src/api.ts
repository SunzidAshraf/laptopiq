export interface Filter {
  field: string;
  op: string;
  value: number | string[];
  label: string;
  source: string;
}

export interface Preference {
  name: string;
  field: string;
  op: string;
  value: number;
  source: string;
}

export interface ChatState {
  filters: Filter[];
  preferences: Preference[];
  text: string;
  use: string | null;
  by_price: boolean;
  ignore_price: boolean;
  taka: boolean;
  shown: number[];
  seen: string[];
  focus: number | null;
}

export interface Laptop {
  id: number;
  brand: string;
  model: string;
  price: string;
  price_usd: number | null;
  cpu_name: string | null;
  gpu: string | null;
  gpu_type: string | null;
  ram_gb: number | null;
  storage_gb: number | null;
  screen_inches: number | null;
  resolution_width: number | null;
  resolution_height: number | null;
  refresh_hz: number | null;
  panel_type: string | null;
  touchscreen: number | null;
  battery_wh: number | null;
  weight_kg: number | null;
  os: string | null;
  source: string;
  low_price: boolean;
  has_own_review: boolean;
  fit: {
    score: number;
    use: string;
    label: string;
    parts: Record<string, number | null>;
    weights: Record<string, number>;
  };
  praise: string[];
  pros: string[];
  cons: string[];
  labels_only: boolean; // short labels in place of the review's own words
  similar_models: number;
  misses: string;
}

export interface Reply {
  kind: "message" | "results" | "details" | "comparison";
  text: string;
  state: ChatState;
  laptops: Laptop[];
  notes: string[];
  suggestions: string[];
  written_by: "rules" | "ai";
}

export interface Facets {
  brand: { value: string; count: number }[];
  cpu_maker: { value: string; count: number }[];
  os: { value: string; count: number }[];
  panel_type: { value: string; count: number }[];
  gpu_type: { value: string; count: number }[];
  total: number;
  reviewed: number;
  bdt_per_usd: number;
  uses: Record<string, string>;
}

export interface LaptopPage {
  laptops: Laptop[];
  total: number;
  unknown: number;
  page: number;
  pages: number;
}

export interface Details {
  laptop: Laptop & {
    cpu: string | null;
    cpu_cores: number | null;
    gpu_vram_gb: number | null;
    ssd_gb: number | null;
    hdd_gb: number | null;
    brightness_nits: number | null;
    dimension_width_mm: number | null;
    dimension_depth_mm: number | null;
    dimension_height_mm: number | null;
    connectivity: string | null;
    camera: string | null;
    extras: string | null;
    ram_status: string | null;
    storage_status: string | null;
    scores: { use: string; label: string; score: number }[];
  };
  variants: Laptop[];
  variant_count: number;
  alternatives: Laptop[];
}

export const EMPTY: ChatState = {
  filters: [], preferences: [], text: "", use: null, by_price: false, ignore_price: false,
  taka: false, shown: [], seen: [], focus: null,
};

/** Whether some messages go to an AI service. The page says so when they do. */
export async function usesAi(): Promise<boolean> {
  try {
    const health = await (await fetch("/api/health")).json();
    return Boolean(health.ai_reading || health.ai_wording);
  } catch {
    return false;
  }
}

export async function send(message: string, state: ChatState): Promise<Reply> {
  let response: Response;
  try {
    response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, state }),
      signal: AbortSignal.timeout(30_000),
    });
  } catch {
    throw new Error("I can't reach the server. Check that it is running, then try again.");
  }
  if (response.status === 429) throw new Error("Too many messages. Please wait a minute.");
  if (response.status === 422) throw new Error("I couldn't read that. Please start over.");
  if (!response.ok) throw new Error("Something went wrong on the server. Please try again.");
  return (await response.json()) as Reply;
}

const cache = new Map<string, unknown>();
export const cached = <T,>(url: string) => cache.get(url) as T | undefined;

export async function get<T>(url: string, signal: AbortSignal): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url, { signal: AbortSignal.any([signal, AbortSignal.timeout(30_000)]) });
  } catch (error) {
    if (signal.aborted) throw error;
    throw new Error("I can't reach the server. Check that it is running, then try again.");
  }
  if (response.status === 404) throw new Error("There is no laptop with this number.");
  if (response.status === 422) throw new Error("This address has a filter I can't read.");
  if (response.status === 429) throw new Error("Too many requests. Please wait a minute.");
  if (!response.ok) throw new Error("Something went wrong on the server. Please try again.");
  const data = (await response.json()) as T;
  if (cache.size > 60) cache.clear();
  cache.set(url, data);
  return data;
}
