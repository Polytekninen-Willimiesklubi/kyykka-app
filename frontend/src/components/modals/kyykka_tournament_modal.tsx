import {
  Alert,
  Button,
  Card,
  Grid,
  Modal,
  NumberInput,
  Select,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
  Title,
} from '@mantine/core';
import { DateTimePicker } from '@mantine/dates';
import { useForm } from '@mantine/form';
import { showNotification } from '@mantine/notifications';
import { GoPlus } from '@react-icons/all-files/go/GoPlus';
import { IconAlertCircle, IconCalendar, IconInfoCircle } from '@tabler/icons-react';
import dayjs from 'dayjs';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';
import { SWRResponse } from 'swr';

import SaveButton from '@components/buttons/save';
import { TournamentsResponse } from '@openapi';
import {
  KyykkaTournamentEstimate,
  KyykkaTournamentSettings,
  PLAYOFF_SIZES,
  REGISTRATION_FORMATS,
  RegistrationFormat,
  createKyykkaTournament,
  getKyykkaPresets,
  previewKyykkaTournament,
  validateKyykkaStructure,
} from '@services/kyykka';

const PREVIEW_DELAY_MS = 300;

function formatTime(value: string) {
  return dayjs(value).format('dd D.M. HH:mm');
}

function EstimateCard({ estimate }: { estimate: KyykkaTournamentEstimate }) {
  const { t } = useTranslation();
  const rows: [string, string][] = [
    [t('kyykka_estimate_groups'), estimate.group_sizes.join(' + ')],
    [t('kyykka_estimate_group_matches'), `${estimate.group_match_count}`],
    [t('kyykka_estimate_playoff_matches'), `${estimate.playoff_match_count}`],
    [t('kyykka_estimate_total_matches'), `${estimate.total_match_count}`],
    [t('kyykka_estimate_group_stage_end'), formatTime(estimate.group_stage_end)],
    [t('kyykka_estimate_playoff_start'), formatTime(estimate.playoff_start)],
    [t('kyykka_estimate_end'), formatTime(estimate.estimated_end)],
  ];
  return (
    <Card withBorder radius="md" mt="lg">
      <Title order={4}>{t('kyykka_estimate_title')}</Title>
      <SimpleGrid cols={2} spacing="xs" mt="sm">
        {rows.map(([label, value]) => (
          <Stack gap={0} key={label}>
            <Text size="sm" c="dimmed">
              {label}
            </Text>
            <Text fw={500}>{value}</Text>
          </Stack>
        ))}
      </SimpleGrid>
      <Text size="xs" c="dimmed" mt="sm">
        {t('kyykka_estimate_note')}
      </Text>
    </Card>
  );
}

function KyykkaTournamentForm({
  swrTournamentsResponse,
}: {
  swrTournamentsResponse: SWRResponse<TournamentsResponse>;
}) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const presets = getKyykkaPresets().data?.data || [];
  const [estimate, setEstimate] = useState<KyykkaTournamentEstimate | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const atLeastOne = (value: number) =>
    value != null && value >= 1 ? null : t('kyykka_validation_positive');
  const notNegative = (value: number) =>
    value != null && value >= 0 ? null : t('kyykka_validation_non_negative');

  const form = useForm<KyykkaTournamentSettings>({
    initialValues: {
      name: '',
      team_count: 14,
      group_count: 2,
      playoff_qualifiers: 8,
      field_count: 2,
      match_duration_min: 30,
      first_match_start: dayjs().add(1, 'day').hour(10).minute(0).second(0).millisecond(0),
      group_to_playoff_break_min: 0,
      playoff_round_break_min: 0,
      registration_format: 'single_team',
    },
    validate: {
      name: (value) => (value.trim().length > 0 ? null : t('kyykka_validation_required')),
      team_count: atLeastOne,
      group_count: atLeastOne,
      field_count: atLeastOne,
      match_duration_min: atLeastOne,
      first_match_start: (value) => (value != null ? null : t('kyykka_validation_required')),
      group_to_playoff_break_min: notNegative,
      playoff_round_break_min: notNegative,
    },
  });

  const { values } = form;
  const structureError =
    values.team_count >= 1 && values.group_count >= 1
      ? validateKyykkaStructure(values.team_count, values.group_count, values.playoff_qualifiers)
      : null;

  // Refresh the estimate shortly after the admin stops typing.
  useEffect(() => {
    const complete =
      structureError == null &&
      values.field_count >= 1 &&
      values.match_duration_min >= 1 &&
      values.first_match_start != null &&
      values.group_to_playoff_break_min >= 0 &&
      values.playoff_round_break_min >= 0;
    if (!complete) {
      setEstimate(null);
      return undefined;
    }
    let cancelled = false;
    const timer = setTimeout(async () => {
      const result = await previewKyykkaTournament({ ...values, name: values.name || '-' });
      if (!cancelled) setEstimate(result);
    }, PREVIEW_DELAY_MS);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [JSON.stringify(values), structureError]);

  return (
    <form
      onSubmit={form.onSubmit(async (submitted) => {
        if (structureError != null) return;
        setSubmitting(true);
        const created = await createKyykkaTournament({
          ...submitted,
          name: submitted.name.trim(),
        });
        setSubmitting(false);
        if (created == null) return;
        await swrTournamentsResponse.mutate();
        showNotification({ color: 'green', title: t('kyykka_created_title'), message: '' });
        await navigate(`/tournaments/${created.tournament_id}/stages`);
      })}
    >
      <TextInput
        withAsterisk
        label={t('name_input_label')}
        placeholder={t('tournament_name_input_placeholder')}
        {...form.getInputProps('name')}
      />

      <Select
        mt="md"
        label={t('kyykka_preset_label')}
        placeholder={t('kyykka_preset_placeholder')}
        data={presets.map((preset) => ({ value: preset.key, label: preset.label }))}
        onChange={(key) => {
          const preset = presets.find((p) => p.key === key);
          if (preset == null) return;
          form.setValues({
            team_count: preset.team_count,
            group_count: preset.group_count,
            playoff_qualifiers: preset.playoff_qualifiers,
            registration_format: preset.registration_format,
          });
        }}
      />

      <Grid mt="xs">
        <Grid.Col span={{ base: 12, sm: 4 }}>
          <NumberInput
            label={t('kyykka_team_count_label')}
            min={2}
            {...form.getInputProps('team_count')}
          />
        </Grid.Col>
        <Grid.Col span={{ base: 12, sm: 4 }}>
          <NumberInput
            label={t('kyykka_group_count_label')}
            min={1}
            max={26}
            {...form.getInputProps('group_count')}
          />
        </Grid.Col>
        <Grid.Col span={{ base: 12, sm: 4 }}>
          <Select
            label={t('kyykka_playoff_qualifiers_label')}
            allowDeselect={false}
            data={PLAYOFF_SIZES.map((size) => ({ value: `${size}`, label: `${size}` }))}
            value={`${values.playoff_qualifiers}`}
            onChange={(value) => form.setFieldValue('playoff_qualifiers', Number(value))}
          />
        </Grid.Col>
      </Grid>

      <Select
        mt="xs"
        label={t('registration_format_label')}
        description={t('registration_format_description')}
        allowDeselect={false}
        data={REGISTRATION_FORMATS.map((format) => ({
          value: format,
          label: t(`registration_format_${format}`),
        }))}
        value={values.registration_format}
        onChange={(value) => form.setFieldValue('registration_format', value as RegistrationFormat)}
      />

      {structureError != null && (
        <Alert icon={<IconAlertCircle size={16} />} color="red" mt="md" radius="md">
          {t(structureError)}
        </Alert>
      )}

      <Grid mt="xs">
        <Grid.Col span={{ base: 12, sm: 6 }}>
          <NumberInput
            label={t('kyykka_field_count_label')}
            min={1}
            max={32}
            {...form.getInputProps('field_count')}
          />
        </Grid.Col>
        <Grid.Col span={{ base: 12, sm: 6 }}>
          <NumberInput
            label={t('kyykka_match_duration_label')}
            min={1}
            {...form.getInputProps('match_duration_min')}
          />
        </Grid.Col>
        <Grid.Col span={12}>
          <DateTimePicker
            withAsterisk
            label={t('kyykka_first_match_start_label')}
            leftSection={<IconCalendar size="1.1rem" stroke={1.5} />}
            valueFormat="dd D.M.YYYY HH:mm"
            value={values.first_match_start?.toDate() ?? null}
            onChange={(value) =>
              form.setFieldValue('first_match_start', value == null ? null! : dayjs(value))
            }
            error={form.errors.first_match_start}
          />
        </Grid.Col>
        <Grid.Col span={{ base: 12, sm: 6 }}>
          <NumberInput
            label={t('kyykka_group_to_playoff_break_label')}
            min={0}
            {...form.getInputProps('group_to_playoff_break_min')}
          />
        </Grid.Col>
        <Grid.Col span={{ base: 12, sm: 6 }}>
          <NumberInput
            label={t('kyykka_playoff_round_break_label')}
            min={0}
            {...form.getInputProps('playoff_round_break_min')}
          />
        </Grid.Col>
      </Grid>

      {estimate != null && <EstimateCard estimate={estimate} />}

      <Alert icon={<IconInfoCircle size={16} />} color="blue" mt="md" radius="md">
        {t('kyykka_structure_note')}
      </Alert>

      <Button
        fullWidth
        mt="lg"
        color="green"
        type="submit"
        loading={submitting}
        disabled={structureError != null}
      >
        {t('kyykka_create_button')}
      </Button>
    </form>
  );
}

export default function KyykkaTournamentModal({
  swrTournamentsResponse,
}: {
  swrTournamentsResponse: SWRResponse<TournamentsResponse>;
}) {
  const { t } = useTranslation();
  const [opened, setOpened] = useState(false);

  return (
    <>
      <Modal
        opened={opened}
        onClose={() => setOpened(false)}
        title={t('kyykka_create_tournament_title')}
        size="44rem"
      >
        {opened && <KyykkaTournamentForm swrTournamentsResponse={swrTournamentsResponse} />}
      </Modal>
      <SaveButton
        mx="0px"
        fullWidth
        onClick={() => setOpened(true)}
        leftSection={<GoPlus size={24} />}
        title={t('kyykka_create_tournament_title')}
      />
    </>
  );
}
