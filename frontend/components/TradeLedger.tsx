"use client";

import {
  ActionIcon,
  Badge,
  Button,
  Card,
  Group,
  Modal,
  NumberInput,
  SegmentedControl,
  SimpleGrid,
  Stack,
  Table,
  Text,
  Textarea,
  TextInput,
  Title,
} from "@mantine/core";
import { useDisclosure } from "@mantine/hooks";
import { IconFileUpload, IconPlus, IconTrash } from "@tabler/icons-react";
import { useState } from "react";

import {
  useCreateTradeMutation,
  useDeleteTradeMutation,
  useImportTradesMutation,
  useLedger,
  useLedgerSummary,
} from "@/lib/queries";

export default function TradeLedger() {
  const ledgerQuery = useLedger();
  const summaryQuery = useLedgerSummary();
  const createTrade = useCreateTradeMutation();
  const deleteTrade = useDeleteTradeMutation();
  const importCsv = useImportTradesMutation();

  const [addOpened, { open: openAdd, close: closeAdd }] = useDisclosure(false);
  const [importOpened, { open: openImport, close: closeImport }] = useDisclosure(false);

  const [itemName, setItemName] = useState("");
  const [side, setSide] = useState<"buy" | "sell">("buy");
  const [quantity, setQuantity] = useState<number>(1);
  const [priceGold, setPriceGold] = useState<number>(1.0);
  const [notes, setNotes] = useState("");
  const [csvText, setCsvText] = useState("");

  const summary = summaryQuery.data;
  const trades = ledgerQuery.data ?? [];

  const handleAddSubmit = () => {
    if (!itemName.trim() || quantity <= 0 || priceGold < 0) return;
    const isNumericId = /^\d+$/.test(itemName.trim());
    createTrade.mutate(
      {
        ...(isNumericId
          ? { item_id: Number(itemName.trim()) }
          : { item_name: itemName.trim() }),
        side,
        quantity,
        unit_price_copper: Math.round(priceGold * 10_000),
        notes: notes.trim(),
      },
      {
        onSuccess: () => {
          setItemName("");
          setNotes("");
          closeAdd();
        },
      },
    );
  };

  const handleImportSubmit = () => {
    if (!csvText.trim()) return;
    importCsv.mutate(csvText, {
      onSuccess: () => {
        setCsvText("");
        closeImport();
      },
    });
  };

  return (
    <Stack gap="md">
      <Group justify="space-between" wrap="wrap">
        <div>
          <Title order={3}>Portfolio & Trade Ledger</Title>
          <Text size="xs" c="dimmed">
            FIFO cost-basis realized P&L (5% AH cut on sells) + mark-to-market open inventory
          </Text>
        </div>
        <Group gap="xs">
          <Button
            size="xs"
            variant="light"
            leftSection={<IconFileUpload size={14} />}
            onClick={openImport}
          >
            Import CSV / TSM
          </Button>
          <Button size="xs" leftSection={<IconPlus size={14} />} onClick={openAdd}>
            Log Trade
          </Button>
        </Group>
      </Group>

      {summary && (
        <SimpleGrid cols={{ base: 2, sm: 4 }} spacing="sm">
          <Card withBorder p="sm" radius="md" bg="dark.7">
            <Text size="xs" c="dimmed">
              Realized P&L
            </Text>
            <Text
              size="lg"
              fw={700}
              c={summary.total_realized_pnl_copper >= 0 ? "teal.4" : "red.4"}
            >
              {summary.total_realized_pnl_formatted}
            </Text>
          </Card>
          <Card withBorder p="sm" radius="md" bg="dark.7">
            <Text size="xs" c="dimmed">
              Unrealized P&L
            </Text>
            <Text
              size="lg"
              fw={700}
              c={summary.total_unrealized_pnl_copper >= 0 ? "teal.4" : "red.4"}
            >
              {summary.total_unrealized_pnl_formatted}
            </Text>
          </Card>
          <Card withBorder p="sm" radius="md" bg="dark.7">
            <Text size="xs" c="dimmed">
              Win Rate ({summary.sell_count} sells)
            </Text>
            <Text size="lg" fw={700}>
              {summary.win_rate_pct.toFixed(1)}%
            </Text>
          </Card>
          <Card withBorder p="sm" radius="md" bg="dark.7">
            <Text size="xs" c="dimmed">
              Open Positions
            </Text>
            <Text size="lg" fw={700}>
              {summary.open_positions_count}
            </Text>
          </Card>
        </SimpleGrid>
      )}

      {summary && summary.positions.length > 0 && (
        <Card withBorder p="md" radius="md" bg="dark.7">
          <Title order={5} mb="xs">
            Positions & Item P&L
          </Title>
          <Table.ScrollContainer minWidth={600}>
            <Table striped highlightOnHover verticalSpacing="xs">
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Item</Table.Th>
                  <Table.Th ta="right">Open Qty</Table.Th>
                  <Table.Th ta="right">Avg Cost</Table.Th>
                  <Table.Th ta="right">Mark Price</Table.Th>
                  <Table.Th ta="right">Unrealized P&L</Table.Th>
                  <Table.Th ta="right">Realized P&L</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {summary.positions.map((pos) => (
                  <Table.Tr key={pos.item_id}>
                    <Table.Td fw={500}>{pos.item_name}</Table.Td>
                    <Table.Td ta="right">{pos.open_qty}</Table.Td>
                    <Table.Td ta="right">{pos.avg_cost_formatted}</Table.Td>
                    <Table.Td ta="right">{pos.mark_price_formatted}</Table.Td>
                    <Table.Td
                      ta="right"
                      c={pos.unrealized_pnl_copper >= 0 ? "teal.4" : "red.4"}
                    >
                      {pos.unrealized_pnl_formatted}
                    </Table.Td>
                    <Table.Td
                      ta="right"
                      c={pos.realized_pnl_copper >= 0 ? "teal.4" : "red.4"}
                    >
                      {pos.realized_pnl_formatted}
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        </Card>
      )}

      <Card withBorder p="md" radius="md" bg="dark.7">
        <Title order={5} mb="xs">
          Trade History ({trades.length})
        </Title>
        {trades.length === 0 ? (
          <Text size="sm" c="dimmed">
            No trades logged yet. Click &ldquo;Log Trade&rdquo; or import a CSV/TSM export.
          </Text>
        ) : (
          <Table.ScrollContainer minWidth={650}>
            <Table striped highlightOnHover verticalSpacing="xs">
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Date</Table.Th>
                  <Table.Th>Side</Table.Th>
                  <Table.Th>Item</Table.Th>
                  <Table.Th ta="right">Qty</Table.Th>
                  <Table.Th ta="right">Unit Price</Table.Th>
                  <Table.Th ta="right">Total</Table.Th>
                  <Table.Th>Notes</Table.Th>
                  <Table.Th />
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {trades.map((t) => (
                  <Table.Tr key={t.id}>
                    <Table.Td fz="xs" c="dimmed">
                      {new Date(t.executed_at).toLocaleDateString()}
                    </Table.Td>
                    <Table.Td>
                      <Badge size="xs" color={t.side === "buy" ? "teal" : "blue"} variant="light">
                        {t.side.toUpperCase()}
                      </Badge>
                    </Table.Td>
                    <Table.Td fw={500}>{t.item_name}</Table.Td>
                    <Table.Td ta="right">{t.quantity}</Table.Td>
                    <Table.Td ta="right">{t.unit_price_formatted}</Table.Td>
                    <Table.Td ta="right">{t.total_formatted}</Table.Td>
                    <Table.Td fz="xs" c="dimmed">
                      {t.notes || t.source}
                    </Table.Td>
                    <Table.Td ta="right">
                      <ActionIcon
                        size="sm"
                        variant="subtle"
                        color="red"
                        aria-label="Delete trade"
                        onClick={() => deleteTrade.mutate(t.id)}
                      >
                        <IconTrash size={14} />
                      </ActionIcon>
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        )}
      </Card>

      <Modal opened={addOpened} onClose={closeAdd} title="Log Trade" centered>
        <Stack gap="sm">
          <SegmentedControl
            value={side}
            onChange={(v) => setSide(v as "buy" | "sell")}
            data={[
              { label: "Buy", value: "buy" },
              { label: "Sell", value: "sell" },
            ]}
          />
          <TextInput
            label="Item Name or ID"
            placeholder="e.g. Dreamfoil or 13444"
            value={itemName}
            onChange={(e) => setItemName(e.currentTarget.value)}
            required
          />
          <Group grow>
            <NumberInput
              label="Quantity"
              min={1}
              value={quantity}
              onChange={(v) => setQuantity(Number(v) || 1)}
            />
            <NumberInput
              label="Unit Price (Gold)"
              min={0}
              decimalScale={4}
              value={priceGold}
              onChange={(v) => setPriceGold(Number(v) || 0)}
            />
          </Group>
          <TextInput
            label="Notes"
            placeholder="Optional note"
            value={notes}
            onChange={(e) => setNotes(e.currentTarget.value)}
          />
          <Group justify="flex-end" mt="xs">
            <Button variant="default" onClick={closeAdd}>
              Cancel
            </Button>
            <Button onClick={handleAddSubmit} loading={createTrade.isPending}>
              Save Trade
            </Button>
          </Group>
        </Stack>
      </Modal>

      <Modal opened={importOpened} onClose={closeImport} title="Import CSV / TSM Accounting" size="lg" centered>
        <Stack gap="sm">
          <Text size="xs" c="dimmed">
            Paste either a TSM Accounting CSV (<code>itemString,itemName,type,quantity,price,time</code>)
            or a generic CSV (<code>item_name,side,quantity,unit_price_copper,executed_at,notes</code>).
          </Text>
          <Textarea
            minRows={8}
            placeholder="item_name,side,quantity,unit_price_copper,executed_at,notes"
            value={csvText}
            onChange={(e) => setCsvText(e.currentTarget.value)}
          />
          <Group justify="flex-end">
            <Button variant="default" onClick={closeImport}>
              Cancel
            </Button>
            <Button onClick={handleImportSubmit} loading={importCsv.isPending}>
              Import Trades
            </Button>
          </Group>
        </Stack>
      </Modal>
    </Stack>
  );
}
