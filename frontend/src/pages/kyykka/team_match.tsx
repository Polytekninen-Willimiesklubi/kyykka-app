import {
  Alert,
  Anchor,
  Button,
  Card,
  Group,
  Loader,
  Modal,
  SegmentedControl,
  Stack,
  Table,
  Text,
  TextInput,
  Textarea,
  Title,
} from '@mantine/core';
import { showNotification } from '@mantine/notifications';
import { IconAlertCircle, IconArrowLeft, IconCheck } from '@tabler/icons-react';
import { useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Navigate, useParams } from 'react-router';

import PreloadLink from '@components/utils/link';
import {
  ROUND_START_POINTS,
  baseTied,
  extraRoundsNeeded,
  outcome,
  parseScore,
  totals,
} from '@services/kyykka_results';
import {
  KyykkaResult,
  ResultActionOutcome,
  TeamMatch,
  confirmResult,
  disputeResult,
  formatMatchTime,
  getTeamSession,
  getTeamView,
  newIdempotencyKey,
  submitResult,
} from '@services/kyykka_team';
import { TEAM_PAGE } from '@services/routes';
import PlayerLayout from './player_layout';

type FailureReason = Extract<ResultActionOutcome, { ok: false }>['reason'];

const FAILURE_KEYS: Record<FailureReason, string> = {
  network: 'result_failed_network',
  changed: 'result_failed_changed',
  locked: 'result_failed_locked',
  invalid: 'result_failed_invalid',
  rate_limited: 'player_pin_too_many',
  error: 'internal_server_error',
};

function teamNames(match: TeamMatch, myTeam: string) {
  const opponent = match.opponent_name ?? '?';
  return match.is_home ? { home: myTeam, away: opponent } : { home: opponent, away: myTeam };
}

/** The result as a table: a row per round, home and away side by side (spec section 3.2). */
function ResultTable({
  result,
  kind,
  names,
}: {
  result: KyykkaResult;
  kind: TeamMatch['kind'];
  names: { home: string; away: string };
}) {
  const { t } = useTranslation();
  const sum = totals(result);
  const winner = outcome(result, kind);
  const rows: [string, number | string, number | string][] = [
    [t('result_round', { round: 1 }), result.home_r1, result.away_r1],
    [t('result_round', { round: 2 }), result.home_r2, result.away_r2],
    ...(result.extra_rounds ?? []).map((r, i): [string, number, number] => [
      t('result_round', { round: i + 3 }),
      r.home_points,
      r.away_points,
    ]),
  ];
  return (
    <Table withTableBorder fz="lg" verticalSpacing="sm">
      <Table.Thead>
        <Table.Tr>
          <Table.Th />
          <Table.Th ta="center">{names.home}</Table.Th>
          <Table.Th ta="center">{names.away}</Table.Th>
        </Table.Tr>
      </Table.Thead>
      <Table.Tbody>
        {rows.map(([label, home, away]) => (
          <Table.Tr key={label}>
            <Table.Td>{label}</Table.Td>
            <Table.Td ta="center">{home}</Table.Td>
            <Table.Td ta="center">{away}</Table.Td>
          </Table.Tr>
        ))}
        {result.tiebreak_home != null && (
          <Table.Tr>
            <Table.Td>{t('result_tiebreak')}</Table.Td>
            <Table.Td ta="center">{result.tiebreak_home}</Table.Td>
            <Table.Td ta="center">{result.tiebreak_away}</Table.Td>
          </Table.Tr>
        )}
        <Table.Tr fw={700}>
          <Table.Td>{t('result_total')}</Table.Td>
          <Table.Td ta="center">{sum.home}</Table.Td>
          <Table.Td ta="center">{sum.away}</Table.Td>
        </Table.Tr>
      </Table.Tbody>
      {winner != null && (
        // Full contrast: the screen is read outdoors in sunlight.
        <Table.Caption fz="lg" fw={700} c="var(--mantine-color-text)">
          {winner === 'draw' ? t('result_draw') : t('result_winner', { team: names[winner] })}
        </Table.Caption>
      )}
    </Table>
  );
}

interface FormValues {
  home_r1: string;
  home_r2: string;
  away_r1: string;
  away_r2: string;
  tiebreakWinner: 'home' | 'away' | null;
  extra: { home: string; away: string }[];
}

function initialValues(result: KyykkaResult | null): FormValues {
  if (result == null) {
    return { home_r1: '', home_r2: '', away_r1: '', away_r2: '', tiebreakWinner: null, extra: [] };
  }
  return {
    home_r1: `${result.home_r1}`,
    home_r2: `${result.home_r2}`,
    away_r1: `${result.away_r1}`,
    away_r2: `${result.away_r2}`,
    tiebreakWinner:
      result.tiebreak_home == null ? null : result.tiebreak_home === 1 ? 'home' : 'away',
    extra: (result.extra_rounds ?? []).map((r) => ({
      home: `${r.home_points}`,
      away: `${r.away_points}`,
    })),
  };
}

function ScoreInput({
  label,
  value,
  error,
  onChange,
}: {
  label: string;
  value: string;
  error: boolean;
  onChange: (value: string) => void;
}) {
  return (
    <TextInput
      // type="number" without a forced input mode keeps the minus sign on phone keyboards.
      type="number"
      step={1}
      size="lg"
      aria-label={label}
      value={value}
      error={error}
      styles={{ input: { textAlign: 'center', fontSize: '1.4rem' } }}
      onChange={(event) => onChange(event.currentTarget.value)}
    />
  );
}

/** The home team enters or corrects the result. */
function ResultForm({
  match,
  names,
  onDone,
}: {
  match: TeamMatch;
  names: { home: string; away: string };
  onDone: () => void;
}) {
  const { t } = useTranslation();
  const [values, setValues] = useState<FormValues>(initialValues(match.result));
  const [showErrors, setShowErrors] = useState(false);
  const [sending, setSending] = useState(false);
  const [failure, setFailure] = useState<{ reason: FailureReason; detail?: string } | null>(null);
  const [confirmHigh, setConfirmHigh] = useState(false);
  // One key per set of numbers: a retry of the same numbers is stored only once.
  const idempotencyKey = useRef(newIdempotencyKey());

  function update(change: Partial<FormValues>) {
    setValues((current) => ({ ...current, ...change }));
    idempotencyKey.current = newIdempotencyKey();
    setFailure(null);
  }

  const base = {
    home_r1: parseScore(values.home_r1),
    home_r2: parseScore(values.home_r2),
    away_r1: parseScore(values.away_r1),
    away_r2: parseScore(values.away_r2),
  };
  const baseComplete = Object.values(base).every((v) => v != null);
  const baseResult = baseComplete ? (base as unknown as KyykkaResult) : null;
  const tied = baseResult != null && baseTied(baseResult);

  const parsedExtra = values.extra.map((r) => ({
    home_points: parseScore(r.home),
    away_points: parseScore(r.away),
  }));
  const completeExtra = [];
  for (const r of parsedExtra) {
    if (r.home_points == null || r.away_points == null) break;
    completeExtra.push({ home_points: r.home_points, away_points: r.away_points });
  }
  const extraRows =
    match.kind === 'final' && baseResult != null && tied
      ? extraRoundsNeeded(baseResult, completeExtra)
      : 0;

  const result: KyykkaResult | null =
    baseResult == null
      ? null
      : {
          ...baseResult,
          ...(match.kind === 'playoff' && tied && values.tiebreakWinner != null
            ? {
                tiebreak_home: values.tiebreakWinner === 'home' ? 1 : 0,
                tiebreak_away: values.tiebreakWinner === 'away' ? 1 : 0,
              }
            : {}),
          extra_rounds: completeExtra.slice(0, extraRows),
        };
  const winner = result != null ? outcome(result, match.kind) : null;
  const decided = result != null && winner != null;

  const highRounds = result
    ? [
        result.home_r1,
        result.home_r2,
        result.away_r1,
        result.away_r2,
        ...(result.extra_rounds ?? []).flatMap((r) => [r.home_points, r.away_points]),
      ].filter((v) => v > ROUND_START_POINTS)
    : [];

  async function send() {
    if (result == null) return;
    setConfirmHigh(false);
    setSending(true);
    const response = await submitResult(match.match_id, result, idempotencyKey.current);
    setSending(false);
    if (response.ok) {
      showNotification({ color: 'green', title: t('result_sent_title'), message: '' });
      onDone();
      return;
    }
    setFailure({ reason: response.reason, detail: response.detail });
  }

  function onSubmit() {
    setShowErrors(true);
    if (!decided) return;
    if (highRounds.length > 0) {
      setConfirmHigh(true);
      return;
    }
    send();
  }

  const rows: { label: string; home: keyof FormValues; away: keyof FormValues }[] = [
    { label: t('result_round', { round: 1 }), home: 'home_r1', away: 'away_r1' },
    { label: t('result_round', { round: 2 }), home: 'home_r2', away: 'away_r2' },
  ];

  return (
    <Stack gap="md">
      <Modal
        opened={confirmHigh}
        onClose={() => setConfirmHigh(false)}
        title={t('result_check_title')}
      >
        <Text>{t('result_check_high', { points: ROUND_START_POINTS })}</Text>
        <Group justify="flex-end" mt="lg">
          <Button variant="default" onClick={() => setConfirmHigh(false)}>
            {t('result_check_fix')}
          </Button>
          <Button onClick={send}>{t('result_check_send')}</Button>
        </Group>
      </Modal>

      <Group grow wrap="nowrap" gap="xs">
        <Text />
        <Text fw={700} ta="center" lineClamp={2}>
          {names.home}
        </Text>
        <Text fw={700} ta="center" lineClamp={2}>
          {names.away}
        </Text>
      </Group>
      {rows.map((row) => (
        <Group grow wrap="nowrap" gap="xs" key={row.label}>
          <Text fw={500}>{row.label}</Text>
          <ScoreInput
            label={`${row.label} ${names.home}`}
            value={values[row.home] as string}
            error={showErrors && parseScore(values[row.home] as string) == null}
            onChange={(v) => update({ [row.home]: v })}
          />
          <ScoreInput
            label={`${row.label} ${names.away}`}
            value={values[row.away] as string}
            error={showErrors && parseScore(values[row.away] as string) == null}
            onChange={(v) => update({ [row.away]: v })}
          />
        </Group>
      ))}

      {Array.from({ length: extraRows }, (_, i) => {
        const label = t('result_round', { round: i + 3 });
        const row = values.extra[i] ?? { home: '', away: '' };
        const setRow = (change: Partial<{ home: string; away: string }>) => {
          const extra = [...values.extra];
          extra[i] = { ...row, ...change };
          update({ extra });
        };
        return (
          <Group grow wrap="nowrap" gap="xs" key={label}>
            <Text fw={500}>{label}</Text>
            <ScoreInput
              label={`${label} ${names.home}`}
              value={row.home}
              error={showErrors && parseScore(row.home) == null}
              onChange={(v) => setRow({ home: v })}
            />
            <ScoreInput
              label={`${label} ${names.away}`}
              value={row.away}
              error={showErrors && parseScore(row.away) == null}
              onChange={(v) => setRow({ away: v })}
            />
          </Group>
        );
      })}
      {extraRows > 0 && (
        <Text size="sm" c="dimmed">
          {t('result_extra_round_help')}
        </Text>
      )}

      {match.kind === 'playoff' && tied && (
        <Stack gap={4}>
          <Text fw={500}>{t('result_tiebreak_question')}</Text>
          <SegmentedControl
            size="lg"
            fullWidth
            value={values.tiebreakWinner ?? ''}
            onChange={(v) => update({ tiebreakWinner: v as 'home' | 'away' })}
            data={[
              { value: 'home', label: names.home },
              { value: 'away', label: names.away },
            ]}
          />
          {showErrors && values.tiebreakWinner == null && (
            <Text c="red" size="sm">
              {t('result_tiebreak_required')}
            </Text>
          )}
        </Stack>
      )}

      {result != null && (
        <Card withBorder radius="md" padding="sm">
          <Group justify="space-between">
            <Text>{t('result_total')}</Text>
            <Text fw={700} fz="xl">
              {totals(result).home} – {totals(result).away}
            </Text>
          </Group>
          <Text fw={600} mt={4}>
            {winner == null
              ? t('result_not_decided')
              : winner === 'draw'
                ? t('result_draw')
                : t('result_winner', { team: names[winner] })}
          </Text>
        </Card>
      )}
      {showErrors && !baseComplete && (
        <Text c="red" size="sm">
          {t('result_fill_all')}
        </Text>
      )}

      {failure != null && (
        <Alert color="red" icon={<IconAlertCircle size={18} />}>
          {t(FAILURE_KEYS[failure.reason])}
        </Alert>
      )}
      <Button size="xl" fullWidth loading={sending} onClick={onSubmit}>
        {failure?.reason === 'network' ? t('result_retry_button') : t('result_send_button')}
      </Button>
    </Stack>
  );
}

/** The away team confirms the result or disputes it with a reason. */
function ConfirmPanel({ match, onDone }: { match: TeamMatch; onDone: () => void }) {
  const { t } = useTranslation();
  const [disputing, setDisputing] = useState(false);
  const [comment, setComment] = useState('');
  const [commentError, setCommentError] = useState(false);
  const [sending, setSending] = useState<'confirm' | 'dispute' | null>(null);
  const [failure, setFailure] = useState<FailureReason | null>(null);
  const commentRef = useRef<HTMLTextAreaElement>(null);

  async function run(action: 'confirm' | 'dispute') {
    if (action === 'dispute' && comment.trim() === '') {
      setCommentError(true);
      commentRef.current?.focus();
      return;
    }
    setSending(action);
    const response =
      action === 'confirm'
        ? await confirmResult(match.match_id, match.result_version)
        : await disputeResult(match.match_id, match.result_version, comment.trim());
    setSending(null);
    if (response.ok) {
      showNotification({
        color: 'green',
        title: action === 'confirm' ? t('result_confirmed_title') : t('result_disputed_title'),
        message: '',
      });
      onDone();
      return;
    }
    setFailure(response.reason);
    if (response.reason === 'changed') onDone();
  }

  return (
    <Stack gap="md">
      {failure != null && (
        <Alert color="red" icon={<IconAlertCircle size={18} />}>
          {t(FAILURE_KEYS[failure])}
        </Alert>
      )}
      {!disputing ? (
        <>
          <Button
            size="xl"
            fullWidth
            color="green"
            leftSection={<IconCheck size={22} />}
            loading={sending === 'confirm'}
            onClick={() => run('confirm')}
          >
            {t('result_confirm_button')}
          </Button>
          <Button
            size="lg"
            fullWidth
            variant="outline"
            color="red"
            onClick={() => setDisputing(true)}
          >
            {t('result_dispute_button')}
          </Button>
        </>
      ) : (
        <>
          <Textarea
            ref={commentRef}
            size="lg"
            autosize
            minRows={3}
            maxLength={500}
            label={t('result_dispute_reason_label')}
            value={comment}
            error={commentError ? t('result_dispute_reason_required') : undefined}
            onChange={(event) => {
              setComment(event.currentTarget.value);
              if (event.currentTarget.value.trim() !== '') setCommentError(false);
            }}
          />
          <Button
            size="xl"
            fullWidth
            color="red"
            loading={sending === 'dispute'}
            onClick={() => run('dispute')}
          >
            {t('result_dispute_send_button')}
          </Button>
          <Button size="lg" fullWidth variant="subtle" onClick={() => setDisputing(false)}>
            {t('cancel_button')}
          </Button>
        </>
      )}
    </Stack>
  );
}

/** One match of the team: enter, confirm or view the result (spec sections 3 and 5). */
export default function TeamMatchPage() {
  const { t } = useTranslation();
  const matchId = Number(useParams().match_id);
  const session = getTeamSession();
  const swrView = getTeamView();
  const view = swrView.data?.data;
  const match = view?.matches.find((m) => m.match_id === matchId);
  const [editing, setEditing] = useState(false);

  if (session == null || swrView.error?.response?.status === 401) {
    return <Navigate to={TEAM_PAGE} replace />;
  }

  const back = (
    <Anchor component={PreloadLink} href={TEAM_PAGE} size="sm">
      <IconArrowLeft size={14} /> {t('result_back_to_matches')}
    </Anchor>
  );
  if (swrView.isLoading || view == null) {
    return (
      <PlayerLayout>
        {back}
        <Loader mx="auto" />
      </PlayerLayout>
    );
  }
  if (match == null) {
    return (
      <PlayerLayout>
        {back}
        <Alert color="orange">{t('result_match_not_found')}</Alert>
      </PlayerLayout>
    );
  }

  const names = teamNames(match, view.team_name);
  const refresh = async () => {
    setEditing(false);
    await swrView.mutate();
  };
  const homeCanEnter =
    match.is_home &&
    match.opponent_name != null &&
    (match.result_state === 'scheduled' || match.result_state === 'awaiting_confirmation');

  let content;
  if (homeCanEnter && (match.result_state === 'scheduled' || editing)) {
    content = <ResultForm match={match} names={names} onDone={refresh} />;
  } else if (match.result == null) {
    content = (
      <Text c="dimmed">
        {match.opponent_name == null ? t('player_opponent_unknown') : t('result_waiting_home')}
      </Text>
    );
  } else {
    content = (
      <Stack gap="md">
        <ResultTable result={match.result} kind={match.kind} names={names} />
        {match.result_state === 'awaiting_confirmation' && match.is_home && (
          <>
            <Alert color="blue">{t('result_waiting_away')}</Alert>
            <Button size="lg" variant="light" onClick={() => setEditing(true)}>
              {t('result_correct_button')}
            </Button>
          </>
        )}
        {match.result_state === 'awaiting_confirmation' && !match.is_home && (
          <>
            <Alert color="orange">{t('result_please_confirm')}</Alert>
            <ConfirmPanel match={match} onDone={refresh} />
          </>
        )}
        {match.result_state === 'disputed' && (
          <Alert color="orange" title={t('result_state_disputed')}>
            {match.dispute_comment}
          </Alert>
        )}
        {match.result_state === 'final' && <Alert color="green">{t('result_state_final')}</Alert>}
      </Stack>
    );
  }

  return (
    <PlayerLayout>
      {back}
      <Stack gap={2}>
        <Title order={3}>
          {names.home} – {names.away}
        </Title>
        <Text c="dimmed">
          {match.stage_item_name}
          {match.start_time != null && match.court_name != null
            ? ` · ${formatMatchTime(match.start_time)} · ${match.court_name}`
            : ''}
        </Text>
      </Stack>
      {content}
    </PlayerLayout>
  );
}
