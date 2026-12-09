"use client";

import {
  ActionIcon,
  Anchor,
  Badge,
  Box,
  Collapse,
  Group,
  Paper,
  Select,
  Switch,
  Table,
  Text,
  Title,
} from "@mantine/core";
import { IconChevronDown, IconChevronRight } from "@tabler/icons-react";
import { Fragment, useState } from "react";

import type { ArbitrageRecipe, CraftStep } from "@/lib/api";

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

export default function ArbitrageTable({
  recipes,
  professions,
  profFilter,
  onProfFilterChange,
  hideLowLiquidity,
  onHideLowLiquidityChange,
  onSelectItem,
}: {
  recipes: ArbitrageRecipe[];
  professions: string[];
  profFilter: string;
  onProfFilterChange: (prof: string) => void;
  hideLowLiquidity: boolean;
  onHideLowLiquidityChange: (val: boolean) => void;
  onSelectItem: (item: { id: number; name: string }) => void;
}) {
  const [expandedRecipeId, setExpandedRecipeId] = useState<number | null>(null);

  return (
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
            onChange={(e) => onHideLowLiquidityChange(e.currentTarget.checked)}
          />
          <Select
            size="xs"
            w={160}
            value={profFilter}
            onChange={(v) => onProfFilterChange(v ?? "all")}
            data={[
              { label: "All Professions", value: "all" },
              ...professions.map((p) => ({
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
              {recipes.map((r) => {
                const isOpen = expandedRecipeId === r.recipe_id;
                const hasSteps = Boolean(r.craft_steps && r.craft_steps.length > 0);
                return (
                  <Fragment key={r.recipe_id}>
                    <Table.Tr
                      onClick={() => onSelectItem({ id: r.product_item_id, name: r.name })}
                      style={{ cursor: "pointer" }}
                    >
                      <Table.Td onClick={(e) => e.stopPropagation()}>
                        {hasSteps && (
                          <ActionIcon
                            size="xs"
                            variant="subtle"
                            color="gray"
                            aria-label="Toggle craft steps"
                            onClick={() => setExpandedRecipeId(isOpen ? null : r.recipe_id)}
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
  );
}
