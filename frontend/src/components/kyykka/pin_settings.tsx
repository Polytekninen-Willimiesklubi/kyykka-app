import { Alert, Button, Center, Group, Modal, PinInput, Stack, Text } from '@mantine/core';
import { showNotification } from '@mantine/notifications';
import { IconKey } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { saveTeamPin } from '@services/kyykka_team';

/**
 * The team changes its own PIN (spec section 1.2). Until the team has changed or kept its PIN
 * once, the change is suggested in a box; after that only the button remains.
 */
export function PinSettings({ suggest, onSaved }: { suggest: boolean; onSaved: () => void }) {
  const { t } = useTranslation();
  const [opened, setOpened] = useState(false);
  const [pin, setPin] = useState('');
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState(false);

  async function save(value: string | null) {
    setSaving(true);
    const ok = await saveTeamPin(value);
    setSaving(false);
    setFailed(!ok);
    if (!ok) return;
    setOpened(false);
    setPin('');
    if (value != null)
      showNotification({ color: 'green', title: t('player_pin_changed'), message: '' });
    onSaved();
  }

  return (
    <>
      {suggest ? (
        <Alert color="blue" icon={<IconKey />} title={t('player_pin_suggest_title')}>
          <Text size="sm">{t('player_pin_suggest_text')}</Text>
          <Group mt="sm">
            <Button onClick={() => setOpened(true)}>{t('player_pin_change_button')}</Button>
            <Button variant="default" loading={saving} onClick={() => save(null)}>
              {t('player_pin_keep_button')}
            </Button>
          </Group>
        </Alert>
      ) : (
        <Button
          variant="subtle"
          leftSection={<IconKey size={18} />}
          onClick={() => setOpened(true)}
        >
          {t('player_pin_change_button')}
        </Button>
      )}

      <Modal
        opened={opened}
        onClose={() => setOpened(false)}
        title={t('player_pin_change_button')}
        centered
      >
        <Stack>
          <Text size="sm">{t('player_pin_change_text')}</Text>
          <Center>
            <PinInput
              length={6}
              gap={8}
              type="number"
              aria-label={t('player_pin_new_label')}
              value={pin}
              onChange={setPin}
            />
          </Center>
          {failed && <Alert color="red">{t('player_pin_change_failed')}</Alert>}
          <Button size="lg" disabled={pin.length < 6} loading={saving} onClick={() => save(pin)}>
            {t('player_pin_save_button')}
          </Button>
        </Stack>
      </Modal>
    </>
  );
}
