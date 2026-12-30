import {
  Accordion,
  Alert,
  Badge,
  Box,
  Button,
  Card,
  Group,
  Loader,
  Stack,
  Text,
  Title,
} from '@mantine/core';
import { IconChevronRight, IconClock, IconLogout, IconMapPin } from '@tabler/icons-react';
import { useEffect } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';

import {
  TeamMatch,
  TeamSession,
  clearTeamSession,
  formatMatchTime,
  getTeamSession,
  getTeamStandings,
  getTeamView,
} from '@services/kyykka_team';
import { PinSettings } from '@components/kyykka/pin_settings';
import { StandingsTable } from '@components/kyykka/standings_table';
import PreloadLink from '@components/utils/link';
import { PLAYER_HOME, boardPath, teamMatchPath } from '@services/routes';
import PlayerLayout from './player_layout';
import { outcome, totals } from '@services/kyykka_results';

/** What the team should do next with the result, with a big button when it is their turn. */
function MatchResultStatus({ match }: { match: TeamMatch }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const open = () => navigate(teamMatchPath(match.match_id));
  const state = match.result_state;

  if (match.result != null && (state === 'final' || state === 'disputed')) {
    // The team's own points first, so the card reads the same for home and away.
    const sum = totals(match.result);
    const own = match.is_home ? sum.home : sum.away;
    const theirs = match.is_home ? sum.away : sum.home;
    const winner = outcome(match.result, match.kind);
    const won = winner === (match.is_home ? 'home' : 'away');
    const badge =
      state === 'disputed'
        ? { color: 'orange', label: t('result_badge_disputed') }
        : winner === 'draw'
          ? { color: 'gray', label: t('result_badge_draw') }
          : won
            ? { color: 'green', label: t('result_badge_win') }
            : { color: 'red', label: t('result_badge_loss') };
    return (
      <Group justify="space-between" mt="sm" onClick={open} style={{ cursor: 'pointer' }}>
        <Text fw={700} fz="lg">
          {own} – {theirs}
        </Text>
        <Badge color={badge.color} variant="filled" size="lg">
          {badge.label}
        </Badge>
      </Group>
    );
  }
  if (match.opponent_name == null) return null;
  if (match.is_home && state === 'scheduled') {
    return (
      <Button mt="sm" size="lg" fullWidth onClick={open}>
        {t('result_enter_button')}
      </Button>
    );
  }
  if (!match.is_home && state === 'awaiting_confirmation') {
    return (
      <Button mt="sm" size="lg" fullWidth color="orange" onClick={open}>
        {t('result_check_and_confirm_button')}
      </Button>
    );
  }
  return (
    <Group justify="space-between" mt="sm" onClick={open} style={{ cursor: 'pointer' }}>
      <Text c="dimmed" size="sm">
        {state === 'awaiting_confirmation' ? t('result_waiting_away') : t('result_waiting_home')}
      </Text>
      <IconChevronRight size={18} />
    </Group>
  );
}

function MatchCard({ match }: { match: TeamMatch }) {
  const { t } = useTranslation();
  const scheduled = match.start_time != null && match.court_name != null;
  return (
    <Card withBorder radius="md" padding="md">
      <Group justify="space-between" align="flex-start" wrap="nowrap">
        <Box style={{ flex: 1, minWidth: 0 }}>
          <Text fw={700} size="lg">
            {match.opponent_name != null
              ? t('player_match_vs', { opponent: match.opponent_name })
              : t('player_opponent_unknown')}
          </Text>
          {match.opponent_full_name != null && (
            <Text size="sm" c="dimmed" style={{ overflowWrap: 'anywhere' }}>
              {match.opponent_full_name}
            </Text>
          )}
        </Box>
        <Badge variant="light" color={match.is_home ? 'blue' : 'gray'} style={{ flexShrink: 0 }}>
          {match.is_home ? t('player_home_team') : t('player_away_team')}
        </Badge>
      </Group>
      {scheduled ? (
        <Stack gap={2} mt="xs">
          <Group gap={6}>
            <IconClock size={16} />
            <Text>{formatMatchTime(match.start_time!)}</Text>
          </Group>
          <Group gap={6}>
            <IconMapPin size={16} />
            <Text>{match.court_name}</Text>
          </Group>
        </Stack>
      ) : (
        <Text mt="xs" c="dimmed">
          {t('player_tba')}
        </Text>
      )}
      <Text size="sm" c="dimmed" mt="xs">
        {match.stage_item_name}
      </Text>
      <MatchResultStatus match={match} />
    </Card>
  );
}

/** The own group first, the other groups of the series behind an accordion. */
function TeamStandings({ session }: { session: TeamSession }) {
  const { t } = useTranslation();
  const { data } = getTeamStandings();
  const standings = data?.data;
  if (standings == null || standings.groups.length === 0) return null;
  const ownGroup = standings.groups.find((group) =>
    group.rows.some((row) => row.team_id === standings.team_id),
  );
  const others = standings.groups.filter((group) => group !== ownGroup);

  return (
    <>
      <Group justify="space-between" mt="md">
        <Title order={4}>{t('standings_player_title')}</Title>
        <Button
          component={PreloadLink}
          href={boardPath(session.tournament_id)}
          variant="light"
          size="sm"
        >
          {t('board_open')}
        </Button>
      </Group>
      {ownGroup != null && (
        <Card withBorder radius="md" padding="sm">
          <StandingsTable group={ownGroup} ownTeamId={standings.team_id} />
        </Card>
      )}
      {others.length > 0 && (
        <Accordion variant="contained" radius="md">
          <Accordion.Item value="others">
            <Accordion.Control>
              {t('standings_other_groups', { count: others.length })}
            </Accordion.Control>
            <Accordion.Panel>
              <Stack gap="lg">
                {others.map((group) => (
                  <div key={group.stage_item_id}>
                    <StandingsTable group={group} />
                  </div>
                ))}
              </Stack>
            </Accordion.Panel>
          </Accordion.Item>
        </Accordion>
      )}
    </>
  );
}

/** The team's own view: its matches with time and field or TBA (spec section 10). */
export default function TeamPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const session = getTeamSession();
  const { data, error, isLoading, mutate } = getTeamView();
  const sessionEnded = session == null || error?.response?.status === 401;

  useEffect(() => {
    if (sessionEnded) clearTeamSession();
  }, [sessionEnded]);

  function logout() {
    clearTeamSession();
    navigate(PLAYER_HOME);
  }

  if (sessionEnded) {
    return (
      <PlayerLayout>
        <Alert color="orange">{t('player_session_ended')}</Alert>
        <Button size="lg" onClick={() => navigate(PLAYER_HOME)}>
          {t('player_back_to_series')}
        </Button>
      </PlayerLayout>
    );
  }

  const view = data?.data;
  return (
    <PlayerLayout>
      <Group justify="space-between" align="flex-start" wrap="nowrap">
        <Stack gap={0}>
          <Title order={3}>{view?.team_name ?? session.team_name}</Title>
          <Text c="dimmed">{view?.tournament_name ?? session.tournament_name}</Text>
        </Stack>
        <Button
          variant="subtle"
          color="gray"
          leftSection={<IconLogout size={18} />}
          onClick={logout}
        >
          {t('player_logout')}
        </Button>
      </Group>

      {view != null && <PinSettings suggest={view.suggest_pin_change} onSaved={() => mutate()} />}

      <Title order={4}>{t('player_my_matches')}</Title>
      {isLoading && <Loader mx="auto" />}
      {error != null && error.response?.status !== 401 && (
        <Alert color="red">{t('internal_server_error')}</Alert>
      )}
      {view != null && view.matches.length === 0 && (
        <Text c="dimmed">{t('player_no_matches')}</Text>
      )}
      <Stack gap="sm">
        {view?.matches.map((match) => (
          <MatchCard key={match.match_id} match={match} />
        ))}
      </Stack>
      <TeamStandings session={session} />
    </PlayerLayout>
  );
}
