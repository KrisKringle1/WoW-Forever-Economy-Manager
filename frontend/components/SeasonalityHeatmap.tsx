"use client";

import { Badge, Box, Group, Paper, SegmentedControl, Stack, Text, Tooltip } from "@mantine/core";
import { useMemo, useState } from "react";

import type { SeasonalityCell, SeasonalityResponse } from "@/lib/api";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const HOURS = Array.from({ length: 24 }, (_, i) => i);

function shiftCell(cell: SeasonalityCell, offsetHours: number): SeasonalityCell {
  if (offsetHours === 0) return cell;
  const totalHours = cell.day_of_week * 24 + cell.hour_of_day + offsetHours;
  const day_of_week = ((Math.floor(totalHours / 24) % 7) + 7) % 7;
  const hour_of_day = ((totalHours % 24) + 24) % 24;
  return {
    ...cell,
    day_of_week,
    day_name: DAYS[day_of_week],
    hour_of_day,
  };
}

function formatWindowBadge(cell: SeasonalityCell, isDaily: boolean): string {
  const timePart = isDaily ? cell.day_name : `${cell.day_name} ${String(cell.hour_of_day).padStart(2, "0")}:00`;
  const sign = cell.relative_pct >= 0 ? "+" : "";
  return `${timePart} (${sign}${cell.relative_pct.toFixed(1)}%)`;
}

function cellBg(relPct: number | undefined): string {
  if (relPct === undefined) return "rgba(255,255,255,0.04)";
  if (relPct <= -10) return "rgba(16, 185, 129, 0.75)";
  if (relPct <= -3) return "rgba(16, 185, 129, 0.35)";
  if (relPct >= 10) return "rgba(239, 68, 68, 0.75)";
  if (relPct >= 3) return "rgba(245, 158, 11, 0.45)";
  return "rgba(148, 163, 184, 0.18)";
}

export default function SeasonalityHeatmap({ data }: { data: SeasonalityResponse }) {
  const [tz, setTz] = useState<"local" | "utc">("local");
  const isDaily = data.granularity === "1d";
  const offsetHours = useMemo(
    () => (tz === "local" ? Math.round(-new Date().getTimezoneOffset() / 60) : 0),
    [tz],
  );
  const tzLabel = tz === "local" ? "Local" : "UTC";

  const byKey = useMemo(() => {
    const map = new Map<string, SeasonalityCell>();
    for (const raw of data.cells) {
      const c = shiftCell(raw, offsetHours);
      map.set(`${c.day_of_week}-${c.hour_of_day}`, c);
    }
    return map;
  }, [data.cells, offsetHours]);

  const bestBuy = useMemo(
    () => (data.best_buy_window ? shiftCell(data.best_buy_window, offsetHours) : null),
    [data.best_buy_window, offsetHours],
  );
  const bestSell = useMemo(
    () => (data.best_sell_window ? shiftCell(data.best_sell_window, offsetHours) : null),
    [data.best_sell_window, offsetHours],
  );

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
              <Tooltip label="Not enough hourly scans yet — showing day-of-week patterns from daily snapshots">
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
                {bestBuy && (
                  <Badge size="sm" variant="light" color="teal">
                    Best Buy: {formatWindowBadge(bestBuy, isDaily)}
                  </Badge>
                )}
                {bestSell && (
                  <Badge size="sm" variant="light" color="red">
                    Peak Sell: {formatWindowBadge(bestSell, isDaily)}
                  </Badge>
                )}
              </>
            )}
            <SegmentedControl
              size="xs"
              value={tz}
              onChange={(v) => setTz(v as "local" | "utc")}
              data={[
                { label: "Local", value: "local" },
                { label: "UTC", value: "utc" },
              ]}
            />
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
      </Stack>
    </Paper>
  );
}
