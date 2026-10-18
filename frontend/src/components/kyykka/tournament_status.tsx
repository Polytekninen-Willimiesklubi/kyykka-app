import { Card, SegmentedControl, Text, Title } from '@mantine/core';
import { showNotification } from '@mantine/notifications';
import { useTranslation } from 'react-i18next';

import { getKyykkaConfig, KyykkaTournamentStatus, updateKyykkaStatus } from '@services/kyykka';

/** Draft, running or finished. Players only see running tournaments (spec section 1.2). */
export default function TournamentStatusCard({ tournamentId }: { tournamentId: number }) {
  const { t } = useTranslation();
  const swrConfig = getKyykkaConfig(tournamentId);
  const current = swrConfig.data?.data.status;
  // Tournaments created with Bracket's own dialog have no Kyykkä configuration.
  if (swrConfig.error != null || current == null) return null;

  return (
    <Card withBorder radius="md" mb="lg">
      <Title order={4}>{t('status_title')}</Title>
      <SegmentedControl
        mt="sm"
        fullWidth
        value={current}
        data={[
          { value: 'draft', label: t('status_draft') },
          { value: 'running', label: t('status_running') },
          { value: 'finished', label: t('status_finished') },
        ]}
        onChange={async (value) => {
          const response = await updateKyykkaStatus(tournamentId, value as KyykkaTournamentStatus);
          await swrConfig.mutate();
          if (response != null) {
            showNotification({ color: 'green', title: t('status_saved'), message: '' });
          }
        }}
      />
      <Text size="sm" c="dimmed" mt="xs">
        {t('status_description')}
      </Text>
    </Card>
  );
}
