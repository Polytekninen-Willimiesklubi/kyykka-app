import { Stack, Text, Title } from '@mantine/core';
import { useTranslation } from 'react-i18next';

import { AuditTable } from '@components/kyykka/audit_log';
import { getTournamentIdFromRouter } from '@components/utils/util';
import TournamentLayout from '@pages/tournaments/_tournament_layout';
import { getKyykkaAudit } from '@services/kyykka';

/** The tournament's audit log for the admin (spec section 10). */
export default function AuditPage() {
  const { t } = useTranslation();
  const { tournamentData } = getTournamentIdFromRouter();
  const swrAudit = getKyykkaAudit(tournamentData.id);
  return (
    <TournamentLayout tournament_id={tournamentData.id}>
      <Stack gap="md">
        <Title>{t('audit_title')}</Title>
        <Text c="dimmed">{t('audit_description')}</Text>
        <AuditTable entries={swrAudit.data?.data ?? []} />
      </Stack>
    </TournamentLayout>
  );
}
