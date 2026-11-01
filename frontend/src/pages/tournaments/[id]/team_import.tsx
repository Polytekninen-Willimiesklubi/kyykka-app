import {
  Alert,
  Anchor,
  Badge,
  Button,
  Card,
  Checkbox,
  FileButton,
  Group,
  List,
  MultiSelect,
  Select,
  SimpleGrid,
  Stack,
  Table,
  Text,
  Textarea,
  Title,
} from '@mantine/core';
import { showNotification } from '@mantine/notifications';
import { IconAlertCircle, IconFileUpload, IconInfoCircle } from '@tabler/icons-react';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';

import PreloadLink from '@components/utils/link';
import { getTournamentIdFromRouter } from '@components/utils/util';
import TournamentLayout from '@pages/tournaments/_tournament_layout';
import { RegistrationFormat, getKyykkaConfig } from '@services/kyykka';
import {
  CandidateStatus,
  ColumnMapping,
  ImportCandidate,
  ImportPreview,
  importTeams,
  previewImport,
  readCsvFile,
} from '@services/kyykka_import';

const PREVIEW_DELAY_MS = 400;

const STATUS_COLORS: Record<CandidateStatus, string> = {
  ok: 'green',
  warning: 'yellow',
  duplicate: 'orange',
  invalid: 'red',
};

/** Rows that are selected by default: everything that can be imported without a question. */
function defaultSelection(candidates: ImportCandidate[]): Set<string> {
  return new Set(
    candidates.filter((c) => c.status === 'ok' || c.status === 'warning').map((c) => c.key),
  );
}

function Instructions({
  format,
  tournamentId,
}: {
  format: RegistrationFormat;
  tournamentId: number;
}) {
  const { t } = useTranslation();
  return (
    <Card withBorder radius="md">
      <Title order={4}>{t('team_import_instructions_title')}</Title>
      <List size="sm" mt="sm" spacing={4}>
        <List.Item>{t('team_import_instructions_paste')}</List.Item>
        <List.Item>{t('team_import_instructions_file')}</List.Item>
        <List.Item>{t('team_import_instructions_header')}</List.Item>
        <List.Item>{t('team_import_instructions_fields')}</List.Item>
        <List.Item>{t('team_import_instructions_ignored')}</List.Item>
        <List.Item>{t('team_import_instructions_pins')}</List.Item>
      </List>
      <Alert icon={<IconInfoCircle size={16} />} color="blue" mt="md" radius="md">
        <Text size="sm">
          {t('team_import_format_current', { format: t(`registration_format_${format}`) })}{' '}
          {t(`team_import_format_help_${format}`)}{' '}
          <Anchor component={PreloadLink} href={`/tournaments/${tournamentId}/settings`} size="sm">
            {t('team_import_format_change')}
          </Anchor>
        </Text>
      </Alert>
    </Card>
  );
}

function MappingCard({
  preview,
  onChange,
}: {
  preview: ImportPreview;
  onChange: (mapping: ColumnMapping) => void;
}) {
  const { t } = useTranslation();
  const mapping = preview.mapping ?? {
    team_name_columns: [],
    short_name_column: null,
    captain_column: null,
    phone_column: null,
  };
  const options = preview.headers.map((header, index) => ({
    value: `${index}`,
    label: `${index + 1}. ${header.length > 60 ? `${header.slice(0, 57)}...` : header}`,
  }));
  const toIndex = (value: string | null) => (value == null ? null : Number(value));
  const single = preview.registration_format === 'single_team';
  const update = (changes: Partial<ColumnMapping>) => {
    const next = { ...mapping, ...changes };
    if (next.team_name_columns.length > 0) onChange(next);
  };

  return (
    <Card withBorder radius="md">
      <Title order={4}>{t('team_import_mapping_title')}</Title>
      <Text size="sm" c="dimmed">
        {t('team_import_mapping_description')}
      </Text>
      {preview.mapping == null && (
        <Alert icon={<IconAlertCircle size={16} />} color="orange" mt="sm" radius="md">
          {t('team_import_mapping_not_found')}
        </Alert>
      )}
      <SimpleGrid cols={{ base: 1, sm: 2 }} mt="sm">
        {single ? (
          <Select
            withAsterisk
            label={t('team_import_field_name')}
            data={options}
            value={mapping.team_name_columns.length > 0 ? `${mapping.team_name_columns[0]}` : null}
            onChange={(value) =>
              update({ team_name_columns: value == null ? [] : [Number(value)] })
            }
          />
        ) : (
          <MultiSelect
            withAsterisk
            label={t('team_import_field_names')}
            data={options}
            value={mapping.team_name_columns.map((column) => `${column}`)}
            onChange={(values) => update({ team_name_columns: values.map(Number) })}
          />
        )}
        {single && (
          <Select
            clearable
            label={t('team_short_name_label')}
            data={options}
            value={mapping.short_name_column != null ? `${mapping.short_name_column}` : null}
            onChange={(value) => update({ short_name_column: toIndex(value) })}
          />
        )}
        <Select
          clearable
          label={single ? t('team_captain_label') : t('team_import_field_contact')}
          data={options}
          value={mapping.captain_column != null ? `${mapping.captain_column}` : null}
          onChange={(value) => update({ captain_column: toIndex(value) })}
        />
        <Select
          clearable
          label={t('team_phone_label')}
          data={options}
          value={mapping.phone_column != null ? `${mapping.phone_column}` : null}
          onChange={(value) => update({ phone_column: toIndex(value) })}
        />
      </SimpleGrid>
    </Card>
  );
}

function CandidateTable({
  candidates,
  selected,
  setSelected,
}: {
  candidates: ImportCandidate[];
  selected: Set<string>;
  setSelected: (selected: Set<string>) => void;
}) {
  const { t } = useTranslation();
  const toggle = (key: string, checked: boolean) => {
    const next = new Set(selected);
    if (checked) next.add(key);
    else next.delete(key);
    setSelected(next);
  };
  return (
    <Table striped mt="md">
      <Table.Thead>
        <Table.Tr>
          <Table.Th />
          <Table.Th>{t('team_import_column_row')}</Table.Th>
          <Table.Th>{t('team_title')}</Table.Th>
          <Table.Th>{t('team_short_name_label')}</Table.Th>
          <Table.Th>{t('team_captain_label')}</Table.Th>
          <Table.Th>{t('team_phone_label')}</Table.Th>
          <Table.Th>{t('team_import_column_status')}</Table.Th>
        </Table.Tr>
      </Table.Thead>
      <Table.Tbody>
        {candidates.map((candidate) => (
          <Table.Tr key={candidate.key}>
            <Table.Td>
              <Checkbox
                aria-label={candidate.name || `${candidate.row_number}`}
                disabled={candidate.status === 'invalid'}
                checked={selected.has(candidate.key)}
                onChange={(event) => toggle(candidate.key, event.currentTarget.checked)}
              />
            </Table.Td>
            <Table.Td>{candidate.row_number}</Table.Td>
            <Table.Td fw={500}>{candidate.name}</Table.Td>
            <Table.Td>{candidate.short_name}</Table.Td>
            <Table.Td>{candidate.captain_name}</Table.Td>
            <Table.Td>{candidate.phone}</Table.Td>
            <Table.Td>
              <Badge color={STATUS_COLORS[candidate.status]} variant="light">
                {t(`team_import_status_${candidate.status}`)}
              </Badge>
              {candidate.issues.map((issue) => (
                <Text size="xs" c="dimmed" key={issue}>
                  {t(`team_import_issue_${issue}`)}
                </Text>
              ))}
            </Table.Td>
          </Table.Tr>
        ))}
      </Table.Tbody>
    </Table>
  );
}

/** Sign-up import (spec section 9): paste or upload, check the columns, preview, import. */
export default function TeamImportPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { tournamentData } = getTournamentIdFromRouter();
  const tournamentId = tournamentData.id;
  const format = getKyykkaConfig(tournamentId).data?.data.registration_format;

  const [text, setText] = useState('');
  const [mapping, setMapping] = useState<ColumnMapping | null>(null);
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [importing, setImporting] = useState(false);

  async function refresh(currentText: string, currentMapping: ColumnMapping | null) {
    if (currentText.trim() === '') {
      setPreview(null);
      setError(null);
      return;
    }
    const outcome = await previewImport(tournamentId, currentText, currentMapping);
    setError(outcome.error);
    setPreview(outcome.data);
    setSelected(defaultSelection(outcome.data?.candidates ?? []));
  }

  // A new text gets a fresh suggested mapping; a changed mapping keeps the text.
  useEffect(() => {
    const timer = setTimeout(() => refresh(text, mapping), PREVIEW_DELAY_MS);
    return () => clearTimeout(timer);
  }, [text, JSON.stringify(mapping)]);

  const candidates = preview?.candidates ?? [];
  const chosen = candidates.filter((c) => selected.has(c.key));
  const chosenDuplicates = chosen.filter((c) => c.status === 'duplicate');
  const counts = (status: CandidateStatus) => candidates.filter((c) => c.status === status).length;
  const room = preview != null ? preview.team_count - preview.existing_team_count : 0;
  const tooMany = preview != null && chosen.length > room;

  async function submit() {
    if (preview?.mapping == null) return;
    setImporting(true);
    const outcome = await importTeams(
      tournamentId,
      text,
      preview.mapping,
      chosen.map((c) => c.key),
      chosenDuplicates.map((c) => c.key),
    );
    setImporting(false);
    if (outcome.data != null) {
      showNotification({
        color: 'green',
        title: t('team_import_done_title', { count: outcome.data.team_names.length }),
        message: t('team_import_done_message'),
      });
      await navigate(`/tournaments/${tournamentId}/teams`);
      return;
    }
    setError(outcome.error);
    // Someone else changed the teams in between: show what the server sees now.
    if (outcome.error === 'import_outdated') await refresh(text, preview.mapping);
  }

  return (
    <TournamentLayout tournament_id={tournamentId}>
      <Stack gap="md">
        <Title>{t('team_import_title')}</Title>
        {format != null && <Instructions format={format} tournamentId={tournamentId} />}

        <Card withBorder radius="md">
          <Group justify="space-between">
            <Title order={4}>{t('team_import_input_title')}</Title>
            <FileButton
              accept=".csv,.tsv,.txt,text/csv,text/plain"
              onChange={async (file) => {
                if (file == null) return;
                setMapping(null);
                setText(await readCsvFile(file));
              }}
            >
              {(props) => (
                <Button {...props} variant="light" leftSection={<IconFileUpload size={18} />}>
                  {t('team_import_choose_file')}
                </Button>
              )}
            </FileButton>
          </Group>
          <Textarea
            mt="sm"
            autosize
            minRows={6}
            maxRows={14}
            styles={{ input: { fontFamily: 'monospace', fontSize: 12 } }}
            placeholder={t('team_import_paste_placeholder')}
            value={text}
            onChange={(event) => {
              setMapping(null);
              setText(event.currentTarget.value);
            }}
          />
        </Card>

        {error != null && (
          <Alert icon={<IconAlertCircle size={16} />} color="red" radius="md">
            {t(`team_import_error_${error}`)}
          </Alert>
        )}

        {preview != null && <MappingCard preview={preview} onChange={setMapping} />}

        {preview != null && candidates.length > 0 && (
          <Card withBorder radius="md">
            <Title order={4}>{t('team_import_preview_title')}</Title>
            <Group gap="xs" mt="xs">
              {(['ok', 'warning', 'duplicate', 'invalid'] as CandidateStatus[]).map((status) => (
                <Badge key={status} color={STATUS_COLORS[status]} variant="light">
                  {t(`team_import_status_${status}`)}: {counts(status)}
                </Badge>
              ))}
            </Group>
            <Text size="sm" mt="sm" c={tooMany ? 'red' : 'dimmed'}>
              {t('team_import_capacity', {
                existing: preview.existing_team_count,
                total: preview.team_count,
                selected: chosen.length,
              })}
            </Text>
            {chosenDuplicates.length > 0 && (
              <Alert icon={<IconAlertCircle size={16} />} color="orange" mt="sm" radius="md">
                {t('team_import_duplicates_selected', { count: chosenDuplicates.length })}
              </Alert>
            )}
            <CandidateTable candidates={candidates} selected={selected} setSelected={setSelected} />
            <Group justify="flex-end" mt="md">
              <Button
                color="green"
                loading={importing}
                disabled={chosen.length === 0 || tooMany}
                onClick={submit}
              >
                {t('team_import_button', { count: chosen.length })}
              </Button>
            </Group>
          </Card>
        )}
      </Stack>
    </TournamentLayout>
  );
}
