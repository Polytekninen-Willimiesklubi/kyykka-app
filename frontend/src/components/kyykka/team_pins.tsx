import { Button, Card, Group, Modal, Table, Text, TextInput, Title } from '@mantine/core';
import { useForm } from '@mantine/form';
import { showNotification } from '@mantine/notifications';
import { IconDownload, IconEdit, IconKey, IconRefresh } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  TeamPin,
  TeamProfile,
  formatPin,
  generateMissingPins,
  getTeamPins,
  isValidPhone,
  regenerateTeamPin,
  updateTeamProfile,
} from '@services/kyykka';

// Same limits as the backend (bracket/kyykka/schema.py).
const SHORT_NAME_MAX_LENGTH = 15;
const CAPTAIN_NAME_MAX_LENGTH = 100;
const PHONE_MAX_LENGTH = 30;

function downloadCsv(filename: string, pins: TeamPin[]) {
  const quote = (value: string) => `"${value.replace(/"/g, '""')}"`;
  const rows = [
    ['Joukkue', 'Lyhenne', 'Kapteeni', 'Puhelin', 'PIN'],
    ...pins.map((p) => [
      p.team_name,
      p.short_name ?? '',
      p.captain_name ?? '',
      p.phone ?? '',
      p.pin != null ? formatPin(p.pin) : '',
    ]),
  ];
  const csv = rows.map((row) => row.map(quote).join(',')).join('\n');
  const url = URL.createObjectURL(new Blob([`﻿${csv}`], { type: 'text/csv' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

function TeamProfileForm({
  tournamentId,
  team,
  onDone,
}: {
  tournamentId: number;
  team: TeamPin;
  onDone: (saved: boolean) => void;
}) {
  const { t } = useTranslation();
  const form = useForm<TeamProfile>({
    initialValues: {
      short_name: team.short_name ?? '',
      captain_name: team.captain_name ?? '',
      phone: team.phone ?? '',
    },
    validate: {
      phone: (value) => (isValidPhone(value ?? '') ? null : t('team_phone_invalid')),
    },
  });

  return (
    <form
      onSubmit={form.onSubmit(async (values) => {
        const response = await updateTeamProfile(tournamentId, team.team_id, values);
        if (response == null) return;
        showNotification({ color: 'green', title: t('team_profile_saved'), message: '' });
        onDone(true);
      })}
    >
      <TextInput
        label={t('team_short_name_label')}
        description={t('team_short_name_description')}
        maxLength={SHORT_NAME_MAX_LENGTH}
        {...form.getInputProps('short_name')}
      />
      <TextInput
        mt="sm"
        label={t('team_captain_label')}
        maxLength={CAPTAIN_NAME_MAX_LENGTH}
        {...form.getInputProps('captain_name')}
      />
      <TextInput
        mt="sm"
        type="tel"
        label={t('team_phone_label')}
        maxLength={PHONE_MAX_LENGTH}
        {...form.getInputProps('phone')}
      />
      <Text size="xs" c="dimmed" mt="sm">
        {t('team_profile_privacy_note')}
      </Text>
      <Group justify="flex-end" mt="lg">
        <Button variant="default" onClick={() => onDone(false)}>
          {t('cancel_button')}
        </Button>
        <Button type="submit" color="green">
          {t('save_button')}
        </Button>
      </Group>
    </form>
  );
}

/**
 * Admin view of the teams (spec sections 1.2 and 9): PINs, regenerate on demand, and the
 * admin-only details (short name, captain, phone).
 */
export default function TeamPinsCard({ tournamentId }: { tournamentId: number }) {
  const { t } = useTranslation();
  const swrPins = getTeamPins(tournamentId);
  const pins = swrPins.data?.data || [];
  const missing = pins.filter((p) => p.pin == null).length;
  const [toRegenerate, setToRegenerate] = useState<TeamPin | null>(null);
  const [toEdit, setToEdit] = useState<TeamPin | null>(null);

  return (
    <Card withBorder radius="md" mb="lg">
      <Modal
        opened={toEdit != null}
        onClose={() => setToEdit(null)}
        title={t('team_profile_edit_title', { team: toEdit?.team_name ?? '' })}
      >
        {toEdit != null && (
          <TeamProfileForm
            tournamentId={tournamentId}
            team={toEdit}
            onDone={async (saved) => {
              setToEdit(null);
              if (saved) await swrPins.mutate();
            }}
          />
        )}
      </Modal>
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
              <Table.Th>{t('team_short_name_label')}</Table.Th>
              <Table.Th>{t('team_captain_label')}</Table.Th>
              <Table.Th>{t('team_phone_label')}</Table.Th>
              <Table.Th>PIN</Table.Th>
              <Table.Th />
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {pins.map((team) => (
              <Table.Tr key={team.team_id}>
                <Table.Td>{team.team_name}</Table.Td>
                <Table.Td>{team.short_name}</Table.Td>
                <Table.Td>{team.captain_name}</Table.Td>
                <Table.Td>{team.phone}</Table.Td>
                <Table.Td ff="monospace" fz="lg">
                  {team.pin != null ? (
                    formatPin(team.pin)
                  ) : (
                    <Text c="dimmed">{t('pins_none')}</Text>
                  )}
                </Table.Td>
                <Table.Td ta="right">
                  <Button
                    size="xs"
                    variant="subtle"
                    leftSection={<IconEdit size={14} />}
                    onClick={() => setToEdit(team)}
                  >
                    {t('team_profile_edit_button')}
                  </Button>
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
