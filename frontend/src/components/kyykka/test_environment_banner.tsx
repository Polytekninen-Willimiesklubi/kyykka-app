import { Anchor, Box, Text } from '@mantine/core';
import { useEffect } from 'react';
import { useTranslation } from 'react-i18next';

import { getEnvironment } from '@services/kyykka_team';

const HEIGHT = 32;

/**
 * A strip at the bottom of every page on staging, so nobody takes it for the real service.
 * The page gets the same padding at the bottom, so the strip never covers a button.
 */
export function TestEnvironmentBanner() {
  const { t } = useTranslation();
  const testEnvironment = getEnvironment().data?.data.test_environment === true;

  useEffect(() => {
    if (!testEnvironment) return undefined;
    const title = document.title;
    document.title = `${t('test_environment_title_prefix')} · ${title}`;
    document.body.style.paddingBottom = `${HEIGHT}px`;
    return () => {
      document.title = title;
      document.body.style.paddingBottom = '';
    };
  }, [testEnvironment, t]);

  if (!testEnvironment) return null;
  return (
    <Box
      role="status"
      bg="orange.7"
      c="white"
      px="sm"
      h={HEIGHT}
      style={{
        position: 'fixed',
        left: 0,
        right: 0,
        bottom: 0,
        zIndex: 1000,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
      }}
    >
      <Text size="sm" fw={600} truncate>
        {t('test_environment_banner')}{' '}
        <Anchor href="https://kyykka.app" c="white" underline="always" size="sm" fw={600}>
          kyykka.app
        </Anchor>
      </Text>
    </Box>
  );
}
