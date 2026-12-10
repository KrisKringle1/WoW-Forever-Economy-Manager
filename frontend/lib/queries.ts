"use client";

import { notifications } from "@mantine/notifications";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  api,
  type BacktestRequest,
  type SearchParams,
  type TradeCreate,
  type WatchlistCreate,
  type WatchlistUpdate,
} from "@/lib/api";

export const queryKeys = {
  health: ["health"] as const,
  facets: ["items", "facets"] as const,
  watchlist: ["watchlist"] as const,
  sniper: (minLiquidity?: number) => ["sniper", "opportunities", minLiquidity ?? "all"] as const,
  arbitrage: (profession?: string, minLiquidity?: number, sortBy?: string) =>
    ["arbitrage", profession ?? "all", minLiquidity ?? "all", sortBy ?? "profit"] as const,
  fishing: ["fishing", "zones"] as const,
  item: (itemId: number | null) => ["item", itemId] as const,
  history: (itemId: number | null, days: number) => ["history", itemId, days] as const,
  seasonality: (itemId: number | null, days: number, tz = "UTC") =>
    ["seasonality", itemId, days, tz] as const,
  ledger: ["ledger"] as const,
  ledgerSummary: ["ledger", "summary"] as const,
  search: (params: SearchParams) =>
    [
      "items",
      "search",
      params.q ?? "",
      params.category ?? "",
      params.profession ?? "",
      params.professionRole ?? "all",
      params.limit ?? 12,
    ] as const,
};

function notifyError(title: string, err: unknown) {
  notifications.show({
    color: "red",
    title,
    message: err instanceof Error ? err.message : "Request failed",
  });
}

export function useHealth() {
  return useQuery({
    queryKey: queryKeys.health,
    queryFn: () => api.health(),
    staleTime: 60_000,
    refetchInterval: 60_000,
  });
}

export function useItemFacets() {
  return useQuery({
    queryKey: queryKeys.facets,
    queryFn: () => api.itemFacets(),
    staleTime: 300_000,
  });
}

export function useWatchlist() {
  return useQuery({
    queryKey: queryKeys.watchlist,
    queryFn: () => api.watchlist(),
  });
}

export function useSniperOpportunities(minLiquidity?: number) {
  return useQuery({
    queryKey: queryKeys.sniper(minLiquidity),
    queryFn: () => api.sniperOpportunities(minLiquidity),
  });
}

export function useArbitrage(profession?: string, minLiquidity?: number, sortBy?: string) {
  return useQuery({
    queryKey: queryKeys.arbitrage(profession, minLiquidity, sortBy),
    queryFn: () => api.arbitrage({ profession, minLiquidity, sortBy }),
    placeholderData: keepPreviousData,
  });
}

export function useFishingZones() {
  return useQuery({
    queryKey: queryKeys.fishing,
    queryFn: () => api.fishingZones(),
  });
}

export function useItemSummary(itemId: number | null) {
  return useQuery({
    queryKey: queryKeys.item(itemId),
    queryFn: () => api.item(itemId!),
    enabled: itemId !== null,
  });
}

export function useItemHistory(itemId: number | null, days: number) {
  return useQuery({
    queryKey: queryKeys.history(itemId, days),
    queryFn: () => api.history(itemId!, days),
    enabled: itemId !== null,
    placeholderData: keepPreviousData,
  });
}

export function useItemSeasonality(itemId: number | null, days: number, tz = "UTC") {
  return useQuery({
    queryKey: queryKeys.seasonality(itemId, days, tz),
    queryFn: () => api.seasonality(itemId!, days, tz),
    enabled: itemId !== null,
    placeholderData: keepPreviousData,
  });
}

export function useLedger() {
  return useQuery({
    queryKey: queryKeys.ledger,
    queryFn: () => api.ledger(),
  });
}

export function useLedgerSummary() {
  return useQuery({
    queryKey: queryKeys.ledgerSummary,
    queryFn: () => api.ledgerSummary(),
  });
}

export function useCreateTradeMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: TradeCreate) => api.createTrade(payload),
    onSuccess: (t) => {
      void qc.invalidateQueries({ queryKey: queryKeys.ledger });
      void qc.invalidateQueries({ queryKey: queryKeys.ledgerSummary });
      notifications.show({
        color: "teal",
        title: "Trade logged",
        message: `${t.side.toUpperCase()} ${t.quantity}× ${t.item_name}`,
      });
    },
    onError: (err) => notifyError("Failed to log trade", err),
  });
}

export function useDeleteTradeMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (tradeId: number) => api.deleteTrade(tradeId),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.ledger });
      void qc.invalidateQueries({ queryKey: queryKeys.ledgerSummary });
      notifications.show({
        color: "gray",
        title: "Trade removed",
        message: "Ledger entry deleted",
      });
    },
    onError: (err) => notifyError("Failed to delete trade", err),
  });
}

export function useImportTradesMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (csvText: string) => api.importTradesCsv(csvText),
    onSuccess: (res) => {
      void qc.invalidateQueries({ queryKey: queryKeys.ledger });
      void qc.invalidateQueries({ queryKey: queryKeys.ledgerSummary });
      notifications.show({
        color: res.errors.length > 0 ? "yellow" : "teal",
        title: "CSV import finished",
        message: `Imported ${res.imported}, skipped ${res.skipped_duplicates} duplicates`,
      });
    },
    onError: (err) => notifyError("Failed to import CSV", err),
  });
}

export function useBacktestMutation() {
  return useMutation({
    mutationFn: (payload: BacktestRequest) => api.runBacktest(payload),
    onError: (err) => notifyError("Backtest failed", err),
  });
}

export function useItemSearch(params: SearchParams) {
  const hasFilter = Boolean(params.q?.trim() || params.category || params.profession);
  return useQuery({
    queryKey: queryKeys.search(params),
    queryFn: ({ signal }) => api.searchItems(params, signal),
    enabled: hasFilter,
    staleTime: 30_000,
    placeholderData: keepPreviousData,
  });
}

export function useAddWatchMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: WatchlistCreate) => api.addWatch(payload),
    onSuccess: (entry) => {
      void qc.invalidateQueries({ queryKey: queryKeys.watchlist });
      void qc.invalidateQueries({ queryKey: ["sniper"] });
      void qc.invalidateQueries({ queryKey: ["items", "search"] });
      notifications.show({
        color: "teal",
        title: "Watchlist updated",
        message: `Watching ${entry.name}`,
      });
    },
    onError: (err) => notifyError("Failed to add watchlist item", err),
  });
}

export function useUpdateWatchMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ itemId, patch }: { itemId: number; patch: WatchlistUpdate }) =>
      api.updateWatch(itemId, patch),
    onSuccess: (entry) => {
      void qc.invalidateQueries({ queryKey: queryKeys.watchlist });
      void qc.invalidateQueries({ queryKey: ["sniper"] });
      notifications.show({
        color: "teal",
        title: "Watchlist saved",
        message: `Updated ${entry.name}`,
      });
    },
    onError: (err) => notifyError("Failed to update watchlist item", err),
  });
}

export function useDeleteWatchMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (itemId: number) => api.deleteWatch(itemId),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.watchlist });
      void qc.invalidateQueries({ queryKey: ["sniper"] });
      void qc.invalidateQueries({ queryKey: ["items", "search"] });
      notifications.show({
        color: "gray",
        title: "Removed",
        message: "Item removed from watchlist",
      });
    },
    onError: (err) => notifyError("Failed to remove watchlist item", err),
  });
}

export function useSyncMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.sync(),
    onSuccess: () => {
      void qc.invalidateQueries();
      notifications.show({
        color: "teal",
        title: "AH Sync Complete",
        message: "Synced latest Auction House scan",
      });
    },
    onError: (err) => notifyError("AH Sync Failed", err),
  });
}
