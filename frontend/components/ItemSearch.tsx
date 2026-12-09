"use client";

import {
  Avatar,
  Badge,
  Box,
  Button,
  Group,
  Loader,
  Paper,
  ScrollArea,
  Stack,
  Text,
  TextInput,
  UnstyledButton,
} from "@mantine/core";
import { useClickOutside, useDebouncedValue } from "@mantine/hooks";
import { IconCheck, IconPlus, IconSearch } from "@tabler/icons-react";
import { useEffect, useState } from "react";

import { iconUrl, type SearchResult } from "@/lib/api";
import { useItemSearch } from "@/lib/queries";

interface Props {
  watchedIds: Set<number>;
  onSelect: (item: SearchResult) => void;
  onWatch: (item: SearchResult) => Promise<unknown>;
}

export default function ItemSearch({ watchedIds, onSelect, onWatch }: Props) {
  const [query, setQuery] = useState("");
  const [debounced] = useDebouncedValue(query, 200);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [pendingId, setPendingId] = useState<number | null>(null);

  const containerRef = useClickOutside(() => setOpen(false));
  const { data, isFetching } = useItemSearch(debounced, 8);
  const results = debounced.trim() ? (data?.results ?? []) : [];

  useEffect(() => {
    setActive(0);
    if (debounced.trim()) {
      setOpen(true);
    }
  }, [debounced]);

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
      choose(results[active]);
    } else if (e.key === "Escape") {
      setOpen(false);
    }
  }

  return (
    <Box ref={containerRef} pos="relative" w={{ base: "100%", sm: 380 }}>
      <TextInput
        value={query}
        onChange={(e) => setQuery(e.currentTarget.value)}
        onFocus={() => results.length && setOpen(true)}
        onKeyDown={onKeyDown}
        placeholder="Search any item by name or ID…"
        aria-label="Search items"
        leftSection={<IconSearch size={16} />}
        rightSection={isFetching ? <Loader size="xs" /> : null}
      />

      {open && query.trim() && (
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
          <ScrollArea.Autosize mah={360}>
            {results.length === 0 && !isFetching ? (
              <Text size="sm" c="dimmed" p="md">
                No items match “{query}”.
              </Text>
            ) : (
              <Stack gap={0}>
                {results.map((r, idx) => {
                  const watched = watchedIds.has(r.item_id) || r.is_watched;
                  const icon = iconUrl(r.icon);
                  return (
                    <UnstyledButton
                      key={r.item_id}
                      onMouseEnter={() => setActive(idx)}
                      onClick={() => choose(r)}
                      px="sm"
                      py="xs"
                      bg={idx === active ? "dark.5" : "transparent"}
                      style={{ display: "block", width: "100%" }}
                    >
                      <Group justify="space-between" wrap="nowrap" gap="sm">
                        <Group wrap="nowrap" gap="sm" miw={0} flex={1}>
                          <Avatar src={icon} size="sm" radius="sm" alt={r.name}>
                            {r.name.slice(0, 1)}
                          </Avatar>
                          <Box miw={0}>
                            <Text size="sm" fw={500} c="white" truncate>
                              {r.name}
                            </Text>
                            <Text size="xs" c="dimmed" truncate>
                              #{r.item_id} · {r.min_buyout_formatted ?? "no listings"}
                              {r.quantity !== null && ` · ${r.quantity} listed`}
                            </Text>
                          </Box>
                        </Group>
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
                            onClick={(e) => {
                              e.stopPropagation();
                              void watch(r);
                            }}
                          >
                            Watch
                          </Button>
                        )}
                      </Group>
                    </UnstyledButton>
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
