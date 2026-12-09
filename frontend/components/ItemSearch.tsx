"use client";

import {
  Avatar,
  Badge,
  Box,
  Button,
  Divider,
  Group,
  Loader,
  Paper,
  ScrollArea,
  Select,
  Stack,
  Text,
  TextInput,
  UnstyledButton,
} from "@mantine/core";
import { useClickOutside, useDebouncedValue } from "@mantine/hooks";
import { IconCheck, IconPlus, IconSearch } from "@tabler/icons-react";
import { useEffect, useState } from "react";

import { iconUrl, type SearchResult } from "@/lib/api";
import { useItemFacets, useItemSearch } from "@/lib/queries";

interface Props {
  watchedIds: Set<number>;
  onSelect: (item: SearchResult) => void;
  onWatch: (item: SearchResult) => Promise<unknown>;
}

export default function ItemSearch({ watchedIds, onSelect, onWatch }: Props) {
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState<string | null>(null);
  const [profession, setProfession] = useState<string | null>(null);
  const [debounced] = useDebouncedValue(query, 200);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [pendingId, setPendingId] = useState<number | null>(null);

  const containerRef = useClickOutside(() => setOpen(false));
  const facetsQuery = useItemFacets();
  const hasFilter = Boolean(debounced.trim() || category || profession);
  const { data, isFetching } = useItemSearch({
    q: debounced,
    category,
    profession,
    limit: 12,
  });
  const results = hasFilter ? (data?.results ?? []) : [];

  useEffect(() => {
    setActive(0);
    if (hasFilter) {
      setOpen(true);
    }
  }, [debounced, category, profession, hasFilter]);

  function choose(item: SearchResult) {
    onSelect(item);
    setOpen(false);
    setQuery("");
  }

  async function watch(item: SearchResult) {
    setPendingId(item.item_id);
    try {
      await onWatch(item);
    } finally {
      setPendingId(null);
    }
  }

  function onKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (!open || !results.length) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((i) => (i + 1) % results.length);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((i) => (i - 1 + results.length) % results.length);
    } else if (e.key === "Enter") {
      e.preventDefault();
      const target = results[active] ?? results[0];
      if (target) choose(target);
    } else if (e.key === "Escape") {
      setOpen(false);
    }
  }

  return (
    <Box ref={containerRef} pos="relative" w={{ base: "100%", sm: 420 }}>
      <TextInput
        value={query}
        onChange={(e) => setQuery(e.currentTarget.value)}
        onFocus={() => setOpen(true)}
        onKeyDown={onKeyDown}
        placeholder="Search items, or filter by category / profession…"
        aria-label="Search items"
        leftSection={<IconSearch size={16} />}
        rightSection={isFetching ? <Loader size="xs" /> : null}
      />

      {open && (
        <Paper
          withBorder
          shadow="xl"
          radius="md"
          pos="absolute"
          top="100%"
          left={0}
          right={0}
          mt={4}
          style={{ zIndex: 30 }}
          bg="dark.7"
        >
          <Group gap="xs" p="xs" wrap="nowrap">
            <Select
              size="xs"
              clearable
              placeholder="Category"
              value={category}
              onChange={setCategory}
              data={(facetsQuery.data?.categories ?? []).map((c) => ({
                value: c.slug,
                label: c.label,
              }))}
              comboboxProps={{ withinPortal: false }}
              style={{ flex: 1 }}
            />
            <Select
              size="xs"
              clearable
              placeholder="Profession"
              value={profession}
              onChange={setProfession}
              data={(facetsQuery.data?.professions ?? []).map((p) => ({
                value: p,
                label: p.replace("_", " ").replace(/\b\w/g, (m) => m.toUpperCase()),
              }))}
              comboboxProps={{ withinPortal: false }}
              style={{ flex: 1 }}
            />
          </Group>
          <Divider color="dark.5" />
          <ScrollArea.Autosize mah={360}>
            {!hasFilter ? (
              <Text size="xs" c="dimmed" p="sm">
                Type an item name/ID or pick a category or profession to browse.
              </Text>
            ) : results.length === 0 && !isFetching ? (
              <Text size="sm" c="dimmed" p="md">
                No items match your filters.
              </Text>
            ) : (
              <Stack gap={0}>
                {results.map((r, idx) => {
                  const watched = watchedIds.has(r.item_id) || r.is_watched;
                  const icon = iconUrl(r.icon);
                  return (
                    <Group
                      key={r.item_id}
                      role="option"
                      aria-selected={idx === active}
                      onMouseEnter={() => setActive(idx)}
                      justify="space-between"
                      wrap="nowrap"
                      gap="sm"
                      px="sm"
                      py="xs"
                      bg={idx === active ? "dark.5" : "transparent"}
                    >
                      <UnstyledButton
                        onClick={() => choose(r)}
                        style={{ display: "flex", alignItems: "center", flex: 1, minWidth: 0 }}
                      >
                        <Group wrap="nowrap" gap="sm" miw={0} flex={1}>
                          <Avatar src={icon} size="sm" radius="sm" alt={r.name}>
                            {r.name.slice(0, 1)}
                          </Avatar>
                          <Box miw={0}>
                            <Text size="sm" fw={500} c="white" truncate>
                              {r.name}
                            </Text>
                            <Text size="xs" c="dimmed" truncate>
                              #{r.item_id}
                              {r.category_label ? ` · ${r.category_label}` : ""}
                              {" · "}
                              {r.min_buyout_formatted ?? "no listings"}
                              {r.quantity !== null && ` · ${r.quantity} listed`}
                            </Text>
                          </Box>
                        </Group>
                      </UnstyledButton>
                      {watched ? (
                        <Badge
                          color="teal"
                          variant="light"
                          size="sm"
                          leftSection={<IconCheck size={12} />}
                        >
                          Watching
                        </Badge>
                      ) : (
                        <Button
                          size="compact-xs"
                          variant="light"
                          color="teal"
                          loading={pendingId === r.item_id}
                          leftSection={<IconPlus size={12} />}
                          onClick={() => void watch(r)}
                        >
                          Watch
                        </Button>
                      )}
                    </Group>
                  );
                })}
              </Stack>
            )}
          </ScrollArea.Autosize>
        </Paper>
      )}
    </Box>
  );
}
