import { Button, Card, Group, Modal, Table, Text, Title } from '@mantine/core';
import { IconDownload, IconKey, IconRefresh } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { generateMissingPins, getTeamPins, regenerateTeamPin, TeamPin } from '@services/kyykka';

function downloadCsv(filename: string, pins: TeamPin[]) {
  const quote = (value: string) => `"${value.replace(/"/g, '""')}"`;
  const rows = [['Joukkue', 'PIN'], ...pins.map((p) => [p.team_name, p.pin ?? ''])];
  const csv = rows.map((row) => row.map(quote).join(',')).join('\n');
  const url = URL.createObjectURL(new Blob([`﻿${csv}`], { type: 'text/csv' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

/** Admin view of the teams' PINs (spec section 1.2): always visible, regenerate on demand. */
export default function TeamPinsCard({ tournamentId }: { tournamentId: number }) {
  const { t } = useTranslation();
  const swrPins = getTeamPins(tournamentId);
  const pins = swrPins.data?.data || [];
  const missing = pins.filter((p) => p.pin == null).length;
  const [toRegenerate, setToRegenerate] = useState<TeamPin | null>(null);

  return (
    <Card withBorder radius="md" mb="lg">
      <Modal
        opened={toRegenerate != null}
        onClose={() => setToRegenerate(null)}
        title={t('pins_regenerate_button')}
      >
        <Text size="sm">
          {t('pins_regenerate_confirm', { team: toRegenerate?.team_name ?? '' })}
        </Text>
        <Group justify="flex-end" mt="lg">
          <Button variant="default" onClick={() => setToRegenerate(null)}>
            {t('cancel_button')}
          </Button>
          <Button
            color="orange"
            onClick={async () => {
              if (toRegenerate != null) await regenerateTeamPin(tournamentId, toRegenerate.team_id);
              setToRegenerate(null);
              await swrPins.mutate();
            }}
          >
            {t('pins_regenerate_button')}
          </Button>
        </Group>
      </Modal>
      <Group justify="space-between">
        <Title order={3}>{t('pins_title')}</Title>
        <Group gap="xs">
          <Button
            leftSection={<IconKey size={18} />}
            color="green"
            disabled={missing === 0}
            onClick={async () => {
              await generateMissingPins(tournamentId);
              await swrPins.mutate();
            }}
          >
            {t('pins_generate_button')}
          </Button>
          <Button
            variant="light"
            leftSection={<IconDownload size={18} />}
            disabled={pins.length === 0}
            onClick={() => downloadCsv(`pin-koodit-${tournamentId}.csv`, pins)}
          >
            {t('pins_download_csv')}
          </Button>
        </Group>
      </Group>
      <Text size="sm" c="dimmed" mt="xs">
        {t('pins_description')}
      </Text>
      {pins.length === 0 ? (
        <Text mt="md">{t('pins_no_teams')}</Text>
      ) : (
        <Table mt="md" striped>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>{t('team_title')}</Table.Th>
              <Table.Th>PIN</Table.Th>
              <Table.Th />
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {pins.map((team) => (
              <Table.Tr key={team.team_id}>
                <Table.Td>{team.team_name}</Table.Td>
                <Table.Td ff="monospace" fz="lg">
                  {team.pin ?? <Text c="dimmed">{t('pins_none')}</Text>}
                </Table.Td>
                <Table.Td ta="right">
                  {team.pin != null && (
                    <Button
                      size="xs"
                      variant="subtle"
                      color="orange"
                      leftSection={<IconRefresh size={14} />}
                      onClick={() => setToRegenerate(team)}
                    >
                      {t('pins_regenerate_button')}
                    </Button>
                  )}
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      )}
    </Card>
  );
}
