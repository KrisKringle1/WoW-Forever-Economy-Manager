"use client";

import { Box, Group, Paper, SegmentedControl, Skeleton, Text, Title } from "@mantine/core";
import { useMemo, useRef, useState } from "react";

import { formatCopper, type HistoryPoint } from "@/lib/api";

const W = 800;
const H = 320;
const PAD_L = 60;
const PAD_R = 16;
const PRICE_TOP = 12;
const PRICE_BOTTOM = 228;
const VOL_TOP = 244;
const VOL_BOTTOM = 292;
const PLOT_W = W - PAD_L - PAD_R;

const RANGES = [
  { label: "7d", value: "7" },
  { label: "30d", value: "30" },
  { label: "90d", value: "90" },
];

function shortCopper(copper: number): string {
  if (copper >= 10_000) return `${(copper / 10_000).toFixed(copper >= 1_000_000 ? 0 : 2)}g`;
  if (copper >= 100) return `${Math.round(copper / 100)}s`;
  return `${Math.round(copper)}c`;
}

function formatDate(ts: number, withTime = false): string {
  const d = new Date(ts * 1000);
  return d.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    ...(withTime ? { hour: "numeric", minute: "2-digit" } : {}),
  });
}

function meanStd(values: number[]): { mean: number; std: number } {
  if (!values.length) return { mean: 0, std: 0 };
  const mean = values.reduce((a, b) => a + b, 0) / values.length;
  if (values.length < 2) return { mean, std: 0 };
  const variance = values.reduce((a, b) => a + (b - mean) ** 2, 0) / (values.length - 1);
  return { mean, std: Math.sqrt(variance) };
}

interface Props {
  points: HistoryPoint[];
  name: string;
  days: number;
  onDaysChange: (days: number) => void;
  loading?: boolean;
}

export default function PriceChart({ points, name, days, onDaysChange, loading }: Props) {
  const svgRef = useRef<SVGSVGElement>(null);
  const [hover, setHover] = useState<number | null>(null);

  const chart = useMemo(() => {
    if (!points.length) return null;

    const medians = points.map((p) => p.median_price).filter((v) => v > 0);
    const { mean, std } = meanStd(medians);

    const priceValues = points
      .flatMap((p) => [p.min_buyout, p.median_price])
      .filter((v) => v > 0)
      .concat(std > 0 ? [mean - std, mean + std] : [mean]);
    let lo = Math.max(0, Math.min(...priceValues));
    let hi = Math.max(...priceValues);
    const padding = (hi - lo) * 0.08 || hi * 0.1 || 1;
    lo = Math.max(0, lo - padding);
    hi += padding;

    const tMin = points[0].ts;
    const tMax = points[points.length - 1].ts;
    const tSpan = tMax - tMin || 1;
    const maxQty = Math.max(1, ...points.map((p) => p.quantity));

    const x = (ts: number) => PAD_L + ((ts - tMin) / tSpan) * PLOT_W;
    const y = (v: number) =>
      PRICE_BOTTOM - ((v - lo) / (hi - lo)) * (PRICE_BOTTOM - PRICE_TOP);
    const clampY = (v: number) => Math.min(PRICE_BOTTOM, Math.max(PRICE_TOP, y(v)));

    const linePath = (key: "min_buyout" | "median_price") =>
      points
        .filter((p) => p[key] > 0)
        .map((p, i) => `${i === 0 ? "M" : "L"}${x(p.ts).toFixed(1)},${y(p[key]).toFixed(1)}`)
        .join(" ");

    const barW = Math.max(1.5, Math.min(14, (PLOT_W / points.length) * 0.65));
    const yTicks = Array.from({ length: 5 }, (_, i) => lo + ((hi - lo) * i) / 4);
    const xTickCount = Math.min(6, points.length);
    const xTicks = Array.from({ length: xTickCount }, (_, i) =>
      xTickCount === 1 ? tMin : tMin + (tSpan * i) / (xTickCount - 1),
    );

    return {
      mean,
      std,
      x,
      y,
      clampY,
      maxQty,
      barW,
      yTicks,
      xTicks,
      medianPath: linePath("median_price"),
      buyoutPath: linePath("min_buyout"),
    };
  }, [points]);

  function handleMove(e: React.MouseEvent<SVGSVGElement>) {
    if (!chart || !svgRef.current) return;
    const rect = svgRef.current.getBoundingClientRect();
    const svgX = ((e.clientX - rect.left) / rect.width) * W;
    let best = 0;
    let bestDist = Infinity;
    points.forEach((p, i) => {
      const d = Math.abs(chart.x(p.ts) - svgX);
      if (d < bestDist) {
        bestDist = d;
        best = i;
      }
    });
    setHover(best);
  }

  const latest = points[points.length - 1];
  const latestZ =
    chart && latest && chart.std > 0 ? (latest.min_buyout - chart.mean) / chart.std : null;
  const hovered = hover !== null ? points[hover] : null;
  const hoveredZ =
    chart && hovered && chart.std > 0 ? (hovered.min_buyout - chart.mean) / chart.std : null;

  return (
    <Box>
      <Group justify="space-between" align="flex-start" mb="sm" wrap="wrap" gap="sm">
        <Box>
          <Title order={4} c="white">
            {name}
          </Title>
          {chart && latest && (
            <Text size="xs" c="dimmed">
              Mean {formatCopper(chart.mean)} · σ {formatCopper(chart.std)}
              {latestZ !== null && (
                <>
                  {" · Latest buyout "}
                  <Text
                    span
                    fw={600}
                    c={latestZ <= -1.5 ? "teal.4" : latestZ >= 1.5 ? "red.4" : "gray.3"}
                  >
                    {latestZ >= 0 ? "+" : ""}
                    {latestZ.toFixed(2)}σ
                  </Text>
                </>
              )}
            </Text>
          )}
        </Box>

        <Group gap="md">
          <Group gap="sm" visibleFrom="sm">
            <LegendItem color="#fbbf24" label="Min buyout" />
            <LegendItem color="#34d399" label="Median" />
            <LegendItem color="rgba(16, 185, 129, 0.25)" label="±1σ / ±2σ" block />
            <LegendItem color="#475569" label="Qty" block />
          </Group>
          <SegmentedControl
            size="xs"
            value={String(days)}
            onChange={(v) => onDaysChange(Number(v))}
            data={RANGES}
          />
        </Group>
      </Group>

      {loading && !chart ? (
        <Skeleton height={260} radius="md" />
      ) : !chart ? (
        <Paper bg="dark.8" p="xl" radius="md" ta="center">
          <Text size="sm" c="dimmed">
            Select or search an item to view its price trend
          </Text>
        </Paper>
      ) : (
        <Box pos="relative" style={{ opacity: loading ? 0.6 : 1 }}>
          <svg
            ref={svgRef}
            viewBox={`0 0 ${W} ${H}`}
            style={{ width: "100%", borderRadius: 8, background: "var(--mantine-color-dark-8)" }}
            onMouseMove={handleMove}
            onMouseLeave={() => setHover(null)}
            role="img"
            aria-label={`Price history chart for ${name}`}
          >
            {chart.std > 0 && (
              <>
                <rect
                  x={PAD_L}
                  width={PLOT_W}
                  y={chart.clampY(chart.mean + 2 * chart.std)}
                  height={
                    chart.clampY(chart.mean - 2 * chart.std) -
                    chart.clampY(chart.mean + 2 * chart.std)
                  }
                  fill="#10b981"
                  opacity={0.06}
                />
                <rect
                  x={PAD_L}
                  width={PLOT_W}
                  y={chart.clampY(chart.mean + chart.std)}
                  height={
                    chart.clampY(chart.mean - chart.std) - chart.clampY(chart.mean + chart.std)
                  }
                  fill="#10b981"
                  opacity={0.1}
                />
              </>
            )}

            {chart.yTicks.map((v) => (
              <g key={v}>
                <line
                  x1={PAD_L}
                  x2={W - PAD_R}
                  y1={chart.y(v)}
                  y2={chart.y(v)}
                  stroke="#1e293b"
                  strokeWidth={1}
                />
                <text
                  x={PAD_L - 8}
                  y={chart.y(v) + 4}
                  textAnchor="end"
                  fill="#64748b"
                  fontSize={11}
                >
                  {shortCopper(v)}
                </text>
              </g>
            ))}

            <line
              x1={PAD_L}
              x2={W - PAD_R}
              y1={chart.y(chart.mean)}
              y2={chart.y(chart.mean)}
              stroke="#34d399"
              strokeDasharray="4 4"
              strokeWidth={1}
              opacity={0.6}
            />

            {points.map((p) => {
              const h = (p.quantity / chart.maxQty) * (VOL_BOTTOM - VOL_TOP);
              return (
                <rect
                  key={`v-${p.ts}-${p.granularity}`}
                  x={chart.x(p.ts) - chart.barW / 2}
                  y={VOL_BOTTOM - h}
                  width={chart.barW}
                  height={h}
                  fill={p.granularity === "1h" ? "#64748b" : "#475569"}
                  opacity={0.7}
                />
              );
            })}
            <text x={PAD_L - 8} y={VOL_TOP + 8} textAnchor="end" fill="#64748b" fontSize={10}>
              {chart.maxQty.toLocaleString()}
            </text>
            <text x={PAD_L - 8} y={VOL_BOTTOM} textAnchor="end" fill="#64748b" fontSize={10}>
              qty
            </text>

            <path d={chart.medianPath} fill="none" stroke="#34d399" strokeWidth={2} />
            <path d={chart.buyoutPath} fill="none" stroke="#fbbf24" strokeWidth={2} />

            {chart.xTicks.map((ts) => (
              <text
                key={ts}
                x={chart.x(ts)}
                y={H - 8}
                textAnchor="middle"
                fill="#64748b"
                fontSize={11}
              >
                {formatDate(ts)}
              </text>
            ))}

            {hovered && (
              <g pointerEvents="none">
                <line
                  x1={chart.x(hovered.ts)}
                  x2={chart.x(hovered.ts)}
                  y1={PRICE_TOP}
                  y2={VOL_BOTTOM}
                  stroke="#94a3b8"
                  strokeWidth={1}
                  strokeDasharray="2 3"
                />
                {hovered.median_price > 0 && (
                  <circle cx={chart.x(hovered.ts)} cy={chart.y(hovered.median_price)} r={4} fill="#34d399" />
                )}
                {hovered.min_buyout > 0 && (
                  <circle cx={chart.x(hovered.ts)} cy={chart.y(hovered.min_buyout)} r={4} fill="#fbbf24" />
                )}
              </g>
            )}
          </svg>

          {hovered && (
            <Paper
              withBorder
              p="xs"
              radius="md"
              shadow="lg"
              bg="dark.7"
              pos="absolute"
              top={8}
              w={196}
              style={{
                pointerEvents: "none",
                zIndex: 10,
                left: `${(chart.x(hovered.ts) / W) * 100}%`,
                transform: chart.x(hovered.ts) > W * 0.6 ? "translateX(-110%)" : "translateX(10%)",
              }}
            >
              <Text size="xs" fw={600} c="white" mb={4}>
                {formatDate(hovered.ts, hovered.granularity === "1h")}{" "}
                <Text span fw={400} c="dimmed">
                  ({hovered.granularity === "1h" ? "hourly" : "daily"})
                </Text>
              </Text>
              <Group justify="space-between">
                <Text size="xs" c="yellow.4">Buyout</Text>
                <Text size="xs" c="yellow.4">{formatCopper(hovered.min_buyout)}</Text>
              </Group>
              <Group justify="space-between">
                <Text size="xs" c="teal.3">Median</Text>
                <Text size="xs" c="teal.3">{formatCopper(hovered.median_price)}</Text>
              </Group>
              <Group justify="space-between">
                <Text size="xs" c="dimmed">Qty</Text>
                <Text size="xs" c="gray.3">{hovered.quantity.toLocaleString()}</Text>
              </Group>
              {hoveredZ !== null && (
                <Group justify="space-between">
                  <Text size="xs" c="dimmed">Z (buyout)</Text>
                  <Text size="xs" c="gray.3">
                    {hoveredZ >= 0 ? "+" : ""}
                    {hoveredZ.toFixed(2)}σ
                  </Text>
                </Group>
              )}
            </Paper>
          )}
        </Box>
      )}
    </Box>
  );
}

function LegendItem({ color, label, block }: { color: string; label: string; block?: boolean }) {
  return (
    <Group gap={5}>
      <Box
        w={block ? 10 : 14}
        h={block ? 10 : 2}
        style={{ background: color, borderRadius: block ? 2 : 0 }}
      />
      <Text size="xs" c="dimmed">
        {label}
      </Text>
    </Group>
  );
}
