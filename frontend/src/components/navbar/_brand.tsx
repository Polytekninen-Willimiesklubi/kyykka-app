import { Center, Group, Image, Text, Title, UnstyledButton } from '@mantine/core';

import PreloadLink from '@components/utils/link';
import i18n from '../../../i18n';
import { ADMIN_HOME } from '@services/routes';

export function Brand() {
  return (
    <Center mr="1rem" miw="12rem">
      <UnstyledButton component={PreloadLink} href={ADMIN_HOME}>
        <Group>
          <Image
            style={{ width: '38px', marginRight: '0px' }}
            src="/favicon.svg"
            alt={i18n.t('brand_logo_alt')}
          />
          <Title style={{ height: '38px', marginBottom: '0.4rem' }}>kyykka.app</Title>
        </Group>
      </UnstyledButton>
    </Center>
  );
}

export function BrandFooter() {
  return (
    <Center mr="1rem">
      <Center>
        <Image
          mb="0.25rem"
          style={{ width: '32px', marginRight: '0px' }}
          src="/favicon.svg"
          alt={i18n.t('brand_logo_alt')}
        />
        <Text size="xl" ml="0.75rem">
          kyykka.app
        </Text>
      </Center>
    </Center>
  );
}
