"use client";

import {
  ActionIcon,
  Anchor,
  Avatar,
  Badge,
  Box,
  Button,
  Group,
  Modal,
  NumberInput,
  Paper,
  SegmentedControl,
  Skeleton,
  Stack,
  Table,
  Text,
  TextInput,
  Tooltip,
} from "@mantine/core";
import { IconCheck, IconEdit, IconPlayerPause, IconPlayerPlay, IconTrash, IconX } from "@tabler/icons-react";
import { useState } from "react";

import { iconUrl, type WatchlistEntry, type WatchlistUpdate } from "@/lib/api";

interface Props {
  entries: WatchlistEntry[];
  dealIds: Set<number>;
  selectedId: number | null;
  loading?: boolean;
  onSelect: (itemId: number, name: string) => void;
  onUpdate: (itemId: number, patch: WatchlistUpdate) => Promise<unknown>;
  onDelete: (itemId: number) => Promise<unknown>;
}

interface Draft {
  category: string;
  z_threshold: number;
  discount_pct_threshold: number;
  notes: string;
}

function fmtPct(discount: number | null | undefined) {
  if (discount === null || discount === undefined) return "—";
  return discount > 0 ? `-${discount.toFixed(1)}%` : `+${Math.abs(discount).toFixed(1)}%`;
}

export default function WatchlistTable({
  entries,
  dealIds,
  selectedId,
  loading,
  onSelect,
  onUpdate,
  onDelete,
}: Props) {
  const [editing, setEditing] = useState<number | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [confirmDelete, setConfirmDelete] = useState<WatchlistEntry | null>(null);
  const [filter, setFilter] = useState<"all" | "deals" | "paused">("all");
  const [validationError, setValidationError] = useState<string | null>(null);

  const filtered = entries
    .filter((w) => {
      if (filter === "deals") return w.enabled && dealIds.has(w.item_id);
      if (filter === "paused") return !w.enabled;
      return true;
    })
    .sort((a, b) => {
      if (a.enabled !== b.enabled) return a.enabled ? -1 : 1;
      return (b.market?.discount_pct ?? -Infinity) - (a.market?.discount_pct ?? -Infinity);
    });

  async function run(itemId: number, action: () => Promise<unknown>) {
    setBusyId(itemId);
    setValidationError(null);
    try {
      await action();
    } finally {
      setBusyId(null);
    }
  }

  function startEdit(w: WatchlistEntry) {
    setEditing(w.item_id);
    setValidationError(null);
    setDraft({
      category: w.category,
      z_threshold: w.z_threshold,
      discount_pct_threshold: w.discount_pct_threshold,
      notes: w.notes,
    });
  }

  async function saveEdit(itemId: number) {
    if (!draft) return;
    if (
      !(draft.z_threshold > 0 && draft.z_threshold <= 10) ||
      !(draft.discount_pct_threshold > 0 && draft.discount_pct_threshold < 100)
    ) {
      setValidationError("Z-threshold must be 0.1–10 and discount must be 1–99%.");
      return;
    }
    await run(itemId, async () => {
      await onUpdate(itemId, {
        category: draft.category.trim() || "flip",
        z_threshold: draft.z_threshold,
        discount_pct_threshold: draft.discount_pct_threshold,
        notes: draft.notes,
      });
      setEditing(null);
      setDraft(null);
    });
  }

  if (loading && !entries.length) {
    return (
      <Stack gap="xs">
        <Skeleton height={44} radius="md" />
        <Skeleton height={44} radius="md" />
        <Skeleton height={44} radius="md" />
      </Stack>
    );
  }

  return (
    <>
      <Group justify="space-between" mb="xs">
        <SegmentedControl
          size="xs"
          value={filter}
          onChange={(v) => setFilter(v as "all" | "deals" | "paused")}
          data={[
            { label: `All (${entries.length})`, value: "all" },
            { label: `Snipes (${dealIds.size})`, value: "deals" },
            { label: `Paused (${entries.filter((e) => !e.enabled).length})`, value: "paused" },
          ]}
        />
        {validationError && (
          <Text size="xs" c="red.4">
            {validationError}
          </Text>
        )}
      </Group>

      {!filtered.length ? (
        <Paper withBorder p="xl" ta="center" bg="dark.7">
          <Text size="sm" c="dimmed">
            {entries.length
              ? "No watchlist items match this filter."
              : "Your watchlist is empty. Use the search bar above to add items."}
          </Text>
        </Paper>
      ) : (
        <Paper withBorder radius="md" style={{ overflow: "hidden" }} bg="dark.7">
          <Table.ScrollContainer minWidth={820}>
            <Table highlightOnHover verticalSpacing="xs" horizontalSpacing="sm">
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Item</Table.Th>
                  <Table.Th>Buyout</Table.Th>
                  <Table.Th>30d Median</Table.Th>
                  <Table.Th>vs. Median</Table.Th>
                  <Table.Th>Z-Score</Table.Th>
                  <Table.Th>Qty</Table.Th>
                  <Table.Th>Sold/Day</Table.Th>
                  <Table.Th>Alert When</Table.Th>
                  <Table.Th ta="right">Actions</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {filtered.map((w) => {
                  const m = w.market;
                  const isEditing = editing === w.item_id && draft;
                  const icon = iconUrl(m?.icon);
                  const isSelected = selectedId === w.item_id;
                  return (
                    <Table.Tr
                      key={w.item_id}
                      onClick={() => !isEditing && onSelect(w.item_id, w.name)}
                      bg={isSelected ? "dark.5" : undefined}
                      style={{
                        cursor: isEditing ? "default" : "pointer",
                        opacity: w.enabled ? 1 : 0.55,
                      }}
                    >
                      <Table.Td>
                        <Group gap="xs" wrap="nowrap">
                          <Avatar src={icon} size="sm" radius="sm" alt={w.name}>
                            {w.name.slice(0, 1)}
                          </Avatar>
                          <Box miw={0}>
                            <Group gap={6} wrap="nowrap">
                              <Anchor
                                href={
                                  m?.umbral_url ??
                                  `https://umbralmarket.com/forever/item/${w.item_id}`
                                }
                                target="_blank"
                                rel="noreferrer"
                                size="sm"
                                fw={500}
                                c="white"
                                onClick={(e) => e.stopPropagation()}
                              >
                                {w.name}
                              </Anchor>
                              {dealIds.has(w.item_id) && (
                                <Badge color="teal" variant="light" size="xs">
                                  SNIPE
                                </Badge>
                              )}
                              {!w.enabled && (
                                <Badge color="gray" variant="light" size="xs">
                                  PAUSED
                                </Badge>
                              )}
                            </Group>
                            {isEditing ? (
                              <Group gap={6} mt={4} onClick={(e) => e.stopPropagation()}>
                                <TextInput
                                  size="xs"
                                  w={96}
                                  value={draft.category}
                                  onChange={(e) =>
                                    setDraft({ ...draft, category: e.currentTarget.value })
                                  }
                                  placeholder="category"
                                  aria-label="Category"
                                />
                                <TextInput
                                  size="xs"
                                  w={160}
                                  value={draft.notes}
                                  onChange={(e) =>
                                    setDraft({ ...draft, notes: e.currentTarget.value })
                                  }
                                  placeholder="notes"
                                  aria-label="Notes"
                                />
                              </Group>
                            ) : (
                              <Text size="xs" c="dimmed" truncate>
                                {w.category}
                                {w.notes && ` · ${w.notes}`}
                              </Text>
                            )}
                          </Box>
                        </Group>
                      </Table.Td>
                      <Table.Td>
                        <Text size="sm" c="yellow.4" fw={500}>
                          {m?.min_buyout_formatted ?? "—"}
                        </Text>
                      </Table.Td>
                      <Table.Td>
                        <Text size="sm" c="gray.3">
                          {m?.median_30d_formatted ?? "—"}
                        </Text>
                      </Table.Td>
                      <Table.Td>
                        <Text
                          size="sm"
                          fw={500}
                          c={(m?.discount_pct ?? 0) > 0 ? "teal.4" : "red.4"}
                        >
                          {fmtPct(m?.discount_pct)}
                        </Text>
                      </Table.Td>
                      <Table.Td>
                        <Text size="sm" c="gray.3">
                          {m?.z_score !== null && m?.z_score !== undefined
                            ? `${m.z_score.toFixed(2)}σ`
                            : "—"}
                        </Text>
                      </Table.Td>
                      <Table.Td>
                        <Text size="sm" c="dimmed">
                          {m?.quantity?.toLocaleString() ?? "—"}
                        </Text>
                      </Table.Td>
                      <Table.Td>
                        <Text size="sm" c="dimmed">
                          {m?.sold_per_day !== null && m?.sold_per_day !== undefined
                            ? m.sold_per_day.toFixed(1)
                            : "—"}
                        </Text>
                      </Table.Td>
                      <Table.Td onClick={(e) => isEditing && e.stopPropagation()}>
                        {isEditing ? (
                          <Group gap={4} wrap="nowrap">
                            <NumberInput
                              size="xs"
                              w={64}
                              min={0.1}
                              max={10}
                              step={0.1}
                              decimalScale={1}
                              value={draft.z_threshold}
                              onChange={(val) =>
                                setDraft({ ...draft, z_threshold: Number(val) || 0 })
                              }
                              aria-label="Z-score threshold"
                            />
                            <Text size="xs" c="dimmed">
                              σ /
                            </Text>
                            <NumberInput
                              size="xs"
                              w={64}
                              min={1}
                              max={99}
                              step={1}
                              suffix="%"
                              value={draft.discount_pct_threshold}
                              onChange={(val) =>
                                setDraft({ ...draft, discount_pct_threshold: Number(val) || 0 })
                              }
                              aria-label="Discount threshold percent"
                            />
                          </Group>
                        ) : (
                          <Text size="xs" c="gray.4">
                            z ≤ -{w.z_threshold} or ≥ {w.discount_pct_threshold}% off
                          </Text>
                        )}
                      </Table.Td>
                      <Table.Td ta="right" onClick={(e) => e.stopPropagation()}>
                        {isEditing ? (
                          <Group gap={4} justify="flex-end" wrap="nowrap">
                            <Tooltip label="Save">
                              <ActionIcon
                                color="teal"
                                variant="filled"
                                size="sm"
                                loading={busyId === w.item_id}
                                onClick={() => void saveEdit(w.item_id)}
                                aria-label="Save"
                              >
                                <IconCheck size={14} />
                              </ActionIcon>
                            </Tooltip>
                            <Tooltip label="Cancel">
                              <ActionIcon
                                color="gray"
                                variant="subtle"
                                size="sm"
                                onClick={() => {
                                  setEditing(null);
                                  setDraft(null);
                                  setValidationError(null);
                                }}
                                aria-label="Cancel"
                              >
                                <IconX size={14} />
                              </ActionIcon>
                            </Tooltip>
                          </Group>
                        ) : (
                          <Group gap={4} justify="flex-end" wrap="nowrap">
                            <Tooltip label={w.enabled ? "Pause alerts" : "Resume alerts"}>
                              <ActionIcon
                                color={w.enabled ? "gray" : "teal"}
                                variant="subtle"
                                size="sm"
                                loading={busyId === w.item_id}
                                onClick={() =>
                                  void run(w.item_id, () =>
                                    onUpdate(w.item_id, { enabled: !w.enabled }),
                                  )
                                }
                                aria-label={w.enabled ? "Pause alerts" : "Resume alerts"}
                              >
                                {w.enabled ? (
                                  <IconPlayerPause size={14} />
                                ) : (
                                  <IconPlayerPlay size={14} />
                                )}
                              </ActionIcon>
                            </Tooltip>
                            <Tooltip label="Edit thresholds">
                              <ActionIcon
                                color="gray"
                                variant="subtle"
                                size="sm"
                                onClick={() => startEdit(w)}
                                aria-label="Edit thresholds"
                              >
                                <IconEdit size={14} />
                              </ActionIcon>
                            </Tooltip>
                            <Tooltip label="Remove from watchlist">
                              <ActionIcon
                                color="red"
                                variant="subtle"
                                size="sm"
                                loading={busyId === w.item_id}
                                onClick={() => setConfirmDelete(w)}
                                aria-label="Remove from watchlist"
                              >
                                <IconTrash size={14} />
                              </ActionIcon>
                            </Tooltip>
                          </Group>
                        )}
                      </Table.Td>
                    </Table.Tr>
                  );
                })}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        </Paper>
      )}

      <Modal
        opened={confirmDelete !== null}
        onClose={() => setConfirmDelete(null)}
        title="Remove from watchlist"
        centered
        size="sm"
      >
        <Text size="sm" mb="lg">
          Remove <strong>{confirmDelete?.name}</strong> from the shared watchlist? Any Discord DM
          subscriptions for this item will also be cleared.
        </Text>
        <Group justify="flex-end">
          <Button variant="subtle" color="gray" onClick={() => setConfirmDelete(null)}>
            Cancel
          </Button>
          <Button
            color="red"
            loading={confirmDelete !== null && busyId === confirmDelete.item_id}
            onClick={() => {
              if (!confirmDelete) return;
              const target = confirmDelete;
              setConfirmDelete(null);
              void run(target.item_id, () => onDelete(target.item_id));
            }}
          >
            Remove
          </Button>
        </Group>
      </Modal>
    </>
  );
}
