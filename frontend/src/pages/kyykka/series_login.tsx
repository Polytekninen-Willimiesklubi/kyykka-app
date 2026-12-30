import { Alert, Anchor, Center, Loader, PinInput, Select, Stack, Text, Title } from '@mantine/core';
import { IconAlertCircle, IconArrowLeft } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate, useParams } from 'react-router';

import PreloadLink from '@components/utils/link';
import {
  TeamLoginResult,
  getLoginTeams,
  getRunningTournaments,
  loginWithPin,
} from '@services/kyykka_team';
import { PLAYER_HOME, TEAM_PAGE } from '@services/routes';
import PlayerLayout from './player_layout';
import classes from './series_login.module.css';

const ERROR_KEYS: Record<Exclude<TeamLoginResult, 'ok'>, string> = {
  wrong_pin: 'player_pin_wrong',
  too_many_attempts: 'player_pin_too_many',
  error: 'internal_server_error',
};

/** Login to one series: choose the own team, then give its PIN (spec section 1.2). */
export default function SeriesLoginPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const tournamentId = Number(useParams().tournament_id);
  const { data, isLoading } = getRunningTournaments();
  const tournament = data?.data.find((item) => item.id === tournamentId);
  const teams = getLoginTeams(tournamentId);
  const [teamId, setTeamId] = useState<string | null>(null);
  const [pin, setPin] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<TeamLoginResult | null>(null);

  async function submit(value: string) {
    if (teamId == null) return;
    setSubmitting(true);
    const outcome = await loginWithPin(tournamentId, Number(teamId), value);
    setSubmitting(false);
    if (outcome === 'ok') {
      await navigate(TEAM_PAGE);
      return;
    }
    setResult(outcome);
    setPin('');
  }

  return (
    <PlayerLayout>
      <Anchor component={PreloadLink} href={PLAYER_HOME} size="sm">
        <IconArrowLeft size={14} /> {t('player_back_to_series')}
      </Anchor>

      {isLoading && <Loader mx="auto" />}
      {!isLoading && tournament == null && (
        <Alert color="orange" icon={<IconAlertCircle size={18} />}>
          {t('player_series_not_found')}
        </Alert>
      )}
      {tournament != null && (
        <Stack gap="md">
          <Title order={3}>{tournament.name}</Title>
          <Select
            size="lg"
            searchable
            label={t('player_team_label')}
            placeholder={t('player_team_placeholder')}
            nothingFoundMessage={t('player_team_not_found')}
            maxDropdownHeight={320}
            data={(teams.data?.data ?? []).map((team) => ({
              value: String(team.team_id),
              // The short name is part of the label so that the search finds it too.
              label:
                team.short_name != null && team.short_name !== ''
                  ? `${team.team_name} (${team.short_name})`
                  : team.team_name,
            }))}
            value={teamId}
            onChange={(value) => {
              setTeamId(value);
              setPin('');
              setResult(null);
            }}
          />
          <Text fw={500}>{t('player_pin_title')}</Text>
          <Center>
            <PinInput
              classNames={{ root: classes.pin }}
              gap={8}
              length={6}
              size="lg"
              type="number"
              oneTimeCode
              aria-label={t('player_pin_title')}
              value={pin}
              disabled={submitting || teamId == null}
              error={result != null}
              onChange={(value) => {
                setPin(value);
                // Clearing the field after a wrong PIN also calls onChange; keep the error then.
                if (value.length > 0) setResult(null);
              }}
              onComplete={submit}
            />
          </Center>
          {submitting && <Loader mx="auto" size="sm" />}
          {result != null && result !== 'ok' && (
            <Alert color="red" icon={<IconAlertCircle size={18} />}>
              {t(ERROR_KEYS[result])}
            </Alert>
          )}
          <Text size="sm" c="dimmed">
            {t('player_pin_help')}
          </Text>
        </Stack>
      )}
    </PlayerLayout>
  );
}
