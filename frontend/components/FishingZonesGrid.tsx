"use client";

import { Anchor, Badge, Box, Card, Divider, Group, SimpleGrid, Stack, Text, Title } from "@mantine/core";

import type { FishingZone } from "@/lib/api";

export default function FishingZonesGrid({
  zones,
  onSelectItem,
}: {
  zones: FishingZone[];
  onSelectItem: (item: { id: number; name: string }) => void;
}) {
  return (
    <Box>
      <Title order={4} c="white" mb="sm">
        Fishing Zone Gold/Hr Planner
      </Title>
      <SimpleGrid cols={{ base: 1, sm: 2, lg: 4 }} spacing="md">
        {zones.map((z) => (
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
                    onClick={() => onSelectItem({ id: d.item_id, name: d.name })}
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
  );
}
