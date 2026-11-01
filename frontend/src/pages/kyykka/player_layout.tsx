import { Anchor, Container, Group, Stack, Title } from '@mantine/core';
import React from 'react';
import { useTranslation } from 'react-i18next';

import PreloadLink from '@components/utils/link';
import { ADMIN_HOME, PLAYER_HOME } from '@services/routes';

const SOURCE_CODE_URL = 'https://github.com/Polytekninen-Willimiesklubi/kyykka-app';

/** Mobile first layout for the player pages (spec section 0). The results board is wider. */
export default function PlayerLayout({
  children,
  size = 480,
}: {
  children: React.ReactNode;
  size?: number | string;
}) {
  const { t } = useTranslation();
  return (
    <Container size={size} px="md" py="lg">
      <Stack gap="lg" mih="calc(100vh - 3rem)">
        <Anchor component={PreloadLink} href={PLAYER_HOME} underline="never" c="inherit">
          <Title order={2}>kyykka.app</Title>
        </Anchor>
        <Stack gap="md" style={{ flex: 1 }}>
          {children}
        </Stack>
        {/* The source code link is required by the AGPL-3.0 license. */}
        <Group justify="center" gap="lg">
          <Anchor href={SOURCE_CODE_URL} size="sm" c="dimmed">
            {t('source_code_title')}
          </Anchor>
          <Anchor component={PreloadLink} href={ADMIN_HOME} size="sm" c="dimmed">
            {t('player_organizers_link')}
          </Anchor>
        </Group>
      </Stack>
    </Container>
  );
}
