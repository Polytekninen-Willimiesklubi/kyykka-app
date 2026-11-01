import { Alert, Anchor, Center, Loader, PinInput, Stack, Text, Title } from '@mantine/core';
import { IconAlertCircle, IconArrowLeft } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate, useParams } from 'react-router';

import PreloadLink from '@components/utils/link';
import { TeamLoginResult, getRunningTournaments, loginWithPin } from '@services/kyykka_team';
import { PLAYER_HOME, TEAM_PAGE } from '@services/routes';
import PlayerLayout from './player_layout';
import classes from './series_login.module.css';

const ERROR_KEYS: Record<Exclude<TeamLoginResult, 'ok'>, string> = {
  wrong_pin: 'player_pin_wrong',
  too_many_attempts: 'player_pin_too_many',
  error: 'internal_server_error',
};

/** PIN entry for one series. The PIN identifies the team (spec section 1.2). */
export default function SeriesLoginPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const tournamentId = Number(useParams().tournament_id);
  const { data, isLoading } = getRunningTournaments();
  const tournament = data?.data.find((item) => item.id === tournamentId);
  const [pin, setPin] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<TeamLoginResult | null>(null);

  async function submit(value: string) {
    setSubmitting(true);
    const outcome = await loginWithPin(tournamentId, value);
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
          <Text fw={500}>{t('player_pin_title')}</Text>
          <Center>
            <PinInput
              classNames={{ root: classes.pin }}
              gap={8}
              length={6}
              size="lg"
              type="number"
              oneTimeCode
              autoFocus
              aria-label={t('player_pin_title')}
              value={pin}
              disabled={submitting}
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
