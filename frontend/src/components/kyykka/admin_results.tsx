import {
  Alert,
  Anchor,
  Badge,
  Button,
  Divider,
  Paper,
  SimpleGrid,
  Group,
  Modal,
  SegmentedControl,
  Stack,
  Table,
  Text,
  Title,
} from '@mantine/core';
import { IconAlertCircle, IconPhone } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { ResultEditor, useResultEditor } from '@components/kyykka/result_editor';
import {
  AdminMatch,
  TeamContact,
  adminSetResult,
  getKyykkaAdminMatches,
  getKyykkaAudit,
} from '@services/kyykka';
import { ROUND_START_POINTS, totals } from '@services/kyykka_results';
import { ResultState, formatMatchTime } from '@services/kyykka_team';
import { MatchHistory } from '@components/kyykka/audit_log';

type Filter = 'all' | ResultState;

const STATE_COLORS: Record<ResultState, string> = {
  scheduled: 'gray',
  awaiting_confirmation: 'blue',
  disputed: 'orange',
  final: 'green',
};

// The state of one match (singular); the filter tabs use the plural texts.
const STATE_KEYS: Record<ResultState, string> = {
  scheduled: 'admin_results_badge_scheduled',
  awaiting_confirmation: 'admin_results_badge_awaiting',
  disputed: 'admin_results_badge_disputed',
  final: 'admin_results_badge_final',
};

/** Captain and phone number of one team; the number is a link, so a phone can call it. */
function ContactCard({ team, contact }: { team: string; contact: TeamContact | null }) {
  const { t } = useTranslation();
  return (
    <Paper withBorder radius="md" p="sm">
      <Text fw={600}>{team}</Text>
      <Text size="sm">
        {contact?.captain_name ?? (
          <Text span c="dimmed">
            {t('admin_results_no_captain')}
          </Text>
        )}
      </Text>
      {contact?.phone != null ? (
        <Anchor href={`tel:${contact.phone.replace(/[^0-9+]/g, '')}`} size="sm">
          <Group gap={4}>
            <IconPhone size={14} />
            {contact.phone}
          </Group>
        </Anchor>
      ) : (
        <Text size="sm" c="dimmed">
          {t('admin_results_no_phone')}
        </Text>
      )}
    </Paper>
  );
}

/** The admin sets or overrides the final result; a dispute is resolved this way (spec 5). */
function SetResultModal({
  tournamentId,
  match,
  onClose,
}: {
  tournamentId: number;
  match: AdminMatch;
  onClose: (saved: boolean) => void;
}) {
  const { t } = useTranslation();
  const names = { home: match.home_team_name ?? '?', away: match.away_team_name ?? '?' };
  const editor = useResultEditor(match.result, match.kind);
  const swrHistory = getKyykkaAudit(tournamentId, match.match_id);
  const [showErrors, setShowErrors] = useState(false);
  const [saving, setSaving] = useState(false);

  async function save() {
    setShowErrors(true);
    if (!editor.decided || editor.result == null) return;
    setSaving(true);
    const response = await adminSetResult(tournamentId, match.match_id, editor.result);
    setSaving(false);
    if (response != null) onClose(true);
  }

  return (
    <Modal opened onClose={() => onClose(false)} size="lg" title={`${names.home} – ${names.away}`}>
      <Stack gap="md">
        <SimpleGrid cols={2} spacing="sm">
          <ContactCard team={names.home} contact={match.home_contact} />
          <ContactCard team={names.away} contact={match.away_contact} />
        </SimpleGrid>
        {match.result_state === 'disputed' && (
          <Alert
            color="orange"
            icon={<IconAlertCircle size={18} />}
            title={t('admin_results_dispute_reason')}
          >
            {match.dispute_comment}
          </Alert>
        )}
        {match.result_state === 'awaiting_confirmation' && (
          <Alert color="blue">{t('admin_results_awaiting_note')}</Alert>
        )}
        <ResultEditor
          editor={editor}
          kind={match.kind}
          names={names}
          showErrors={showErrors}
          size="md"
        />
        {editor.highRounds.length > 0 && (
          <Alert color="yellow">{t('result_check_high', { points: ROUND_START_POINTS })}</Alert>
        )}
        <Text size="sm" c="dimmed">
          {t('admin_results_final_note')}
        </Text>
        <Divider label={t('audit_match_history')} labelPosition="left" />
        <MatchHistory entries={swrHistory.data?.data ?? []} />
        <Group justify="flex-end">
          <Button variant="default" onClick={() => onClose(false)}>
            {t('cancel_button')}
          </Button>
          <Button color="green" loading={saving} onClick={save}>
            {t('admin_results_save_button')}
          </Button>
        </Group>
      </Stack>
    </Modal>
  );
}

/** Kyykkä results of a tournament for the admin, replacing Bracket's results page. */
export default function KyykkaAdminResults({ tournamentId }: { tournamentId: number }) {
  const { t } = useTranslation();
  const swrMatches = getKyykkaAdminMatches(tournamentId);
  const [filter, setFilter] = useState<Filter>('all');
  const [editing, setEditing] = useState<AdminMatch | null>(null);
  const matches = swrMatches.data?.data ?? [];
  const count = (state: ResultState) => matches.filter((m) => m.result_state === state).length;
  const shown = filter === 'all' ? matches : matches.filter((m) => m.result_state === filter);

  const filters: { value: Filter; label: string }[] = [
    { value: 'all', label: `${t('filter_all')} (${matches.length})` },
    { value: 'disputed', label: `${t('admin_results_state_disputed')} (${count('disputed')})` },
    {
      value: 'awaiting_confirmation',
      label: `${t('admin_results_state_awaiting')} (${count('awaiting_confirmation')})`,
    },
    { value: 'scheduled', label: `${t('admin_results_state_scheduled')} (${count('scheduled')})` },
    { value: 'final', label: `${t('admin_results_state_final')} (${count('final')})` },
  ];

  return (
    <Stack gap="md">
      <Title>{t('results_title')}</Title>
      {count('disputed') > 0 && (
        <Alert color="orange" icon={<IconAlertCircle size={18} />}>
          {t('admin_results_disputes_waiting', { count: count('disputed') })}
        </Alert>
      )}
      <SegmentedControl
        value={filter}
        onChange={(value) => setFilter(value as Filter)}
        data={filters}
      />
      {shown.length === 0 ? (
        <Text c="dimmed">{t('empty_list_description')}</Text>
      ) : (
        <Table striped highlightOnHover verticalSpacing="sm">
          <Table.Thead>
            <Table.Tr>
              <Table.Th>{t('admin_results_column_match')}</Table.Th>
              <Table.Th>{t('admin_results_column_time')}</Table.Th>
              <Table.Th>{t('admin_results_column_result')}</Table.Th>
              <Table.Th>{t('status')}</Table.Th>
              <Table.Th />
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {shown.map((match) => {
              const playable = match.home_team_name != null && match.away_team_name != null;
              const sum = match.result != null ? totals(match.result) : null;
              return (
                <Table.Tr key={match.match_id}>
                  <Table.Td>
                    <Text fw={600}>
                      {match.home_team_name ?? '?'} – {match.away_team_name ?? '?'}
                    </Text>
                    <Text size="sm" c="dimmed">
                      {match.stage_item_name}
                    </Text>
                  </Table.Td>
                  <Table.Td>
                    {match.start_time != null && match.court_name != null
                      ? `${formatMatchTime(match.start_time)} · ${match.court_name}`
                      : 'TBA'}
                  </Table.Td>
                  <Table.Td>
                    {sum != null ? (
                      <Text fw={600}>
                        {sum.home} – {sum.away}
                      </Text>
                    ) : (
                      '–'
                    )}
                  </Table.Td>
                  <Table.Td>
                    <Badge color={STATE_COLORS[match.result_state]} variant="light">
                      {t(STATE_KEYS[match.result_state])}
                    </Badge>
                    {match.result_state === 'disputed' && match.dispute_comment != null && (
                      <Text size="sm" mt={4} lineClamp={2}>
                        {match.dispute_comment}
                      </Text>
                    )}
                  </Table.Td>
                  <Table.Td ta="right">
                    <Button
                      size="xs"
                      variant={match.result_state === 'disputed' ? 'filled' : 'light'}
                      color={match.result_state === 'disputed' ? 'orange' : undefined}
                      disabled={!playable}
                      onClick={() => setEditing(match)}
                    >
                      {match.result_state === 'disputed'
                        ? t('admin_results_resolve_button')
                        : match.result == null
                          ? t('admin_results_set_button')
                          : t('admin_results_change_button')}
                    </Button>
                  </Table.Td>
                </Table.Tr>
              );
            })}
          </Table.Tbody>
        </Table>
      )}
      {editing != null && (
        <SetResultModal
          tournamentId={tournamentId}
          match={editing}
          onClose={async (saved) => {
            setEditing(null);
            if (saved) await swrMatches.mutate();
          }}
        />
      )}
    </Stack>
  );
}
