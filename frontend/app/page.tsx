"use client";

import { useEffect, useState } from "react";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

interface SniperItem {
  item_id: number;
  name: string;
  category: string;
  umbral_url: string;
  min_buyout: number;
  min_buyout_formatted: string;
  median_30d: number;
  median_30d_formatted: string;
  z_score: number;
  discount_pct: number;
  quantity: number;
  sold_per_day: number | null;
  is_deal: boolean;
}

interface ArbitrageRecipe {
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

interface FishingZone {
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

interface HistoryPoint {
  ts: number;
  min_buyout: number;
  median_price: number;
  quantity: number;
}

function PriceChart({ points, name }: { points: HistoryPoint[]; name: string }) {
  if (!points.length) {
    return (
      <div className="flex h-44 items-center justify-center text-sm text-slate-400">
        Select an item to view its 30-day price trend
      </div>
    );
  }
  const width = 640;
  const height = 180;
  const pad = 16;
  const prices = points.map((p) => p.median_price || p.min_buyout);
  const minVal = Math.min(...prices);
  const maxVal = Math.max(...prices);
  const span = maxVal - minVal || 1;

  const coords = points.map((p, idx) => {
    const x = pad + (idx / Math.max(1, points.length - 1)) * (width - pad * 2);
    const y = height - pad - (( (p.median_price || p.min_buyout) - minVal) / span) * (height - pad * 2);
    return `${x},${y}`;
  });

  return (
    <div>
      <div className="mb-2 flex items-center justify-between text-xs text-slate-400">
        <span>{name} — {points.length} data points</span>
        <span>
          Range: {(minVal / 10000).toFixed(2)}g – {(maxVal / 10000).toFixed(2)}g
        </span>
      </div>
      <svg viewBox={`0 0 ${width} ${height}`} className="h-44 w-full rounded-lg bg-slate-950/60 p-2">
        <polyline
          fill="none"
          stroke="#10b981"
          strokeWidth="2.5"
          points={coords.join(" ")}
        />
      </svg>
    </div>
  );
}

export default function DashboardPage() {
  const [sniperItems, setSniperItems] = useState<SniperItem[]>([]);
  const [recipes, setRecipes] = useState<ArbitrageRecipe[]>([]);
  const [zones, setZones] = useState<FishingZone[]>([]);
  const [selectedItem, setSelectedItem] = useState<{ id: number; name: string } | null>(null);
  const [historyPoints, setHistoryPoints] = useState<HistoryPoint[]>([]);
  const [profFilter, setProfFilter] = useState<"all" | "cooking" | "alchemy">("all");
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function loadAll() {
    try {
      setError(null);
      const profQuery = profFilter === "all" ? "" : `?profession=${profFilter}`;
      const [sniperRes, arbRes, zoneRes] = await Promise.all([
        fetch(`${API_BASE}/api/sniper/opportunities`),
        fetch(`${API_BASE}/api/arbitrage/cook-vs-raw${profQuery}`),
        fetch(`${API_BASE}/api/fishing/zones`),
      ]);
      if (!sniperRes.ok || !arbRes.ok || !zoneRes.ok) {
        throw new Error("Backend API returned an error");
      }
      const sniperData = await sniperRes.json();
      const arbData = await arbRes.json();
      const zoneData = await zoneRes.json();
      setSniperItems(sniperData.items ?? []);
      setRecipes(arbData.recipes ?? []);
      setZones(zoneData.zones ?? []);
      if (!selectedItem && sniperData.items?.length) {
        const first = sniperData.items[0];
        setSelectedItem({ id: first.item_id, name: first.name });
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load data");
    }
  }

  useEffect(() => {
    loadAll();
  }, [profFilter]);

  useEffect(() => {
    if (!selectedItem) return;
    fetch(`${API_BASE}/api/items/${selectedItem.id}/history?days=30`)
      .then((r) => (r.ok ? r.json() : { points: [] }))
      .then((d) => setHistoryPoints(d.points ?? []))
      .catch(() => setHistoryPoints([]));
  }, [selectedItem]);

  async function handleSync() {
    setSyncing(true);
    try {
      await fetch(`${API_BASE}/api/etl/sync`, { method: "POST" });
      await loadAll();
    } finally {
      setSyncing(false);
    }
  }

  return (
    <main className="mx-auto max-w-7xl space-y-8 px-4 py-8">
      <header className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-6">
        <div>
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-bold tracking-tight text-white">
              Forever Fish &amp; Flip
            </h1>
            <span className="rounded-full bg-emerald-500/15 px-3 py-1 text-xs font-medium text-emerald-300 ring-1 ring-emerald-500/30">
              US · PvP (Set A) · Alliance · House 110
            </span>
          </div>
          <p className="mt-1 text-sm text-slate-400">
            Level 50 Rogue Gold Analytics — AH Sniper, Cook vs. Raw Arbitrage &amp; Fishing Zone EV
          </p>
        </div>
        <button
          onClick={handleSync}
          disabled={syncing}
          className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-emerald-500 disabled:opacity-50"
        >
          {syncing ? "Syncing..." : "Sync Live AH"}
        </button>
      </header>

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-950/40 p-4 text-sm text-rose-200">
          {error} — make sure the FastAPI backend is running on {API_BASE}.
        </div>
      )}

      {/* Fishing Zone Gold/Hr Planner */}
      <section className="space-y-3">
        <h2 className="text-lg font-semibold text-white">Fishing Zone Gold/Hr Planner</h2>
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
          {zones.map((z) => (
            <div
              key={z.zone}
              className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 shadow-sm"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h3 className="font-semibold text-white">{z.zone}</h3>
                  <span className="text-xs text-slate-400">Lvl {z.level_range}</span>
                </div>
                <span className="rounded-md bg-amber-500/15 px-2 py-1 text-sm font-bold text-amber-300">
                  {z.net_ev_formatted}/hr
                </span>
              </div>
              <p className="mt-2 text-xs text-slate-400">{z.notes}</p>
              <ul className="mt-3 space-y-1 border-t border-slate-800 pt-2 text-xs">
                {z.drops.map((d) => (
                  <li key={d.item_id} className="flex justify-between text-slate-300">
                    <a
                      href={d.umbral_url}
                      target="_blank"
                      rel="noreferrer"
                      className="hover:text-emerald-400 hover:underline"
                    >
                      {d.name} ({d.expected_per_hour}/hr)
                    </a>
                    <span className="text-slate-400">{d.ev_formatted}</span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </section>

      {/* Sniper Opportunity Feed + Trend Chart */}
      <section className="grid gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2 space-y-3">
          <h2 className="text-lg font-semibold text-white">
            Sniper Watchlist &amp; Market Anomalies
          </h2>
          <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-900/70">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                <tr>
                  <th className="px-4 py-3">Item</th>
                  <th className="px-4 py-3">Buyout</th>
                  <th className="px-4 py-3">30d Median</th>
                  <th className="px-4 py-3">Discount</th>
                  <th className="px-4 py-3">Z-Score</th>
                  <th className="px-4 py-3">Qty</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {sniperItems.map((item) => (
                  <tr
                    key={item.item_id}
                    onClick={() => setSelectedItem({ id: item.item_id, name: item.name })}
                    className="cursor-pointer transition hover:bg-slate-800/50"
                  >
                    <td className="px-4 py-2.5 font-medium text-white">
                      <a
                        href={item.umbral_url}
                        target="_blank"
                        rel="noreferrer"
                        onClick={(e) => e.stopPropagation()}
                        className="hover:text-emerald-400 hover:underline"
                      >
                        {item.name}
                      </a>
                      {item.is_deal && (
                        <span className="ml-2 rounded bg-emerald-500/20 px-1.5 py-0.5 text-[10px] font-bold text-emerald-300">
                          SNIPE
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-2.5 text-amber-300">{item.min_buyout_formatted}</td>
                    <td className="px-4 py-2.5 text-slate-300">{item.median_30d_formatted}</td>
                    <td
                      className={`px-4 py-2.5 font-medium ${
                        item.discount_pct > 0 ? "text-emerald-400" : "text-rose-400"
                      }`}
                    >
                      {item.discount_pct > 0 ? `-${item.discount_pct.toFixed(1)}%` : `+${Math.abs(item.discount_pct).toFixed(1)}%`}
                    </td>
                    <td className="px-4 py-2.5 text-slate-300">{item.z_score.toFixed(2)}σ</td>
                    <td className="px-4 py-2.5 text-slate-400">{item.quantity}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="space-y-3">
          <h2 className="text-lg font-semibold text-white">30-Day Price Trend</h2>
          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
            <PriceChart
              points={historyPoints}
              name={selectedItem?.name ?? "No item selected"}
            />
          </div>
        </div>
      </section>

      {/* Cook vs. Raw Arbitrage */}
      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-semibold text-white">
            Cook &amp; Alchemy vs. Raw Arbitrage (After 5% AH Cut)
          </h2>
          <div className="flex gap-2 text-xs">
            {(["all", "cooking", "alchemy"] as const).map((tab) => (
              <button
                key={tab}
                onClick={() => setProfFilter(tab)}
                className={`rounded-lg px-3 py-1.5 font-medium capitalize transition ${
                  profFilter === tab
                    ? "bg-emerald-600 text-white"
                    : "bg-slate-800 text-slate-300 hover:bg-slate-700"
                }`}
              >
                {tab}
              </button>
            ))}
          </div>
        </div>

        <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-900/70">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Recipe</th>
                <th className="px-4 py-3">Profession</th>
                <th className="px-4 py-3">Reagent Cost</th>
                <th className="px-4 py-3">Net Sale (95%)</th>
                <th className="px-4 py-3">Net Profit</th>
                <th className="px-4 py-3">ROI</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {recipes.map((r) => (
                <tr key={r.recipe_id} className="hover:bg-slate-800/40">
                  <td className="px-4 py-2.5 font-medium text-white">
                    <a
                      href={r.umbral_url}
                      target="_blank"
                      rel="noreferrer"
                      className="hover:text-emerald-400 hover:underline"
                    >
                      {r.name}
                    </a>
                    {r.product_qty > 1 && (
                      <span className="ml-1 text-xs text-slate-400">×{r.product_qty}</span>
                    )}
                  </td>
                  <td className="px-4 py-2.5 capitalize text-slate-300">{r.profession}</td>
                  <td className="px-4 py-2.5 text-slate-300">{r.reagent_cost_formatted}</td>
                  <td className="px-4 py-2.5 text-slate-300">{r.net_revenue_formatted}</td>
                  <td
                    className={`px-4 py-2.5 font-semibold ${
                      r.net_profit > 0 ? "text-emerald-400" : "text-rose-400"
                    }`}
                  >
                    {r.net_profit_formatted}
                  </td>
                  <td className="px-4 py-2.5 text-slate-300">{r.roi_pct.toFixed(1)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <footer className="border-t border-slate-800 pt-6 text-center text-xs text-slate-400">
        Auction House{" "}
        <a
          href="https://umbralmarket.com/forever"
          target="_blank"
          rel="noreferrer"
          className="text-emerald-400 underline"
        >
          Data by Umbral Market
        </a>{" "}
        · Read-only external analytics for World of Warcraft: Forever.
      </footer>
    </main>
  );
}
