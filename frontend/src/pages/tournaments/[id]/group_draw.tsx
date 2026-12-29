import { Alert, Button, Card, Group, Modal, SimpleGrid, Stack, Text, Title } from '@mantine/core';
import { IconAlertCircle, IconArrowsShuffle, IconLock } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { getTournamentIdFromRouter } from '@components/utils/util';
import TournamentLayout from '@pages/tournaments/_tournament_layout';
import { drawGroups, getGroupDraw, swapGroupSlots } from '@services/kyykka_groups';

/** Draw the teams into the groups, then swap places by clicking two of them. */
export default function GroupDrawPage() {
  const { t } = useTranslation();
  const { tournamentData } = getTournamentIdFromRouter();
  const tournamentId = tournamentData.id;
  const swrGroups = getGroupDraw(tournamentId);
  const draw = swrGroups.data?.data;

  const [selected, setSelected] = useState<number | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);

  const slots = draw?.groups.flatMap((group) => group.slots) ?? [];
  const placed = slots.filter((slot) => slot.team_id != null).length;
  const locked = draw?.locked ?? false;

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    await action();
    await swrGroups.mutate();
    setSelected(null);
    setConfirming(false);
    setBusy(false);
  }

  async function select(inputId: number) {
    if (selected == null) setSelected(inputId);
    else if (selected === inputId) setSelected(null);
    else await run(() => swapGroupSlots(tournamentId, selected, inputId));
  }

  return (
    <TournamentLayout tournament_id={tournamentId}>
      <Stack gap="md">
        <Group justify="space-between">
          <Title>{t('group_draw_title')}</Title>
          <Button
            color="green"
            leftSection={<IconArrowsShuffle size={18} />}
            loading={busy}
            disabled={locked || draw == null || placed + draw.unplaced.length === 0}
            onClick={() => {
              if (placed > 0) setConfirming(true);
              else run(() => drawGroups(tournamentId));
            }}
          >
            {placed > 0 ? t('group_draw_again_button') : t('group_draw_button')}
          </Button>
        </Group>

        {locked ? (
          <Alert icon={<IconLock size={16} />} color="gray" radius="md">
            {t('group_draw_locked')}
          </Alert>
        ) : (
          <Text size="sm" c="dimmed">
            {t('group_draw_instructions')}
          </Text>
        )}

        {draw != null && draw.unplaced.length > 0 && (
          <Alert icon={<IconAlertCircle size={16} />} color="orange" radius="md">
            {t('group_draw_unplaced', {
              teams: draw.unplaced.map((team) => team.team_name).join(', '),
            })}
          </Alert>
        )}

        <SimpleGrid cols={{ base: 1, sm: 2, lg: 3, xl: 4 }}>
          {draw?.groups.map((group) => (
            <Card key={group.stage_item_id} withBorder radius="md">
              <Title order={4} mb="xs">
                {group.name}
              </Title>
              <Stack gap={4}>
                {group.slots.map((slot) => (
                  <Button
                    key={slot.input_id}
                    variant={selected === slot.input_id ? 'filled' : 'default'}
                    justify="flex-start"
                    disabled={locked || busy}
                    aria-pressed={selected === slot.input_id}
                    styles={{
                      root: { height: 'auto', minHeight: 36 },
                      label: { whiteSpace: 'normal', textAlign: 'left', overflowWrap: 'anywhere' },
                    }}
                    onClick={() => select(slot.input_id)}
                  >
                    {slot.slot}. {slot.team_name ?? t('group_draw_empty_slot')}
                  </Button>
                ))}
              </Stack>
            </Card>
          ))}
        </SimpleGrid>
      </Stack>

      <Modal
        opened={confirming}
        onClose={() => setConfirming(false)}
        title={t('group_draw_again_button')}
      >
        <Text size="sm">{t('group_draw_again_confirm')}</Text>
        <Group justify="flex-end" mt="lg">
          <Button variant="default" onClick={() => setConfirming(false)}>
            {t('cancel_button')}
          </Button>
          <Button color="orange" loading={busy} onClick={() => run(() => drawGroups(tournamentId))}>
            {t('group_draw_again_button')}
          </Button>
        </Group>
      </Modal>
    </TournamentLayout>
  );
}
