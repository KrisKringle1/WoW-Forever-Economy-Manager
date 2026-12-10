"use client";

import {
  Alert,
  Anchor,
  Badge,
  Box,
  Button,
  Container,
  Divider,
  Group,
  Paper,
  SimpleGrid,
  Stack,
  Tabs,
  Text,
  Title,
  Tooltip,
} from "@mantine/core";
import { IconAlertCircle, IconExternalLink, IconPlus, IconRefresh } from "@tabler/icons-react";
import { useEffect, useMemo, useState } from "react";

import ArbitrageTable from "@/components/ArbitrageTable";
import BacktesterPanel from "@/components/BacktesterPanel";
import FishingZonesGrid from "@/components/FishingZonesGrid";
import ItemSearch from "@/components/ItemSearch";
import PriceChart from "@/components/PriceChart";
import SeasonalityHeatmap from "@/components/SeasonalityHeatmap";
import TradeLedger from "@/components/TradeLedger";
import WatchlistTable from "@/components/WatchlistTable";
import { API_BASE, type SearchResult, type WatchlistUpdate } from "@/lib/api";
import {
  useAddWatchMutation,
  useArbitrage,
  useDeleteWatchMutation,
  useFishingZones,
  useHealth,
  useItemFacets,
  useItemHistory,
  useItemSeasonality,
  useItemSummary,
  useSniperOpportunities,
  useSyncMutation,
  useUpdateWatchMutation,
  useWatchlist,
} from "@/lib/queries";

export default function DashboardPage() {
  const [selected, setSelected] = useState<{ id: number; name: string } | null>(null);
  const [historyDays, setHistoryDays] = useState(30);
  const [seasonalityTzMode, setSeasonalityTzMode] = useState<"local" | "utc">("local");
  const [profFilter, setProfFilter] = useState<string>("all");
  const [hideLowLiquidity, setHideLowLiquidity] = useState(false);

  const minLiq = hideLowLiquidity ? 35 : undefined;
  const browserTz = useMemo(
    () => Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
    [],
  );
  const seasonalityTz = seasonalityTzMode === "local" ? browserTz : "UTC";

  const healthQuery = useHealth();
  const facetsQuery = useItemFacets();
  const watchlistQuery = useWatchlist();
  const sniperQuery = useSniperOpportunities(minLiq);
  const fishingQuery = useFishingZones();
  const arbitrageQuery = useArbitrage(
    profFilter === "all" ? undefined : profFilter,
    minLiq,
    hideLowLiquidity ? "confidence" : "profit",
  );
  const itemQuery = useItemSummary(selected?.id ?? null);
  const historyQuery = useItemHistory(selected?.id ?? null, historyDays);
  const seasonalityQuery = useItemSeasonality(selected?.id ?? null, historyDays, seasonalityTz);

  const addWatch = useAddWatchMutation();
  const updateWatch = useUpdateWatchMutation();
  const deleteWatch = useDeleteWatchMutation();
  const syncMutation = useSyncMutation();

  const watchlist = useMemo(() => watchlistQuery.data ?? [], [watchlistQuery.data]);
  const watchedIds = useMemo(() => new Set(watchlist.map((w) => w.item_id)), [watchlist]);
  const dealIds = useMemo(
    () =>
      new Set(
        (sniperQuery.data?.items ?? []).filter((i) => i.is_deal).map((i) => i.item_id),
      ),
    [sniperQuery.data],
  );

  // Pick the highest-discount watched item on initial load.
  useEffect(() => {
    if (selected || !watchlist.length) return;
    const best = [...watchlist]
      .filter((w) => w.enabled && w.market?.min_buyout)
      .sort((a, b) => (b.market?.discount_pct ?? 0) - (a.market?.discount_pct ?? 0))[0];
    if (best) {
      setSelected({ id: best.item_id, name: best.name });
    }
  }, [selected, watchlist]);

  const loadError =
    watchlistQuery.error || sniperQuery.error || fishingQuery.error || arbitrageQuery.error;
  const summary = itemQuery.data ?? null;
  const selectedWatched = selected ? watchedIds.has(selected.id) : false;

  return (
    <Container size="xl" py="xl">
      <Stack gap="xl">
        {/* Header */}
        <Group justify="space-between" align="flex-end" wrap="wrap" gap="md">
          <Box>
            <Group gap="sm" wrap="wrap">
              <Title order={2} c="white">
                Forever Fish &amp; Flip
              </Title>
              <Badge color="teal" variant="light" size="md">
                US · PvP (Set A) · Alliance · House 110
              </Badge>
              {healthQuery.data?.last_sync ? (
                <Tooltip
                  label={`Items: ${healthQuery.data.catalog?.items ?? 0} · Recipes: ${healthQuery.data.catalog?.recipes ?? 0}`}
                >
                  <Badge
                    color={healthQuery.data.last_sync.status === "success" ? "green" : "red"}
                    variant="dot"
                    size="sm"
                  >
                    Sync {healthQuery.data.last_sync.status} ·{" "}
                    {healthQuery.data.last_sync.items_synced} items
                  </Badge>
                </Tooltip>
              ) : healthQuery.data ? (
                <Badge color="gray" variant="dot" size="sm">
                  {healthQuery.data.catalog?.items ?? 0} items indexed
                </Badge>
              ) : null}
            </Group>
            <Text size="sm" c="dimmed" mt={4}>
              Market intelligence for WoW: Forever — AH Sniper, Craft Arbitrage &amp; Fishing EV
            </Text>
          </Box>
          <Group gap="sm" w={{ base: "100%", sm: "auto" }} justify="flex-end">
            <ItemSearch
              watchedIds={watchedIds}
              onSelect={(r: SearchResult) => setSelected({ id: r.item_id, name: r.name })}
              onWatch={(r: SearchResult) =>
                addWatch.mutateAsync({ item_id: r.item_id, name: r.name })
              }
            />
            <Button
              color="teal"
              leftSection={<IconRefresh size={16} />}
              loading={syncMutation.isPending}
              onClick={() => syncMutation.mutate()}
            >
              Sync Live AH
            </Button>
          </Group>
        </Group>

        <Divider color="dark.5" />

        {loadError && (
          <Alert color="red" icon={<IconAlertCircle size={16} />} title="Backend unavailable">
            {loadError instanceof Error ? loadError.message : "Failed to load data"} — make sure the
            FastAPI backend is running on {API_BASE}.
          </Alert>
        )}

        <Tabs defaultValue="market" keepMounted={false}>
          <Tabs.List mb="md">
            <Tabs.Tab value="market">Market &amp; Sniper</Tabs.Tab>
            <Tabs.Tab value="ledger">Trade Ledger</Tabs.Tab>
            <Tabs.Tab value="backtester">Strategy Backtester</Tabs.Tab>
          </Tabs.List>

          <Tabs.Panel value="market">
            <Stack gap="xl">

        {/* Selected item stats + chart */}
        <Paper withBorder p="md" radius="md" bg="dark.7">
          {summary && (
            <>
              <Group justify="space-between" align="center" wrap="wrap" gap="lg" mb="md">
                <Group gap="xl" wrap="wrap">
                  <Stat label="Lowest Buyout" value={summary.min_buyout_formatted} c="yellow.4" />
                  <Stat label="30d Median" value={summary.median_30d_formatted} />
                  <Stat
                    label="Z-Score"
                    value={summary.z_score !== null ? `${summary.z_score.toFixed(2)}σ` : null}
                  />
                  <Stat label="Qty Listed" value={summary.quantity?.toLocaleString() ?? null} />
                  <Stat label="Sold / Day" value={summary.sold_per_day?.toFixed(1) ?? null} />
                </Group>
                <Group gap="xs">
                  <Button
                    component="a"
                    href={summary.umbral_url}
                    target="_blank"
                    rel="noreferrer"
                    variant="default"
                    size="xs"
                    rightSection={<IconExternalLink size={14} />}
                  >
                    Umbral Market
                  </Button>
                  {!selectedWatched && (
                    <Button
                      color="teal"
                      size="xs"
                      leftSection={<IconPlus size={14} />}
                      loading={addWatch.isPending}
                      onClick={() =>
                        addWatch.mutate({ item_id: summary.item_id, name: summary.name })
                      }
                    >
                      Watch
                    </Button>
                  )}
                </Group>
              </Group>
              <Divider color="dark.5" mb="md" />
            </>
          )}
          <PriceChart
            points={historyQuery.data?.points ?? []}
            name={selected?.name ?? "No item selected"}
            days={historyDays}
            onDaysChange={setHistoryDays}
            loading={historyQuery.isFetching}
          />
          {seasonalityQuery.data && seasonalityQuery.data.cells.length > 0 && (
            <Box mt="md">
              <SeasonalityHeatmap
                data={seasonalityQuery.data}
                tzMode={seasonalityTzMode}
                onTzModeChange={setSeasonalityTzMode}
              />
            </Box>
          )}
        </Paper>

        {/* Watchlist management + sniper feed */}
        <Box>
          <Group justify="space-between" align="baseline" mb="xs">
            <Title order={4} c="white">
              Watchlist &amp; Sniper Feed
            </Title>
            <Text size="xs" c="dimmed">
              {watchlist.length} watched · {dealIds.size} live snipe{dealIds.size === 1 ? "" : "s"} ·
              click a row to chart it
            </Text>
          </Group>
          <WatchlistTable
            entries={watchlist}
            dealIds={dealIds}
            selectedId={selected?.id ?? null}
            loading={watchlistQuery.isLoading}
            onSelect={(id, name) => setSelected({ id, name })}
            onUpdate={(itemId: number, patch: WatchlistUpdate) =>
              updateWatch.mutateAsync({ itemId, patch })
            }
            onDelete={(itemId: number) => deleteWatch.mutateAsync(itemId)}
          />
        </Box>

        {/* Fishing Zone Gold/Hr Planner */}
        <FishingZonesGrid
          zones={fishingQuery.data?.zones ?? []}
          onSelectItem={setSelected}
        />

        {/* Craft vs. Raw Arbitrage */}
        <ArbitrageTable
          recipes={arbitrageQuery.data?.recipes ?? []}
          professions={facetsQuery.data?.professions ?? ["cooking", "alchemy"]}
          profFilter={profFilter}
          onProfFilterChange={setProfFilter}
          hideLowLiquidity={hideLowLiquidity}
          onHideLowLiquidityChange={setHideLowLiquidity}
          onSelectItem={setSelected}
        />
            </Stack>
          </Tabs.Panel>

          <Tabs.Panel value="ledger">
            <TradeLedger />
          </Tabs.Panel>

          <Tabs.Panel value="backtester">
            <BacktesterPanel selectedItem={selected} />
          </Tabs.Panel>
        </Tabs>

        <Divider color="dark.5" />
        <Text size="xs" c="dimmed" ta="center">
          Auction House{" "}
          <Anchor href="https://umbralmarket.com/forever" target="_blank" rel="noreferrer" c="teal.4">
            Data by Umbral Market
          </Anchor>{" "}
          · Read-only external analytics for World of Warcraft: Forever.
        </Text>
      </Stack>
    </Container>
  );
}

function Stat({
  label,
  value,
  c = "white",
}: {
  label: string;
  value: string | null;
  c?: string;
}) {
  return (
    <Box>
      <Text size="xs" tt="uppercase" c="dimmed" fw={500}>
        {label}
      </Text>
      <Text size="sm" fw={600} c={c}>
        {value ?? "—"}
      </Text>
    </Box>
  );
}
