import { Badge, Table, Text, Timeline } from '@mantine/core';
import dayjs from 'dayjs';
import timezone from 'dayjs/plugin/timezone';
import utc from 'dayjs/plugin/utc';
import { useTranslation } from 'react-i18next';

import { Translator } from '@components/utils/types';
import { AuditEntry } from '@services/kyykka';
import { totals } from '@services/kyykka_results';
import { KyykkaResult } from '@services/kyykka_team';

dayjs.extend(utc);
dayjs.extend(timezone);

const KNOWN_ACTIONS = [
  'result_submitted',
  'result_corrected',
  'result_confirmed',
  'result_disputed',
  'result_set_by_admin',
  'result_discarded_by_stage_change',
  'status_changed',
  'pins_generated',
  'pin_regenerated',
  'team_pin_changed',
  'tournament_created',
  'stage_reverted',
  'team_profile_updated',
  'registration_format_changed',
  'teams_imported',
  'standing_decided',
  'groups_drawn',
  'group_teams_swapped',
  'match_moved',
  'timetable_shifted',
  'breaks_changed',
];

const PROFILE_FIELD_LABELS: Record<string, string> = {
  short_name: 'team_short_name_label',
  captain_name: 'team_captain_label',
  phone: 'team_phone_label',
};

export function formatAuditTime(value: string) {
  return dayjs(value).tz('Europe/Helsinki').format('D.M. HH.mm.ss');
}

export function actionLabel(t: Translator, action: string) {
  return KNOWN_ACTIONS.includes(action) ? t(`audit_action_${action}`) : action;
}

export function actorLabel(t: Translator, entry: AuditEntry) {
  return entry.actor_type === 'admin' ? t('audit_actor_admin') : (entry.actor_name ?? '?');
}

function formatResult(t: Translator, result: KyykkaResult) {
  const extra = result.extra_rounds ?? [];
  const home = [result.home_r1, result.home_r2, ...extra.map((r) => r.home_points)].join(' / ');
  const away = [result.away_r1, result.away_r2, ...extra.map((r) => r.away_points)].join(' / ');
  const sum = totals(result);
  const tiebreak =
    result.tiebreak_home != null
      ? `, ${t('result_tiebreak')} ${result.tiebreak_home}–${result.tiebreak_away}`
      : '';
  return `${home} – ${away} (${sum.home}–${sum.away}${tiebreak})`;
}

/** A short human-readable summary of what changed. */
export function auditDetail(t: Translator, entry: AuditEntry): string {
  const after = entry.after ?? {};
  const before = entry.before ?? {};
  switch (entry.action) {
    case 'result_submitted':
    case 'result_corrected':
    case 'result_set_by_admin':
      return after.result != null ? formatResult(t, after.result) : '';
    case 'result_confirmed':
      return after.result != null ? formatResult(t, after.result) : '';
    case 'result_disputed':
      return after.dispute_comment ?? '';
    case 'result_discarded_by_stage_change':
      return before.result != null ? formatResult(t, before.result) : '';
    case 'status_changed':
      return `${t(`status_${before.status}`)} → ${t(`status_${after.status}`)}`;
    case 'pins_generated':
    case 'teams_imported':
      return (after.team_names ?? []).join(', ');
    case 'pin_regenerated':
    case 'team_pin_changed':
      return after.team_name ?? '';
    case 'tournament_created':
      return after.name ?? '';
    case 'stage_reverted':
      return before.stage_name ?? '';
    case 'team_profile_updated':
      return `${after.team_name ?? ''}: ${(after.fields ?? [])
        .map((field: string) => t(PROFILE_FIELD_LABELS[field] ?? field))
        .join(', ')}`;
    case 'standing_decided':
      return `${after.group_name ?? ''}: ${(after.team_names ?? []).join(', ')}`;
    case 'registration_format_changed':
      return `${t(`registration_format_${before.registration_format}`)} → ${t(
        `registration_format_${after.registration_format}`,
      )}`;
    default:
      return '';
  }
}

/** One match's history, oldest first: the original submission, corrections, dispute and resolution. */
export function MatchHistory({ entries }: { entries: AuditEntry[] }) {
  const { t } = useTranslation();
  if (entries.length === 0) return <Text c="dimmed">{t('audit_no_entries')}</Text>;
  const oldestFirst = [...entries].reverse();
  return (
    <Timeline bulletSize={14} lineWidth={2}>
      {oldestFirst.map((entry) => (
        <Timeline.Item
          key={entry.id}
          title={`${actionLabel(t, entry.action)} · ${actorLabel(t, entry)}`}
        >
          <Text size="sm">{auditDetail(t, entry)}</Text>
          <Text size="xs" c="dimmed">
            {formatAuditTime(entry.created)}
          </Text>
        </Timeline.Item>
      ))}
    </Timeline>
  );
}

/** The whole tournament log as a table, newest first. */
export function AuditTable({ entries }: { entries: AuditEntry[] }) {
  const { t } = useTranslation();
  if (entries.length === 0) return <Text c="dimmed">{t('audit_no_entries')}</Text>;
  return (
    <Table striped verticalSpacing="xs">
      <Table.Thead>
        <Table.Tr>
          <Table.Th>{t('audit_column_time')}</Table.Th>
          <Table.Th>{t('audit_column_actor')}</Table.Th>
          <Table.Th>{t('audit_column_action')}</Table.Th>
          <Table.Th>{t('admin_results_column_match')}</Table.Th>
          <Table.Th>{t('audit_column_detail')}</Table.Th>
        </Table.Tr>
      </Table.Thead>
      <Table.Tbody>
        {entries.map((entry) => (
          <Table.Tr key={entry.id}>
            <Table.Td style={{ whiteSpace: 'nowrap' }}>{formatAuditTime(entry.created)}</Table.Td>
            <Table.Td>
              <Badge variant="light" color={entry.actor_type === 'admin' ? 'grape' : 'blue'}>
                {actorLabel(t, entry)}
              </Badge>
            </Table.Td>
            <Table.Td>{actionLabel(t, entry.action)}</Table.Td>
            <Table.Td>{entry.match_label ?? '–'}</Table.Td>
            <Table.Td>{auditDetail(t, entry)}</Table.Td>
          </Table.Tr>
        ))}
      </Table.Tbody>
    </Table>
  );
}
