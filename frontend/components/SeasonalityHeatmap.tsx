"use client";

import {
  Badge,
  Box,
  Group,
  Paper,
  SegmentedControl,
  SimpleGrid,
  Stack,
  Text,
  Tooltip,
} from "@mantine/core";
import { useMemo } from "react";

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

function formatWindowBadge(cell: SeasonalityCell, isDaily: boolean): string {
  const timePart = isDaily
    ? cell.day_name
    : `${cell.day_name} ${String(cell.hour_of_day).padStart(2, "0")}:00`;
  const sign = cell.relative_pct >= 0 ? "+" : "";
  return `${timePart} (${sign}${cell.relative_pct.toFixed(1)}%)`;
}

export default function SeasonalityHeatmap({
  data,
  tzMode = "utc",
  onTzModeChange,
}: {
  data: SeasonalityResponse;
  tzMode?: "local" | "utc";
  onTzModeChange?: (mode: "local" | "utc") => void;
}) {
  const isDaily = data.granularity === "1d";
  const tzLabel = isDaily ? "UTC Daily" : data.timezone || (tzMode === "local" ? "Local" : "UTC");

  const byKey = useMemo(() => {
    const map = new Map<string, SeasonalityCell>();
    for (const c of data.cells) {
      map.set(`${c.day_of_week}-${c.hour_of_day}`, c);
    }
    return map;
  }, [data.cells]);

  const byDay = useMemo(() => {
    const map = new Map<number, SeasonalityCell>();
    for (const c of data.cells) {
      map.set(c.day_of_week, c);
    }
    return map;
  }, [data.cells]);

  const distinctSlots = data.distinct_slots ?? data.cells.length;
  const hourlySlots = data.hourly_slots_collected ?? distinctSlots;

  return (
    <Paper withBorder p="md" radius="md" bg="dark.7">
      <Stack gap="sm">
        <Group justify="space-between" wrap="wrap">
          <Group gap="xs">
            <Text fw={600} size="sm">
              Raid-Night Seasonality ({tzLabel})
            </Text>
            <Badge size="xs" variant="light" color="gray">
              Mean: {data.overall_mean_formatted}
            </Badge>
            <Badge size="xs" variant="light" color="gray">
              {data.sample_count} samples
            </Badge>
            {isDaily ? (
              <Tooltip label="Not enough hourly scans yet — showing day-of-week patterns from UTC daily snapshots">
                <Badge size="xs" variant="light" color="yellow">
                  Daily fallback ({hourlySlots}/168h collected)
                </Badge>
              </Tooltip>
            ) : distinctSlots < 24 ? (
              <Tooltip label="Hourly data is still accumulating; more slots will fill in over the next few days">
                <Badge size="xs" variant="light" color="yellow">
                  Early hourly ({distinctSlots}/168 slots)
                </Badge>
              </Tooltip>
            ) : null}
          </Group>
          <Group gap="xs">
            {data.is_flat ? (
              <Badge size="sm" variant="light" color="gray">
                Flat price (no spread)
              </Badge>
            ) : (
              <>
                {data.best_buy_window && (
                  <Badge size="sm" variant="light" color="teal">
                    Best Buy: {formatWindowBadge(data.best_buy_window, isDaily)}
                  </Badge>
                )}
                {data.best_sell_window && (
                  <Badge size="sm" variant="light" color="red">
                    Peak Sell: {formatWindowBadge(data.best_sell_window, isDaily)}
                  </Badge>
                )}
              </>
            )}
            {!isDaily && onTzModeChange && (
              <SegmentedControl
                size="xs"
                value={tzMode}
                onChange={(v) => onTzModeChange(v as "local" | "utc")}
                data={[
                  { label: "Local", value: "local" },
                  { label: "UTC", value: "utc" },
                ]}
              />
            )}
          </Group>
        </Group>

        {isDaily ? (
          <SimpleGrid cols={{ base: 2, sm: 4, md: 7 }} spacing="xs">
            {DAYS.map((dayName, dow) => {
              const cell = byDay.get(dow);
              const label = cell
                ? `${dayName} (UTC) — ${cell.avg_price_formatted} (${cell.relative_pct >= 0 ? "+" : ""}${cell.relative_pct.toFixed(1)}%, n=${cell.sample_count})`
                : `${dayName} (UTC) — No data`;
              return (
                <Tooltip key={dayName} label={label} withArrow>
                  <Box
                    p="xs"
                    style={{
                      borderRadius: 6,
                      backgroundColor: cellBg(cell?.relative_pct),
                      border: "1px solid rgba(255,255,255,0.08)",
                    }}
                  >
                    <Group justify="space-between" mb={2}>
                      <Text size="xs" fw={600} c="gray.2">
                        {dayName}
                      </Text>
                      {cell && (
                        <Text size="xs" c="gray.3">
                          {cell.relative_pct >= 0 ? "+" : ""}
                          {cell.relative_pct.toFixed(1)}%
                        </Text>
                      )}
                    </Group>
                    <Text size="xs" c="white" fw={500}>
                      {cell ? cell.avg_price_formatted : "—"}
                    </Text>
                    <Text size="xs" c="dimmed" style={{ fontSize: 10 }}>
                      {cell ? `n=${cell.sample_count}` : "No data"}
                    </Text>
                  </Box>
                </Tooltip>
              );
            })}
          </SimpleGrid>
        ) : (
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
                        ? `${dayName} ${String(hour).padStart(2, "0")}:00 ${tzLabel} — ${cell.avg_price_formatted} (${cell.relative_pct >= 0 ? "+" : ""}${cell.relative_pct.toFixed(1)}%, n=${cell.sample_count})`
                        : `${dayName} ${String(hour).padStart(2, "0")}:00 ${tzLabel} — No data`;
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
        )}
      </Stack>
    </Paper>
  );
}
