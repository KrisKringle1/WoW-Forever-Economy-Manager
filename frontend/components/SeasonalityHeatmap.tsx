"use client";

import { Badge, Box, Group, Paper, Stack, Text, Tooltip } from "@mantine/core";

import type { SeasonalityCell, SeasonalityResponse } from "@/lib/api";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const HOURS = Array.from({ length: 24 }, (_, i) => i);

function cellBg(relPct: number | undefined): string {
  if (relPct === undefined) return "rgba(255,255,255,0.04)";
  if (relPct <= -10) return "rgba(16, 185, 129, 0.75)";
  if (relPct <= -3) return "rgba(16, 185, 129, 0.35)";
  if (relPct >= 10) return "rgba(239, 68, 68, 0.75)";
  if (relPct >= 3) return "rgba(245, 158, 11, 0.45)";
  return "rgba(148, 163, 184, 0.18)";
}

export default function SeasonalityHeatmap({ data }: { data: SeasonalityResponse }) {
  const byKey = new Map<string, SeasonalityCell>();
  for (const c of data.cells) {
    byKey.set(`${c.day_of_week}-${c.hour_of_day}`, c);
  }

  return (
    <Paper withBorder p="md" radius="md" bg="dark.7">
      <Stack gap="sm">
        <Group justify="space-between" wrap="wrap">
          <Group gap="xs">
            <Text fw={600} size="sm">
              Raid-Night Seasonality (UTC)
            </Text>
            <Badge size="xs" variant="light" color="gray">
              Mean: {data.overall_mean_formatted}
            </Badge>
            <Badge size="xs" variant="light" color="gray">
              {data.sample_count} samples
            </Badge>
          </Group>
          <Group gap="xs">
            {data.best_buy_window && (
              <Badge size="sm" variant="light" color="teal">
                Best Buy: {data.best_buy_window.day_name}{" "}
                {String(data.best_buy_window.hour_of_day).padStart(2, "0")}:00 (
                {data.best_buy_window.relative_pct >= 0 ? "+" : ""}
                {data.best_buy_window.relative_pct.toFixed(1)}%)
              </Badge>
            )}
            {data.best_sell_window && (
              <Badge size="sm" variant="light" color="red">
                Peak Sell: {data.best_sell_window.day_name}{" "}
                {String(data.best_sell_window.hour_of_day).padStart(2, "0")}:00 (
                {data.best_sell_window.relative_pct >= 0 ? "+" : ""}
                {data.best_sell_window.relative_pct.toFixed(1)}%)
              </Badge>
            )}
          </Group>
        </Group>

        <Box style={{ overflowX: "auto" }}>
          <Box style={{ minWidth: 620 }}>
            <Box
              style={{
                display: "grid",
                gridTemplateColumns: "44px repeat(24, minmax(18px, 1fr))",
                gap: 3,
                alignItems: "center",
              }}
            >
              <Box />
              {HOURS.map((h) => (
                <Text key={h} size="xs" c="dimmed" ta="center" style={{ fontSize: 10 }}>
                  {String(h).padStart(2, "0")}
                </Text>
              ))}

              {DAYS.map((dayName, dow) => (
                <Box key={dayName} style={{ display: "contents" }}>
                  <Text size="xs" c="gray.4" fw={500}>
                    {dayName}
                  </Text>
                  {HOURS.map((hour) => {
                    const cell = byKey.get(`${dow}-${hour}`);
                    const label = cell
                      ? `${dayName} ${String(hour).padStart(2, "0")}:00 UTC — ${cell.avg_price_formatted} (${cell.relative_pct >= 0 ? "+" : ""}${cell.relative_pct.toFixed(1)}%, n=${cell.sample_count})`
                      : `${dayName} ${String(hour).padStart(2, "0")}:00 UTC — No data`;
                    return (
                      <Tooltip key={`${dow}-${hour}`} label={label} withArrow>
                        <Box
                          role="img"
                          aria-label={label}
                          tabIndex={0}
                          style={{
                            height: 20,
                            borderRadius: 3,
                            backgroundColor: cellBg(cell?.relative_pct),
                            cursor: "default",
                          }}
                        />
                      </Tooltip>
                    );
                  })}
                </Box>
              ))}
            </Box>
          </Box>
        </Box>
      </Stack>
    </Paper>
  );
}
