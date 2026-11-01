import {
  Alert,
  Anchor,
  Box,
  Card,
  Group,
  Loader,
  SegmentedControl,
  SimpleGrid,
  Stack,
  Text,
  Title,
} from '@mantine/core';
import { useViewportSize } from '@mantine/hooks';
import dayjs from 'dayjs';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useParams, useSearchParams } from 'react-router';

import { StandingsTable } from '@components/kyykka/standings_table';
import { Translator } from '@components/utils/types';
import { BoardMatch, BoardSide, formatMatchTime, getPublicBoard } from '@services/kyykka_team';
import PlayerLayout from './player_layout';

type Tab = 'groups' | 'playoffs';
// Info screen mode (?naytto): pages change by themselves.
const PAGE_SECONDS = 15;

function sideLabel(t: Translator, side: BoardSide, matchNumbers: Map<number, number>) {
  if (side.team_name != null) return side.team_name;
  if (side.group_name != null) {
    return t('board_source_group', { group: side.group_name, position: side.group_position });
  }
  if (side.from_match_id != null) {
    return t('board_source_match', { number: matchNumbers.get(side.from_match_id) ?? '?' });
  }
  return 'TBA';
}

function when(t: Translator, match: BoardMatch) {
  return match.start_time != null
    ? `${formatMatchTime(match.start_time)} · ${match.court_name}`
    : t('player_tba');
}

/** A group match on one line: teams, and the final result or the time and field. */
function GroupMatchRow({ match }: { match: BoardMatch }) {
  const { t } = useTranslation();
  const final = match.home_points != null;
  return (
    <Group justify="space-between" wrap="nowrap" gap="xs">
      <Text size="sm" truncate>
        <Text span fw={match.winner === 'home' ? 700 : 400}>
          {match.home.team_name ?? 'TBA'}
        </Text>
        {' – '}
        <Text span fw={match.winner === 'away' ? 700 : 400}>
          {match.away.team_name ?? 'TBA'}
        </Text>
      </Text>
      {final ? (
        <Text size="sm" fw={700} style={{ whiteSpace: 'nowrap' }}>
          {match.home_points}–{match.away_points}
        </Text>
      ) : (
        <Text size="xs" c="dimmed" style={{ whiteSpace: 'nowrap' }}>
          {when(t, match)}
        </Text>
      )}
    </Group>
  );
}

function PlayoffSide({
  side,
  points,
  won,
  matchNumbers,
}: {
  side: BoardSide;
  points: number | null;
  won: boolean;
  matchNumbers: Map<number, number>;
}) {
  const { t } = useTranslation();
  const known = side.team_name != null;
  return (
    <Group justify="space-between" wrap="nowrap" gap="xs" opacity={side.projected ? 0.5 : 1}>
      <Text
        size="sm"
        truncate
        fw={won ? 700 : 400}
        fs={side.projected ? 'italic' : undefined}
        c={known ? undefined : 'dimmed'}
      >
        {sideLabel(t, side, matchNumbers)}
      </Text>
      {points != null && (
        <Text size="sm" fw={won ? 700 : 400}>
          {points}
        </Text>
      )}
    </Group>
  );
}

function roundTitle(t: Translator, matchCount: number) {
  if (matchCount === 1) return t('board_round_final');
  if (matchCount === 2) return t('board_round_semifinal');
  if (matchCount === 4) return t('board_round_quarterfinal');
  return t('board_round_of', { count: matchCount * 2 });
}

/** The playoff tree, rounds side by side; scrolls sideways on a phone. */
function PlayoffTree({ rounds }: { rounds: { matches: BoardMatch[] }[] }) {
  const { t } = useTranslation();
  const matchNumbers = new Map<number, number>();
  rounds.flatMap((round) => round.matches).forEach((m, i) => matchNumbers.set(m.match_id, i + 1));
  if (rounds.length === 0) return <Text c="dimmed">{t('board_no_playoffs')}</Text>;

  return (
    <Box style={{ overflowX: 'auto' }}>
      <Group align="stretch" wrap="nowrap" gap="md">
        {rounds.map((round) => (
          <Stack key={round.matches[0]?.match_id} gap="sm" justify="space-around" miw={220}>
            <Text fw={700} ta="center">
              {roundTitle(t, round.matches.length)}
            </Text>
            {round.matches.map((match) => (
              <Card key={match.match_id} withBorder radius="md" padding="xs">
                <Text size="xs" c="dimmed">
                  {t('board_match_number', { number: matchNumbers.get(match.match_id) })}
                </Text>
                <PlayoffSide
                  side={match.home}
                  points={match.home_points}
                  won={match.winner === 'home'}
                  matchNumbers={matchNumbers}
                />
                <PlayoffSide
                  side={match.away}
                  points={match.away_points}
                  won={match.winner === 'away'}
                  matchNumbers={matchNumbers}
                />
                <Text size="xs" c="dimmed" mt={4}>
                  {match.home_points == null
                    ? when(t, match)
                    : match.decided_by_tiebreak
                      ? t('board_decided_by_tiebreak')
                      : ''}
                </Text>
              </Card>
            ))}
          </Stack>
        ))}
      </Group>
      {rounds.some((round) => round.matches.some((m) => m.home.projected || m.away.projected)) && (
        <Text size="xs" c="dimmed" mt="sm">
          {t('board_projected_legend')}
        </Text>
      )}
    </Box>
  );
}

/**
 * Public results board (spec section 10): every group with its matches, and the playoff tree.
 * No login. With ?naytto it is an info screen: bigger text, and the pages change by themselves
 * (the tabs can still be clicked).
 */
export default function BoardPage() {
  const { t } = useTranslation();
  const tournamentId = Number(useParams().tournament_id);
  const display = useSearchParams()[0].has('naytto');
  const { data, error, isLoading } = getPublicBoard(tournamentId);
  const { width } = useViewportSize();
  const [tab, setTab] = useState<Tab>('groups');
  const [page, setPage] = useState(0);
  const [clicked, setClicked] = useState(0);
  const [updated, setUpdated] = useState(dayjs());

  useEffect(() => setUpdated(dayjs()), [data]);

  const board = data?.data;
  const groups = board?.groups ?? [];
  const perPage = display ? (width >= 1600 ? 4 : width >= 1100 ? 3 : 2) : groups.length;
  const pageCount = Math.max(1, Math.ceil(groups.length / perPage));

  // Info screen: every group page, then the playoffs, and again. A click restarts the timer.
  useEffect(() => {
    if (!display) return undefined;
    const timer = setInterval(() => {
      if (tab === 'groups' && page + 1 < pageCount) {
        setPage(page + 1);
      } else if (tab === 'groups') {
        setTab('playoffs');
      } else {
        setTab('groups');
        setPage(0);
      }
    }, PAGE_SECONDS * 1000);
    return () => clearInterval(timer);
  }, [display, tab, page, pageCount, clicked]);

  const shownGroups = groups.slice(page * perPage, page * perPage + perPage);

  return (
    <Box style={display ? { zoom: 1.3 } : undefined}>
      <PlayerLayout size={display ? '100%' : 1400}>
        {isLoading && <Loader mx="auto" />}
        {error != null && <Alert color="orange">{t('player_series_not_found')}</Alert>}
        {board != null && (
          <>
            <Group justify="space-between" align="flex-end">
              <Stack gap={0}>
                <Title order={3}>{board.tournament_name}</Title>
                <Text size="sm" c="dimmed">
                  {t('board_updated', { time: updated.format('HH.mm.ss') })}
                </Text>
              </Stack>
              <SegmentedControl
                value={tab}
                onChange={(value) => {
                  setTab(value as Tab);
                  setPage(0);
                  setClicked(clicked + 1);
                }}
                data={[
                  { value: 'groups', label: t('board_tab_groups') },
                  { value: 'playoffs', label: t('board_tab_playoffs') },
                ]}
              />
            </Group>

            {tab === 'groups' && (
              <>
                {display && pageCount > 1 && (
                  <Text size="sm" c="dimmed">
                    {t('board_page', { page: page + 1, count: pageCount })}
                  </Text>
                )}
                <SimpleGrid cols={display ? perPage : { base: 1, md: 2, xl: 3 }} spacing="md">
                  {shownGroups.map(({ standing, matches }) => (
                    <Card key={standing.stage_item_id} withBorder radius="md" padding="sm">
                      <StandingsTable group={standing} />
                      <Stack gap={4} mt="sm">
                        {matches.map((match) => (
                          <GroupMatchRow key={match.match_id} match={match} />
                        ))}
                      </Stack>
                    </Card>
                  ))}
                </SimpleGrid>
              </>
            )}
            {tab === 'playoffs' && <PlayoffTree rounds={board.playoff_rounds} />}

            {!display && (
              <Anchor href={`?naytto`} size="sm" c="dimmed" ta="center">
                {t('board_display_mode')}
              </Anchor>
            )}
          </>
        )}
      </PlayerLayout>
    </Box>
  );
}
