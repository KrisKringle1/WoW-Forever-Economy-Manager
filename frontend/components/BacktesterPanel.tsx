"use client";

import {
  Badge,
  Button,
  Card,
  Group,
  NumberInput,
  SimpleGrid,
  Stack,
  Table,
  Text,
  Title,
} from "@mantine/core";
import { IconPlayerPlay } from "@tabler/icons-react";
import { useEffect, useState } from "react";

import { formatCopper, type BacktestEquityPoint } from "@/lib/api";
import { useBacktestMutation } from "@/lib/queries";

function EquityCurveChart({ points }: { points: BacktestEquityPoint[] }) {
  if (points.length < 2) return null;
  const w = 720;
  const h = 180;
  const pad = 16;
  const equities = points.map((p) => p.equity_copper);
  const minVal = Math.min(...equities);
  const maxVal = Math.max(...equities);
  const span = Math.max(maxVal - minVal, 1);

  const coords = points.map((p, i) => {
    const x = pad + (i / (points.length - 1)) * (w - pad * 2);
    const y = h - pad - ((p.equity_copper - minVal) / span) * (h - pad * 2);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  });

  const isPositive = equities[equities.length - 1] >= equities[0];
  const stroke = isPositive ? "#20c997" : "#ff6b6b";

  return (
    <Card withBorder p="md" radius="md" bg="dark.7">
      <Group justify="space-between" mb="xs">
        <Text size="sm" fw={600}>
          Equity Curve
        </Text>
        <Group gap="xs">
          <Text size="xs" c="dimmed">
            Low: {formatCopper(minVal)}
          </Text>
          <Text size="xs" c="dimmed">
            High: {formatCopper(maxVal)}
          </Text>
        </Group>
      </Group>
      <svg viewBox={`0 0 ${w} ${h}`} style={{ width: "100%", height: 180, display: "block" }}>
        <polyline
          fill="none"
          stroke={stroke}
          strokeWidth="2.5"
          strokeLinejoin="round"
          points={coords.join(" ")}
        />
      </svg>
    </Card>
  );
}

export default function BacktesterPanel({
  selectedItem,
}: {
  selectedItem: { id: number; name: string } | null;
}) {
  const [itemId, setItemId] = useState<number>(selectedItem?.id ?? 13926);
  const [days, setDays] = useState<number>(30);
  const [maxZ, setMaxZ] = useState<number>(-1.5);
  const [minDiscount, setMinDiscount] = useState<number>(15);
  const [minSold, setMinSold] = useState<number>(0);
  const [takeProfitPct, setTakeProfitPct] = useState<number>(100);
  const [maxHoldHours, setMaxHoldHours] = useState<number>(72);
  const [capitalGold, setCapitalGold] = useState<number>(100);
  const [posSizePct, setPosSizePct] = useState<number>(25);

  const backtest = useBacktestMutation();

  useEffect(() => {
    if (selectedItem?.id) {
      setItemId(selectedItem.id);
    }
  }, [selectedItem]);

  const handleRun = () => {
    backtest.mutate({
      item_id: itemId,
      days,
      max_z_score: maxZ,
      min_discount_pct: minDiscount,
      min_sold_per_day: minSold,
      take_profit_vs_median_pct: takeProfitPct,
      max_hold_hours: maxHoldHours,
      initial_capital_copper: Math.round(capitalGold * 10_000),
      position_size_pct: posSizePct,
    });
  };

  const res = backtest.data;

  return (
    <Stack gap="md">
      <Group justify="space-between" wrap="wrap">
        <div>
          <Title order={3}>Historical Strategy Backtester</Title>
          <Text size="xs" c="dimmed">
            Replay Z-score sniper rules over stored PriceSnapshot history (5% AH cut applied on exits)
          </Text>
        </div>
        <Button
          size="xs"
          leftSection={<IconPlayerPlay size={14} />}
          onClick={handleRun}
          loading={backtest.isPending}
        >
          Run Backtest
        </Button>
      </Group>

      <Card withBorder p="md" radius="md" bg="dark.7">
        <SimpleGrid cols={{ base: 2, sm: 4 }} spacing="sm">
          <NumberInput
            label="Item ID"
            min={1}
            value={itemId}
            onChange={(v) => setItemId(Number(v) || 1)}
          />
          <NumberInput
            label="Lookback (Days)"
            min={1}
            max={90}
            value={days}
            onChange={(v) => setDays(Number(v) || 30)}
          />
          <NumberInput
            label="Max Z-Score (Entry)"
            max={0}
            min={-10}
            step={0.1}
            decimalScale={2}
            value={maxZ}
            onChange={(v) => setMaxZ(Number(v))}
          />
          <NumberInput
            label="Min Discount % (Entry)"
            min={0}
            max={99}
            value={minDiscount}
            onChange={(v) => setMinDiscount(Number(v) || 0)}
          />
          <NumberInput
            label="Min Sold/Day"
            min={0}
            step={1}
            value={minSold}
            onChange={(v) => setMinSold(Number(v) || 0)}
          />
          <NumberInput
            label="Take Profit (% of Median)"
            min={50}
            max={300}
            value={takeProfitPct}
            onChange={(v) => setTakeProfitPct(Number(v) || 100)}
          />
          <NumberInput
            label="Max Hold (Hours)"
            min={1}
            max={720}
            value={maxHoldHours}
            onChange={(v) => setMaxHoldHours(Number(v) || 72)}
          />
          <NumberInput
            label="Start Capital (Gold)"
            min={1}
            value={capitalGold}
            onChange={(v) => setCapitalGold(Number(v) || 100)}
          />
          <NumberInput
            label="Position Size (%)"
            min={1}
            max={100}
            value={posSizePct}
            onChange={(v) => setPosSizePct(Number(v) || 25)}
          />
        </SimpleGrid>
      </Card>

      {res && (
        <>
          <SimpleGrid cols={{ base: 2, sm: 4 }} spacing="sm">
            <Card withBorder p="sm" radius="md" bg="dark.7">
              <Text size="xs" c="dimmed">
                Total Return ({res.item_name})
              </Text>
              <Text
                size="lg"
                fw={700}
                c={res.total_return_copper >= 0 ? "teal.4" : "red.4"}
              >
                {res.total_return_formatted} ({res.total_return_pct >= 0 ? "+" : ""}
                {res.total_return_pct.toFixed(2)}%)
              </Text>
            </Card>
            <Card withBorder p="sm" radius="md" bg="dark.7">
              <Text size="xs" c="dimmed">
                Final Equity
              </Text>
              <Text size="lg" fw={700}>
                {res.final_equity_formatted}
              </Text>
            </Card>
            <Card withBorder p="sm" radius="md" bg="dark.7">
              <Text size="xs" c="dimmed">
                Win Rate ({res.trade_count} trades)
              </Text>
              <Text size="lg" fw={700}>
                {res.win_rate_pct.toFixed(1)}%
              </Text>
            </Card>
            <Card withBorder p="sm" radius="md" bg="dark.7">
              <Text size="xs" c="dimmed">
                Max Drawdown
              </Text>
              <Text size="lg" fw={700} c="amber.4">
                -{res.max_drawdown_pct.toFixed(2)}%
              </Text>
            </Card>
          </SimpleGrid>

          <EquityCurveChart points={res.equity_curve} />

          <Card withBorder p="md" radius="md" bg="dark.7">
            <Title order={5} mb="xs">
              Simulated Trades ({res.trades.length})
            </Title>
            {res.trades.length === 0 ? (
              <Text size="sm" c="dimmed">
                No trades triggered under these rules over {res.snapshots_evaluated} snapshots.
              </Text>
            ) : (
              <Table.ScrollContainer minWidth={600}>
                <Table striped highlightOnHover verticalSpacing="xs">
                  <Table.Thead>
                    <Table.Tr>
                      <Table.Th>Entry</Table.Th>
                      <Table.Th>Exit</Table.Th>
                      <Table.Th ta="right">Qty</Table.Th>
                      <Table.Th ta="right">Buy</Table.Th>
                      <Table.Th ta="right">Sell</Table.Th>
                      <Table.Th ta="right">Hold (h)</Table.Th>
                      <Table.Th>Reason</Table.Th>
                      <Table.Th ta="right">Net P&L</Table.Th>
                    </Table.Tr>
                  </Table.Thead>
                  <Table.Tbody>
                    {res.trades.map((t, idx) => (
                      <Table.Tr key={`${t.entry_ts}-${idx}`}>
                        <Table.Td fz="xs" c="dimmed">
                          {new Date(t.entry_ts * 1000).toLocaleString()}
                        </Table.Td>
                        <Table.Td fz="xs" c="dimmed">
                          {new Date(t.exit_ts * 1000).toLocaleString()}
                        </Table.Td>
                        <Table.Td ta="right">{t.qty}</Table.Td>
                        <Table.Td ta="right">{t.entry_price_formatted}</Table.Td>
                        <Table.Td ta="right">{t.exit_price_formatted}</Table.Td>
                        <Table.Td ta="right">{t.hold_hours}</Table.Td>
                        <Table.Td>
                          <Badge size="xs" variant="light">
                            {t.exit_reason}
                          </Badge>
                        </Table.Td>
                        <Table.Td
                          ta="right"
                          c={t.pnl_copper >= 0 ? "teal.4" : "red.4"}
                          fw={600}
                        >
                          {t.pnl_formatted}
                        </Table.Td>
                      </Table.Tr>
                    ))}
                  </Table.Tbody>
                </Table>
              </Table.ScrollContainer>
            )}
          </Card>
        </>
      )}
    </Stack>
  );
}
