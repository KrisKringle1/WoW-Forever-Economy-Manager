export const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

// --- Types --------------------------------------------------------------------

export interface MarketSummary {
  item_id: number;
  name: string;
  icon: string;
  quality: number | null;
  umbral_url: string;
  scan_ts: number | null;
  min_buyout: number | null;
  min_buyout_formatted: string | null;
  median_30d: number | null;
  median_30d_formatted: string | null;
  mean_30d: number | null;
  std_dev: number | null;
  z_score: number | null;
  discount_pct: number | null;
  sample_count: number;
  quantity: number | null;
  sold_per_day: number | null;
}

export interface SniperItem extends MarketSummary {
  category: string;
  is_deal: boolean;
}

export interface WatchlistEntry {
  item_id: number;
  name: string;
  category: string;
  z_threshold: number;
  discount_pct_threshold: number;
  enabled: boolean;
  notes: string;
  market?: MarketSummary;
}

export interface WatchlistCreate {
  item_id: number;
  name?: string;
  category?: string;
  z_threshold?: number;
  discount_pct_threshold?: number;
  enabled?: boolean;
  notes?: string;
}

export type WatchlistUpdate = Partial<Omit<WatchlistCreate, "item_id">>;

export interface SearchResult {
  item_id: number;
  name: string;
  icon: string;
  quality: number;
  umbral_url: string;
  min_buyout: number | null;
  min_buyout_formatted: string | null;
  quantity: number | null;
  is_watched: boolean;
}

export interface ArbitrageRecipe {
  recipe_id: number;
  name: string;
  profession: string;
  product_item_id: number;
  umbral_url: string;
  product_qty: number;
  reagent_cost_formatted: string;
  net_revenue_formatted: string;
  net_profit: number;
  net_profit_formatted: string;
  roi_pct: number;
  sold_per_day: number | null;
}

export interface FishingZone {
  zone: string;
  level_range: string;
  notes: string;
  net_ev_copper_per_hour: number;
  net_ev_formatted: string;
  drops: {
    item_id: number;
    name: string;
    umbral_url: string;
    expected_per_hour: number;
    unit_price_formatted: string;
    ev_formatted: string;
  }[];
}

export interface HistoryPoint {
  ts: number;
  granularity: "1h" | "1d";
  min_buyout: number;
  market_value: number;
  median_price: number;
  quantity: number;
  sold_per_day: number | null;
}

// --- Helpers ------------------------------------------------------------------

export function formatCopper(copper: number | null | undefined): string {
  if (copper === null || copper === undefined || Number.isNaN(copper)) return "—";
  const total = Math.round(Math.abs(copper));
  const sign = copper < 0 ? "-" : "";
  const gold = Math.floor(total / 10_000);
  const silver = Math.floor((total % 10_000) / 100);
  const c = total % 100;
  const pad = (n: number) => n.toString().padStart(2, "0");
  if (gold > 0) return `${sign}${gold}g ${pad(silver)}s ${pad(c)}c`;
  if (silver > 0) return `${sign}${silver}s ${pad(c)}c`;
  return `${sign}${c}c`;
}

export function iconUrl(icon: string | null | undefined): string | null {
  return icon ? `https://wow.zamimg.com/images/wow/icons/medium/${icon}.jpg` : null;
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, detail || `Request failed (${res.status})`);
  }
  return (res.status === 204 ? undefined : await res.json()) as T;
}

// --- Endpoints ----------------------------------------------------------------

export const api = {
  sniperOpportunities: () => request<{ items: SniperItem[] }>("/api/sniper/opportunities"),
  arbitrage: (profession?: "cooking" | "alchemy") =>
    request<{ recipes: ArbitrageRecipe[] }>(
      `/api/arbitrage/cook-vs-raw${profession ? `?profession=${profession}` : ""}`,
    ),
  fishingZones: () => request<{ zones: FishingZone[] }>("/api/fishing/zones"),
  sync: () => request<Record<string, unknown>>("/api/etl/sync", { method: "POST" }),

  searchItems: (q: string, limit = 8, signal?: AbortSignal) =>
    request<{ results: SearchResult[] }>(
      `/api/items/search?q=${encodeURIComponent(q)}&limit=${limit}`,
      { signal },
    ),
  item: (itemId: number) => request<MarketSummary>(`/api/items/${itemId}`),
  history: (itemId: number, days: number) =>
    request<{ name: string; points: HistoryPoint[] }>(`/api/items/${itemId}/history?days=${days}`),

  watchlist: () => request<WatchlistEntry[]>("/api/watchlist"),
  addWatch: (payload: WatchlistCreate) =>
    request<WatchlistEntry>("/api/watchlist", { method: "POST", body: JSON.stringify(payload) }),
  updateWatch: (itemId: number, payload: WatchlistUpdate) =>
    request<WatchlistEntry>(`/api/watchlist/${itemId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteWatch: (itemId: number) =>
    request<void>(`/api/watchlist/${itemId}`, { method: "DELETE" }),
};
