import { Card, SegmentedControl, Text, Title } from '@mantine/core';
import { showNotification } from '@mantine/notifications';
import { useTranslation } from 'react-i18next';

import {
  REGISTRATION_FORMATS,
  RegistrationFormat,
  getKyykkaConfig,
  updateRegistrationFormat,
} from '@services/kyykka';

/** How teams sign up (spec section 9). The server only allows changes in a draft tournament. */
export default function RegistrationFormatCard({ tournamentId }: { tournamentId: number }) {
  const { t } = useTranslation();
  const swrConfig = getKyykkaConfig(tournamentId);
  const config = swrConfig.data?.data;
  // Tournaments created with Bracket's own dialog have no Kyykkä configuration.
  if (swrConfig.error != null || config == null) return null;
  const locked = config.status !== 'draft';

  return (
    <Card withBorder radius="md" mb="lg">
      <Title order={4}>{t('registration_format_label')}</Title>
      <SegmentedControl
        mt="sm"
        fullWidth
        disabled={locked}
        value={config.registration_format}
        data={REGISTRATION_FORMATS.map((format) => ({
          value: format,
          label: t(`registration_format_${format}`),
        }))}
        onChange={async (value) => {
          const response = await updateRegistrationFormat(
            tournamentId,
            value as RegistrationFormat,
          );
          await swrConfig.mutate();
          if (response != null) {
            showNotification({
              color: 'green',
              title: t('registration_format_saved'),
              message: '',
            });
          }
        }}
      />
      <Text size="sm" c="dimmed" mt="xs">
        {locked ? t('registration_format_locked') : t('registration_format_description')}
      </Text>
    </Card>
  );
}
