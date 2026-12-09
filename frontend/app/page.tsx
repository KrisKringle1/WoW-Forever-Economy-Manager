"use client";

import {
  ActionIcon,
  Alert,
  Anchor,
  Badge,
  Box,
  Button,
  Card,
  Collapse,
  Container,
  Divider,
  Group,
  Paper,
  Select,
  SimpleGrid,
  Stack,
  Switch,
  Table,
  Tabs,
  Text,
  Title,
  Tooltip,
} from "@mantine/core";
import {
  IconAlertCircle,
  IconChevronDown,
  IconChevronRight,
  IconExternalLink,
  IconPlus,
  IconRefresh,
} from "@tabler/icons-react";
import { Fragment, useEffect, useMemo, useState } from "react";

import BacktesterPanel from "@/components/BacktesterPanel";
import ItemSearch from "@/components/ItemSearch";
import PriceChart from "@/components/PriceChart";
import SeasonalityHeatmap from "@/components/SeasonalityHeatmap";
import TradeLedger from "@/components/TradeLedger";
import WatchlistTable from "@/components/WatchlistTable";
import { API_BASE, type CraftStep, type SearchResult, type WatchlistUpdate } from "@/lib/api";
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

function liquidityColor(tier?: string) {
  if (tier === "high") return "teal";
  if (tier === "medium") return "yellow";
  return "gray";
}

function CraftTreeNode({ step, depth = 0 }: { step: CraftStep; depth?: number }) {
  return (
    <Box pl={depth * 18} py={2}>
      <Group gap="xs" wrap="nowrap">
        <Badge size="xs" variant="light" color={step.action === "craft" ? "teal" : "blue"}>
          {step.action}
        </Badge>
        <Text size="xs" c="gray.2">
          {step.qty}× {step.item_name}
        </Text>
        <Text size="xs" c="dimmed">
          @ {step.unit_cost_formatted} = {step.total_cost_formatted}
        </Text>
        {step.action === "craft" && step.profession && (
          <Text size="xs" c="teal.4" tt="capitalize">
            ({step.profession})
          </Text>
        )}
      </Group>
      {step.children.map((c) => (
        <CraftTreeNode key={`${step.item_id}-${c.item_id}`} step={c} depth={depth + 1} />
      ))}
    </Box>
  );
}

export default function DashboardPage() {
  const [selected, setSelected] = useState<{ id: number; name: string } | null>(null);
  const [historyDays, setHistoryDays] = useState(30);
  const [profFilter, setProfFilter] = useState<string>("all");
  const [hideLowLiquidity, setHideLowLiquidity] = useState(false);
  const [expandedRecipeId, setExpandedRecipeId] = useState<number | null>(null);

  const minLiq = hideLowLiquidity ? 35 : undefined;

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
  const seasonalityQuery = useItemSeasonality(selected?.id ?? null, historyDays);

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
              <SeasonalityHeatmap data={seasonalityQuery.data} />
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
        <Box>
          <Title order={4} c="white" mb="sm">
            Fishing Zone Gold/Hr Planner
          </Title>
          <SimpleGrid cols={{ base: 1, sm: 2, lg: 4 }} spacing="md">
            {(fishingQuery.data?.zones ?? []).map((z) => (
              <Card key={z.zone} withBorder padding="md" radius="md" bg="dark.7">
                <Group justify="space-between" align="flex-start" wrap="nowrap" gap="xs">
                  <Box>
                    <Text fw={600} c="white" size="sm">
                      {z.zone}
                    </Text>
                    <Text size="xs" c="dimmed">
                      Lvl {z.level_range}
                    </Text>
                  </Box>
                  <Badge color="yellow" variant="light" size="md" style={{ flexShrink: 0 }}>
                    {z.net_ev_formatted}/hr
                  </Badge>
                </Group>
                <Text size="xs" c="dimmed" mt="xs">
                  {z.notes}
                </Text>
                <Divider color="dark.5" my="xs" />
                <Stack gap={4}>
                  {z.drops.map((d) => (
                    <Group key={d.item_id} justify="space-between" gap="xs">
                      <Anchor
                        component="button"
                        type="button"
                        size="xs"
                        c="gray.3"
                        onClick={() => setSelected({ id: d.item_id, name: d.name })}
                      >
                        {d.name} ({d.expected_per_hour}/hr)
                      </Anchor>
                      <Text size="xs" c="dimmed">
                        {d.ev_formatted}
                      </Text>
                    </Group>
                  ))}
                </Stack>
              </Card>
            ))}
          </SimpleGrid>
        </Box>

        {/* Craft vs. Raw Arbitrage */}
        <Box>
          <Group justify="space-between" align="center" mb="sm" wrap="wrap" gap="sm">
            <Title order={4} c="white">
              Crafting Arbitrage DAG (After 5% AH Cut)
            </Title>
            <Group gap="sm" wrap="wrap">
              <Switch
                size="xs"
                label="Hide low liquidity"
                checked={hideLowLiquidity}
                onChange={(e) => setHideLowLiquidity(e.currentTarget.checked)}
              />
              <Select
                size="xs"
                w={160}
                value={profFilter}
                onChange={(v) => setProfFilter(v ?? "all")}
                data={[
                  { label: "All Professions", value: "all" },
                  ...(facetsQuery.data?.professions ?? ["cooking", "alchemy"]).map((p) => ({
                    value: p,
                    label: p.replace("_", " ").replace(/\b\w/g, (m) => m.toUpperCase()),
                  })),
                ]}
              />
            </Group>
          </Group>

          <Paper withBorder radius="md" style={{ overflow: "hidden" }} bg="dark.7">
            <Table.ScrollContainer minWidth={780}>
              <Table highlightOnHover verticalSpacing="xs" horizontalSpacing="sm">
                <Table.Thead>
                  <Table.Tr>
                    <Table.Th w={32} />
                    <Table.Th>Recipe</Table.Th>
                    <Table.Th>Profession</Table.Th>
                    <Table.Th>Reagent Cost</Table.Th>
                    <Table.Th>Net Sale (95%)</Table.Th>
                    <Table.Th>Net Profit</Table.Th>
                    <Table.Th>ROI</Table.Th>
                    <Table.Th>Liquidity</Table.Th>
                  </Table.Tr>
                </Table.Thead>
                <Table.Tbody>
                  {(arbitrageQuery.data?.recipes ?? []).map((r) => {
                    const isOpen = expandedRecipeId === r.recipe_id;
                    const hasSteps = Boolean(r.craft_steps && r.craft_steps.length > 0);
                    return (
                      <Fragment key={r.recipe_id}>
                        <Table.Tr
                          onClick={() => setSelected({ id: r.product_item_id, name: r.name })}
                          style={{ cursor: "pointer" }}
                        >
                          <Table.Td onClick={(e) => e.stopPropagation()}>
                            {hasSteps && (
                              <ActionIcon
                                size="xs"
                                variant="subtle"
                                color="gray"
                                aria-label="Toggle craft steps"
                                onClick={() =>
                                  setExpandedRecipeId(isOpen ? null : r.recipe_id)
                                }
                              >
                                {isOpen ? (
                                  <IconChevronDown size={14} />
                                ) : (
                                  <IconChevronRight size={14} />
                                )}
                              </ActionIcon>
                            )}
                          </Table.Td>
                          <Table.Td>
                            <Group gap={6} wrap="nowrap">
                              <Anchor
                                href={r.umbral_url}
                                target="_blank"
                                rel="noreferrer"
                                size="sm"
                                fw={500}
                                c="white"
                                onClick={(e) => e.stopPropagation()}
                              >
                                {r.name}
                              </Anchor>
                              {r.product_qty > 1 && (
                                <Text span size="xs" c="dimmed">
                                  ×{r.product_qty}
                                </Text>
                              )}
                              {(r.savings_vs_direct ?? 0) > 0 && (
                                <Badge size="xs" color="teal" variant="light">
                                  DAG -{r.savings_vs_direct_formatted}
                                </Badge>
                              )}
                            </Group>
                          </Table.Td>
                          <Table.Td tt="capitalize">
                            <Text size="sm" c="gray.3">
                              {r.profession.replace("_", " ")}
                            </Text>
                          </Table.Td>
                          <Table.Td>
                            <Text size="sm" c="gray.3">
                              {r.reagent_cost_formatted}
                            </Text>
                          </Table.Td>
                          <Table.Td>
                            <Text size="sm" c="gray.3">
                              {r.net_revenue_formatted}
                            </Text>
                          </Table.Td>
                          <Table.Td>
                            <Text size="sm" fw={600} c={r.net_profit > 0 ? "teal.4" : "red.4"}>
                              {r.net_profit_formatted}
                            </Text>
                          </Table.Td>
                          <Table.Td>
                            <Text size="sm" c="gray.3">
                              {r.roi_pct.toFixed(1)}%
                            </Text>
                          </Table.Td>
                          <Table.Td>
                            <Group gap={6} wrap="nowrap">
                              <Badge
                                size="xs"
                                variant="light"
                                color={liquidityColor(r.liquidity_tier)}
                              >
                                {r.liquidity_tier ?? "low"}
                              </Badge>
                              <Text size="xs" c="dimmed">
                                {r.sold_per_day !== null ? `${r.sold_per_day.toFixed(1)}/d` : "—"}
                              </Text>
                            </Group>
                          </Table.Td>
                        </Table.Tr>
                        {hasSteps && (
                          <Table.Tr>
                            <Table.Td colSpan={8} p={0} style={{ border: isOpen ? undefined : 0 }}>
                              <Collapse in={isOpen}>
                                <Box px="md" py="xs" bg="dark.8">
                                  <Text size="xs" fw={600} c="dimmed" mb={4}>
                                    Optimal Craft Path (Make vs. Buy)
                                  </Text>
                                  {r.craft_steps!.map((step) => (
                                    <CraftTreeNode key={step.item_id} step={step} />
                                  ))}
                                </Box>
                              </Collapse>
                            </Table.Td>
                          </Table.Tr>
                        )}
                      </Fragment>
                    );
                  })}
                </Table.Tbody>
              </Table>
            </Table.ScrollContainer>
          </Paper>
        </Box>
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
