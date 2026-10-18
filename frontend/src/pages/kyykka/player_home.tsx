import { Alert, Button, Loader, Stack, Text, Title } from '@mantine/core';
import { IconChevronRight, IconInfoCircle, IconUsers } from '@tabler/icons-react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';

import { getRunningTournaments, getTeamSession } from '@services/kyykka_team';
import { TEAM_PAGE, seriesLoginPath } from '@services/routes';
import PlayerLayout from './player_layout';

/** Front page: pick the series (spec section 1.2). */
export default function PlayerHomePage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { data, error, isLoading } = getRunningTournaments();
  const session = getTeamSession();
  const tournaments = data?.data || [];

  return (
    <PlayerLayout>
      {session != null && (
        <Button
          size="lg"
          fullWidth
          color="green"
          leftSection={<IconUsers size={22} />}
          onClick={() => navigate(TEAM_PAGE)}
        >
          {t('player_continue_as_team', { team: session.team_name })}
        </Button>
      )}

      <Title order={3}>{t('player_choose_series_title')}</Title>

      {isLoading && <Loader mx="auto" />}
      {error != null && (
        <Alert color="red" icon={<IconInfoCircle size={18} />}>
          {t('internal_server_error')}
        </Alert>
      )}
      {!isLoading && error == null && tournaments.length === 0 && (
        <Text c="dimmed">{t('player_no_running_series')}</Text>
      )}

      <Stack gap="sm">
        {tournaments.map((tournament) => (
          <Button
            key={tournament.id}
            size="xl"
            fullWidth
            variant="light"
            justify="space-between"
            rightSection={<IconChevronRight size={22} />}
            onClick={() => navigate(seriesLoginPath(tournament.id))}
          >
            {tournament.name}
          </Button>
        ))}
      </Stack>
    </PlayerLayout>
  );
}
