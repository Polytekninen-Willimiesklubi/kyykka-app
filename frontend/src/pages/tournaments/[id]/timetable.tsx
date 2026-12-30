import {
  Alert,
  Button,
  Card,
  Group,
  List,
  NumberInput,
  Select,
  SimpleGrid,
  Stack,
  Table,
  Text,
  Title,
} from '@mantine/core';
import { IconAlertCircle, IconLock } from '@tabler/icons-react';
import dayjs from 'dayjs';
import timezone from 'dayjs/plugin/timezone';
import utc from 'dayjs/plugin/utc';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { getTournamentIdFromRouter } from '@components/utils/util';
import TournamentLayout from '@pages/tournaments/_tournament_layout';
import {
  Breaks,
  Timetable,
  TimetableMatch,
  getTimetable,
  moveMatch,
  shiftTimes,
  swapMatches,
  updateBreaks,
} from '@services/kyykka_timetable';

dayjs.extend(utc);
dayjs.extend(timezone);

/** Empty time columns after the last match, so matches can be moved later. */
const EXTRA_SLOTS = 4;
/** Longer pauses than this (e.g. a night) are not filled with empty columns. */
const MAX_FILLED_GAP_MS = 4 * 60 * 60 * 1000;

function helsinki(time: number) {
  return dayjs(time).tz('Europe/Helsinki');
}

/** Every start time in use, plus regular slots between and after them. */
function timeColumns(matches: TimetableMatch[]): number[] {
  const starts = [
    ...new Set(matches.flatMap((m) => (m.start_time ? [Date.parse(m.start_time)] : []))),
  ].sort((a, b) => a - b);
  if (starts.length === 0) return [];
  const step = Math.min(...matches.map((m) => m.duration_minutes)) * 60 * 1000;
  const columns = new Set(starts);
  starts.forEach((start, i) => {
    const next = starts[i + 1];
    if (next == null || next - start > MAX_FILLED_GAP_MS) return;
    for (let time = start + step; time < next; time += step) columns.add(time);
  });
  for (let i = 1; i <= EXTRA_SLOTS; i += 1) columns.add(starts[starts.length - 1] + i * step);
  return [...columns].sort((a, b) => a - b);
}

function useMatchLabels() {
  const { t } = useTranslation();
  const side = (match: TimetableMatch, index: number) => {
    const { name, slot } = match.sides[index] ?? {};
    if (name != null) return name;
    if (slot == null) return t('timetable_winner');
    return match.round_size == null
      ? t('timetable_group_slot', { group: match.group_name, slot })
      : t('timetable_playoff_slot', { slot });
  };
  const stage = (match: TimetableMatch) => {
    if (match.round_size == null) return match.group_name;
    if (match.round_size === 1) return t('timetable_final');
    if (match.round_size === 2) return t('timetable_semifinal');
    if (match.round_size === 4) return t('timetable_quarterfinal');
    return t('timetable_round_of', { count: match.round_size * 2 });
  };
  return { teams: (match: TimetableMatch) => `${side(match, 0)} – ${side(match, 1)}`, stage };
}

function MatchButton({
  match,
  selected,
  warned,
  disabled,
  onClick,
}: {
  match: TimetableMatch;
  selected: boolean;
  warned: boolean;
  disabled: boolean;
  onClick: () => void;
}) {
  const labels = useMatchLabels();
  return (
    <Button
      fullWidth
      variant={selected ? 'filled' : warned ? 'light' : 'default'}
      color={warned && !selected ? 'red' : undefined}
      disabled={disabled}
      aria-pressed={selected}
      leftSection={match.played ? <IconLock size={12} /> : undefined}
      styles={{
        root: { height: 'auto', padding: '4px 8px' },
        label: { whiteSpace: 'normal', overflowWrap: 'anywhere', display: 'block' },
      }}
      onClick={onClick}
    >
      <Text size="xs" fw={600}>
        {labels.teams(match)}
      </Text>
      <Text size="xs" opacity={0.7}>
        {labels.stage(match)}
      </Text>
    </Button>
  );
}

function Warnings({ timetable }: { timetable: Timetable }) {
  const { t } = useTranslation();
  const labels = useMatchLabels();
  const byId = new Map(timetable.matches.map((m) => [m.id, m]));
  const courts = new Map(timetable.courts.map((c) => [c.id, c.name]));
  const describe = (id: number) => {
    const match = byId.get(id);
    if (match?.start_time == null) return '';
    return `${labels.teams(match)} (${courts.get(match.court_id ?? 0)}, ${helsinki(
      Date.parse(match.start_time),
    ).format('D.M. HH:mm')})`;
  };
  if (timetable.warnings.length === 0) return null;
  return (
    <Alert
      icon={<IconAlertCircle size={16} />}
      color="red"
      radius="md"
      title={t('timetable_warnings_title', { count: timetable.warnings.length })}
    >
      <List size="sm">
        {timetable.warnings.slice(0, 20).map((warning) => (
          <List.Item key={`${warning.type}-${warning.match_ids.join('-')}`}>
            {t(`timetable_warning_${warning.type}`, {
              matches: warning.match_ids.map(describe).join(' + '),
            })}
          </List.Item>
        ))}
      </List>
    </Alert>
  );
}

const SHIFT_MINUTES = [-15, -5, 5, 15];

function ShiftCard({
  columns,
  courts,
  busy,
  onShift,
}: {
  columns: number[];
  courts: Timetable['courts'];
  busy: boolean;
  onShift: (from: string, minutes: number, courtId: number | null) => void;
}) {
  const { t } = useTranslation();
  const [from, setFrom] = useState<string | null>(null);
  const [court, setCourt] = useState<string>('all');
  return (
    <Card withBorder radius="md">
      <Title order={4}>{t('timetable_shift_title')}</Title>
      <Text size="sm" c="dimmed">
        {t('timetable_shift_description')}
      </Text>
      <SimpleGrid cols={2} mt="sm">
        <Select
          label={t('timetable_shift_from')}
          data={columns.map((time) => ({
            value: new Date(time).toISOString(),
            label: helsinki(time).format('dd D.M. HH:mm'),
          }))}
          value={from}
          onChange={setFrom}
        />
        <Select
          label={t('timetable_shift_court')}
          allowDeselect={false}
          data={[
            { value: 'all', label: t('timetable_shift_all_courts') },
            ...courts.map((c) => ({ value: `${c.id}`, label: c.name })),
          ]}
          value={court}
          onChange={(value) => setCourt(value ?? 'all')}
        />
      </SimpleGrid>
      <Group gap="xs" mt="sm">
        {SHIFT_MINUTES.map((minutes) => (
          <Button
            key={minutes}
            variant="light"
            disabled={from == null || busy}
            onClick={() => {
              if (from != null) onShift(from, minutes, court === 'all' ? null : Number(court));
            }}
          >
            {t('timetable_shift_button', { minutes: minutes > 0 ? `+${minutes}` : `${minutes}` })}
          </Button>
        ))}
      </Group>
    </Card>
  );
}

function BreaksCard({
  breaks,
  busy,
  onSave,
}: {
  breaks: Breaks;
  busy: boolean;
  onSave: (breaks: Breaks) => void;
}) {
  const { t } = useTranslation();
  const [values, setValues] = useState(breaks);
  const field = (key: keyof Breaks, label: string) => (
    <NumberInput
      label={label}
      min={0}
      max={24 * 60}
      allowDecimal={false}
      value={values[key]}
      onChange={(value) => setValues((current) => ({ ...current, [key]: Number(value) || 0 }))}
    />
  );
  return (
    <Card withBorder radius="md">
      <Title order={4}>{t('timetable_breaks_title')}</Title>
      <Text size="sm" c="dimmed">
        {t('timetable_breaks_description')}
      </Text>
      <SimpleGrid cols={2} mt="sm">
        {field('group_to_playoff_break_min', t('kyykka_group_to_playoff_break_label'))}
        {field('playoff_round_break_min', t('kyykka_playoff_round_break_label'))}
      </SimpleGrid>
      <Group mt="sm">
        <Button variant="light" disabled={busy} onClick={() => onSave(values)}>
          {t('save_button')}
        </Button>
      </Group>
    </Card>
  );
}

/** Fields as rows, times as columns: click a match, then an empty place or another match. */
export default function TimetablePage() {
  const { t } = useTranslation();
  const { tournamentData } = getTournamentIdFromRouter();
  const tournamentId = tournamentData.id;
  const swrTimetable = getTimetable(tournamentId);
  const timetable = swrTimetable.data?.data;

  const [selected, setSelected] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);

  const matches = timetable?.matches ?? [];
  const columns = timeColumns(matches);
  const warned = new Set(timetable?.warnings.flatMap((w) => w.match_ids));
  const unscheduled = matches.filter((m) => m.start_time == null || m.court_id == null);
  const cells = new Map<string, TimetableMatch[]>();
  matches.forEach((match) => {
    if (match.start_time == null || match.court_id == null) return;
    const key = `${match.court_id}-${Date.parse(match.start_time)}`;
    cells.set(key, [...(cells.get(key) ?? []), match]);
  });

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    await action();
    await swrTimetable.mutate();
    setSelected(null);
    setBusy(false);
  }

  async function clickMatch(match: TimetableMatch) {
    if (selected == null) setSelected(match.id);
    else if (selected === match.id) setSelected(null);
    else await run(() => swapMatches(tournamentId, selected, match.id));
  }

  const matchButton = (match: TimetableMatch) => (
    <MatchButton
      key={match.id}
      match={match}
      selected={selected === match.id}
      warned={warned.has(match.id)}
      disabled={busy || match.played}
      onClick={() => clickMatch(match)}
    />
  );

  return (
    <TournamentLayout tournament_id={tournamentId}>
      <Stack gap="md">
        <Title>{t('timetable_title')}</Title>
        <Text size="sm" c="dimmed">
          {t('timetable_instructions')}
        </Text>
        {timetable != null && <Warnings timetable={timetable} />}

        {unscheduled.length > 0 && (
          <Card withBorder radius="md">
            <Title order={4} mb="xs">
              {t('timetable_unscheduled', { count: unscheduled.length })}
            </Title>
            <Group gap="xs">{unscheduled.map(matchButton)}</Group>
          </Card>
        )}

        {timetable != null && (
          <SimpleGrid cols={{ base: 1, md: 2 }}>
            <ShiftCard
              columns={columns}
              courts={timetable.courts}
              busy={busy}
              onShift={(from, minutes, courtId) =>
                run(() => shiftTimes(tournamentId, from, minutes, courtId))
              }
            />
            <BreaksCard
              breaks={timetable.breaks}
              busy={busy}
              onSave={(breaks) => run(() => updateBreaks(tournamentId, breaks))}
            />
          </SimpleGrid>
        )}

        {columns.length > 0 && (
          // A plain scrolling box: every field must be reachable, also with 20 of them.
          <div style={{ overflow: 'auto', maxHeight: '70vh' }}>
            <Table withTableBorder withColumnBorders stickyHeader>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th
                    style={{ position: 'sticky', left: 0, background: 'var(--mantine-color-body)' }}
                  />
                  {columns.map((time) => (
                    <Table.Th key={time} miw={130}>
                      {helsinki(time).format('dd D.M. HH:mm')}
                    </Table.Th>
                  ))}
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {timetable?.courts.map((court) => (
                  <Table.Tr key={court.id}>
                    <Table.Th
                      style={{
                        position: 'sticky',
                        left: 0,
                        background: 'var(--mantine-color-body)',
                        zIndex: 1,
                      }}
                    >
                      {court.name}
                    </Table.Th>
                    {columns.map((time) => {
                      const here = cells.get(`${court.id}-${time}`);
                      return (
                        <Table.Td key={time} p={4}>
                          {here ? (
                            <Stack gap={4}>{here.map(matchButton)}</Stack>
                          ) : (
                            <Button
                              fullWidth
                              variant="subtle"
                              color="gray"
                              disabled={selected == null || busy}
                              aria-label={t('timetable_move_here', {
                                court: court.name,
                                time: helsinki(time).format('HH:mm'),
                              })}
                              onClick={() => {
                                if (selected == null) return;
                                run(() =>
                                  moveMatch(
                                    tournamentId,
                                    selected,
                                    court.id,
                                    new Date(time).toISOString(),
                                  ),
                                );
                              }}
                            >
                              {selected == null ? '' : '+'}
                            </Button>
                          )}
                        </Table.Td>
                      );
                    })}
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </div>
        )}
        {timetable != null && columns.length === 0 && <Text>{t('timetable_empty')}</Text>}
      </Stack>
    </TournamentLayout>
  );
}
