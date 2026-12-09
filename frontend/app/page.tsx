"use client";

import {
  Alert,
  Anchor,
  Badge,
  Box,
  Button,
  Card,
  Container,
  Divider,
  Group,
  Paper,
  SegmentedControl,
  SimpleGrid,
  Stack,
  Table,
  Text,
  Title,
} from "@mantine/core";
import { IconAlertCircle, IconExternalLink, IconPlus, IconRefresh } from "@tabler/icons-react";
import { useEffect, useMemo, useState } from "react";

import ItemSearch from "@/components/ItemSearch";
import PriceChart from "@/components/PriceChart";
import WatchlistTable from "@/components/WatchlistTable";
import { API_BASE, type SearchResult, type WatchlistUpdate } from "@/lib/api";
import {
  useAddWatchMutation,
  useArbitrage,
  useDeleteWatchMutation,
  useFishingZones,
  useItemHistory,
  useItemSummary,
  useSniperOpportunities,
  useSyncMutation,
  useUpdateWatchMutation,
  useWatchlist,
} from "@/lib/queries";

type Profession = "all" | "cooking" | "alchemy";

export default function DashboardPage() {
  const [selected, setSelected] = useState<{ id: number; name: string } | null>(null);
  const [historyDays, setHistoryDays] = useState(30);
  const [profFilter, setProfFilter] = useState<Profession>("all");

  const watchlistQuery = useWatchlist();
  const sniperQuery = useSniperOpportunities();
  const fishingQuery = useFishingZones();
  const arbitrageQuery = useArbitrage(profFilter === "all" ? undefined : profFilter);
  const itemQuery = useItemSummary(selected?.id ?? null);
  const historyQuery = useItemHistory(selected?.id ?? null, historyDays);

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

        {/* Cook vs. Raw Arbitrage */}
        <Box>
          <Group justify="space-between" align="center" mb="sm" wrap="wrap" gap="sm">
            <Title order={4} c="white">
              Cook &amp; Alchemy vs. Raw Arbitrage (After 5% AH Cut)
            </Title>
            <SegmentedControl
              size="xs"
              value={profFilter}
              onChange={(v) => setProfFilter(v as Profession)}
              data={[
                { label: "All", value: "all" },
                { label: "Cooking", value: "cooking" },
                { label: "Alchemy", value: "alchemy" },
              ]}
            />
          </Group>

          <Paper withBorder radius="md" style={{ overflow: "hidden" }} bg="dark.7">
            <Table.ScrollContainer minWidth={720}>
              <Table highlightOnHover verticalSpacing="xs" horizontalSpacing="sm">
                <Table.Thead>
                  <Table.Tr>
                    <Table.Th>Recipe</Table.Th>
                    <Table.Th>Profession</Table.Th>
                    <Table.Th>Reagent Cost</Table.Th>
                    <Table.Th>Net Sale (95%)</Table.Th>
                    <Table.Th>Net Profit</Table.Th>
                    <Table.Th>ROI</Table.Th>
                    <Table.Th>Sold/Day</Table.Th>
                  </Table.Tr>
                </Table.Thead>
                <Table.Tbody>
                  {(arbitrageQuery.data?.recipes ?? []).map((r) => (
                    <Table.Tr
                      key={r.recipe_id}
                      onClick={() => setSelected({ id: r.product_item_id, name: r.name })}
                      style={{ cursor: "pointer" }}
                    >
                      <Table.Td>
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
                          <Text span size="xs" c="dimmed" ml={4}>
                            ×{r.product_qty}
                          </Text>
                        )}
                      </Table.Td>
                      <Table.Td tt="capitalize">
                        <Text size="sm" c="gray.3">
                          {r.profession}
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
                        <Text size="sm" c="dimmed">
                          {r.sold_per_day !== null ? r.sold_per_day.toFixed(1) : "—"}
                        </Text>
                      </Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            </Table.ScrollContainer>
          </Paper>
        </Box>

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
