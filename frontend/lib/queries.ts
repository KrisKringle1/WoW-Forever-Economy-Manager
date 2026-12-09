"use client";

import { notifications } from "@mantine/notifications";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, type WatchlistCreate, type WatchlistUpdate } from "@/lib/api";

export const queryKeys = {
  watchlist: ["watchlist"] as const,
  sniper: ["sniper", "opportunities"] as const,
  arbitrage: (profession?: "cooking" | "alchemy") =>
    ["arbitrage", profession ?? "all"] as const,
  fishing: ["fishing", "zones"] as const,
  item: (itemId: number | null) => ["item", itemId] as const,
  history: (itemId: number | null, days: number) => ["history", itemId, days] as const,
  search: (q: string, limit: number) => ["items", "search", q, limit] as const,
};

function notifyError(title: string, err: unknown) {
  notifications.show({
    color: "red",
    title,
    message: err instanceof Error ? err.message : "Request failed",
  });
}

export function useWatchlist() {
  return useQuery({
    queryKey: queryKeys.watchlist,
    queryFn: () => api.watchlist(),
  });
}

export function useSniperOpportunities() {
  return useQuery({
    queryKey: queryKeys.sniper,
    queryFn: () => api.sniperOpportunities(),
  });
}

export function useArbitrage(profession?: "cooking" | "alchemy") {
  return useQuery({
    queryKey: queryKeys.arbitrage(profession),
    queryFn: () => api.arbitrage(profession),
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

export function useItemSearch(query: string, limit = 8) {
  const q = query.trim();
  return useQuery({
    queryKey: queryKeys.search(q, limit),
    queryFn: ({ signal }) => api.searchItems(q, limit, signal),
    enabled: q.length > 0,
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
      void qc.invalidateQueries({ queryKey: queryKeys.sniper });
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
      void qc.invalidateQueries({ queryKey: queryKeys.sniper });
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
      void qc.invalidateQueries({ queryKey: queryKeys.sniper });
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
