import { Card, Group, SegmentedControl, Stack, Text, TextInput } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  ROUND_START_POINTS,
  Outcome,
  baseTied,
  extraRoundsNeeded,
  outcome,
  parseScore,
  totals,
} from '@services/kyykka_results';
import { KyykkaResult, MatchKind } from '@services/kyykka_team';

interface EditorValues {
  home_r1: string;
  home_r2: string;
  away_r1: string;
  away_r2: string;
  tiebreakWinner: 'home' | 'away' | null;
  extra: { home: string; away: string }[];
}

function initialValues(result: KyykkaResult | null): EditorValues {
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

export interface ResultEditorState {
  values: EditorValues;
  update: (change: Partial<EditorValues>) => void;
  /** The result to send, or null while the round scores are incomplete. */
  result: KyykkaResult | null;
  winner: Outcome | null;
  /** Complete and unambiguous for this kind of match (spec sections 3.1 and 3.5). */
  decided: boolean;
  baseComplete: boolean;
  tied: boolean;
  extraRows: number;
  /** Round values over the 80 starting points: allowed, but asked to confirm (spec 3.3). */
  highRounds: number[];
}

/** State and rules of the result entry, shared by the player and the admin views. */
export function useResultEditor(
  initial: KyykkaResult | null,
  kind: MatchKind,
  onChange?: () => void,
): ResultEditorState {
  const [values, setValues] = useState<EditorValues>(initialValues(initial));

  function update(change: Partial<EditorValues>) {
    setValues((current) => ({ ...current, ...change }));
    onChange?.();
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

  const completeExtra: { home_points: number; away_points: number }[] = [];
  for (const row of values.extra) {
    const home = parseScore(row.home);
    const away = parseScore(row.away);
    if (home == null || away == null) break;
    completeExtra.push({ home_points: home, away_points: away });
  }
  const extraRows =
    kind === 'final' && baseResult != null && tied
      ? extraRoundsNeeded(baseResult, completeExtra)
      : 0;

  const result: KyykkaResult | null =
    baseResult == null
      ? null
      : {
          ...baseResult,
          ...(kind === 'playoff' && tied && values.tiebreakWinner != null
            ? {
                tiebreak_home: values.tiebreakWinner === 'home' ? 1 : 0,
                tiebreak_away: values.tiebreakWinner === 'away' ? 1 : 0,
              }
            : {}),
          extra_rounds: completeExtra.slice(0, extraRows),
        };
  const winner = result != null ? outcome(result, kind) : null;
  const highRounds = result
    ? [
        result.home_r1,
        result.home_r2,
        result.away_r1,
        result.away_r2,
        ...(result.extra_rounds ?? []).flatMap((r) => [r.home_points, r.away_points]),
      ].filter((v) => v > ROUND_START_POINTS)
    : [];

  return {
    values,
    update,
    result,
    winner,
    decided: result != null && winner != null,
    baseComplete,
    tied,
    extraRows,
    highRounds,
  };
}

function ScoreInput({
  label,
  value,
  error,
  size,
  onChange,
}: {
  label: string;
  value: string;
  error: boolean;
  size: 'md' | 'lg';
  onChange: (value: string) => void;
}) {
  return (
    <TextInput
      // type="number" without a forced input mode keeps the minus sign on phone keyboards.
      type="number"
      step={1}
      size={size}
      aria-label={label}
      value={value}
      error={error}
      styles={{ input: { textAlign: 'center', fontSize: size === 'lg' ? '1.4rem' : undefined } }}
      onChange={(event) => onChange(event.currentTarget.value)}
    />
  );
}

/** Round scores as a table: a row per round, home and away as columns (spec section 3.2). */
export function ResultEditor({
  editor,
  kind,
  names,
  showErrors,
  size = 'lg',
}: {
  editor: ResultEditorState;
  kind: MatchKind;
  names: { home: string; away: string };
  showErrors: boolean;
  size?: 'md' | 'lg';
}) {
  const { t } = useTranslation();
  const { values, update, result, winner, tied, extraRows, baseComplete } = editor;
  const baseRows: { round: number; home: keyof EditorValues; away: keyof EditorValues }[] = [
    { round: 1, home: 'home_r1', away: 'away_r1' },
    { round: 2, home: 'home_r2', away: 'away_r2' },
  ];

  return (
    <Stack gap="md">
      <Group grow wrap="nowrap" gap="xs">
        <Text />
        <Text fw={700} ta="center" lineClamp={2}>
          {names.home}
        </Text>
        <Text fw={700} ta="center" lineClamp={2}>
          {names.away}
        </Text>
      </Group>
      {baseRows.map((row) => {
        const label = t('result_round', { round: row.round });
        return (
          <Group grow wrap="nowrap" gap="xs" key={label}>
            <Text fw={500}>{label}</Text>
            <ScoreInput
              label={`${label} ${names.home}`}
              size={size}
              value={values[row.home] as string}
              error={showErrors && parseScore(values[row.home] as string) == null}
              onChange={(v) => update({ [row.home]: v })}
            />
            <ScoreInput
              label={`${label} ${names.away}`}
              size={size}
              value={values[row.away] as string}
              error={showErrors && parseScore(values[row.away] as string) == null}
              onChange={(v) => update({ [row.away]: v })}
            />
          </Group>
        );
      })}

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
              size={size}
              value={row.home}
              error={showErrors && parseScore(row.home) == null}
              onChange={(v) => setRow({ home: v })}
            />
            <ScoreInput
              label={`${label} ${names.away}`}
              size={size}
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

      {kind === 'playoff' && tied && (
        <Stack gap={4}>
          <Text fw={500}>{t('result_tiebreak_question')}</Text>
          <SegmentedControl
            size={size}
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
    </Stack>
  );
}
