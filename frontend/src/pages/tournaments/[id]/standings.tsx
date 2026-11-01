import { ActionIcon, Alert, Anchor, Button, Card, Group, Stack, Text, Title } from '@mantine/core';
import { showNotification } from '@mantine/notifications';
import { IconAlertCircle, IconArrowDown, IconArrowUp } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { StandingsTable } from '@components/kyykka/standings_table';
import { getTournamentIdFromRouter } from '@components/utils/util';
import TournamentLayout from '@pages/tournaments/_tournament_layout';
import { GroupStanding, decideTie, getKyykkaStandings } from '@services/kyykka_standings';
import { boardPath } from '@services/routes';

/** The admin orders the teams of an unresolved tie; the system never draws lots (spec 6). */
function TieDecision({
  tournamentId,
  group,
  tie,
  onSaved,
}: {
  tournamentId: number;
  group: GroupStanding;
  tie: number[];
  onSaved: () => void;
}) {
  const { t } = useTranslation();
  const [order, setOrder] = useState(tie);
  const [saving, setSaving] = useState(false);
  const names = Object.fromEntries(group.rows.map((row) => [row.team_id, row.team_name]));
  const firstPosition = group.rows.find((row) => row.team_id === tie[0])?.position ?? 1;
  const move = (index: number, step: number) => {
    const next = [...order];
    [next[index], next[index + step]] = [next[index + step], next[index]];
    setOrder(next);
  };

  return (
    <Alert icon={<IconAlertCircle size={16} />} color="orange" mt="md" radius="md">
      <Text size="sm" fw={500}>
        {t('standings_decision_title')}
      </Text>
      <Text size="sm">{t('standings_decision_description')}</Text>
      <Stack gap={4} mt="sm">
        {order.map((teamId, index) => (
          <Group key={teamId} gap="xs">
            <Text w={32}>{firstPosition + index}.</Text>
            <Text fw={500} style={{ flex: 1 }}>
              {names[teamId]}
            </Text>
            <ActionIcon
              variant="subtle"
              aria-label={t('standings_decision_up')}
              disabled={index === 0}
              onClick={() => move(index, -1)}
            >
              <IconArrowUp size={16} />
            </ActionIcon>
            <ActionIcon
              variant="subtle"
              aria-label={t('standings_decision_down')}
              disabled={index === order.length - 1}
              onClick={() => move(index, 1)}
            >
              <IconArrowDown size={16} />
            </ActionIcon>
          </Group>
        ))}
      </Stack>
      <Button
        mt="sm"
        color="orange"
        loading={saving}
        onClick={async () => {
          setSaving(true);
          const response = await decideTie(tournamentId, group.stage_item_id, order);
          setSaving(false);
          if (response == null) return;
          showNotification({ color: 'green', title: t('standings_decision_saved'), message: '' });
          onSaved();
        }}
      >
        {t('standings_decision_save')}
      </Button>
    </Alert>
  );
}

/** Group standings for the admin, with tie decisions (spec sections 6 and 10). */
export default function StandingsPage() {
  const { t } = useTranslation();
  const { tournamentData } = getTournamentIdFromRouter();
  const swrStandings = getKyykkaStandings(tournamentData.id);
  const groups = swrStandings.data?.data ?? [];
  const open = groups.filter((group) => group.status !== 'complete');

  return (
    <TournamentLayout tournament_id={tournamentData.id}>
      <Stack gap="md">
        <Title>{t('standings_title')}</Title>
        <Text c="dimmed">{t('standings_description')}</Text>
        <Group gap="lg">
          <Anchor href={boardPath(tournamentData.id)} target="_blank">
            {t('board_open_public')}
          </Anchor>
          <Anchor href={`${boardPath(tournamentData.id)}?naytto`} target="_blank">
            {t('board_open_display')}
          </Anchor>
        </Group>
        {groups.length > 0 &&
          (open.length === 0 ? (
            <Alert color="green" radius="md">
              {t('standings_ready_for_playoffs')}
            </Alert>
          ) : (
            <Alert color="blue" radius="md">
              {t('standings_not_ready_for_playoffs', {
                groups: open.map((group) => group.name).join(', '),
              })}
            </Alert>
          ))}
        {groups.map((group) => (
          <Card withBorder radius="md" key={group.stage_item_id}>
            <StandingsTable group={group} />
            {group.ties_to_decide.map((tie) => (
              <TieDecision
                key={tie.join('-')}
                tournamentId={tournamentData.id}
                group={group}
                tie={tie}
                onSaved={() => swrStandings.mutate()}
              />
            ))}
          </Card>
        ))}
      </Stack>
    </TournamentLayout>
  );
}
