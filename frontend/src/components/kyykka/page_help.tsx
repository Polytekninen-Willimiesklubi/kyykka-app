import { Alert, Button, List, Text } from '@mantine/core';
import { IconChevronDown, IconChevronUp, IconHelpCircle } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

/** Admin pages that have a help text, by the last part of their address. */
const PAGES = [
  'home',
  'stages',
  'players',
  'teams',
  'tuonti',
  'lohkot',
  'schedule',
  'aikataulu',
  'results',
  'sarjataulukot',
  'rankings',
  'loki',
  'settings',
];

/**
 * What the admin does on this page: one sentence always visible, the steps behind a button.
 * The texts are the i18n keys page_help_<page>_summary and page_help_<page>_steps (one step
 * per line).
 */
export function PageHelp({ page }: { page: string }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  if (!PAGES.includes(page)) return null;

  return (
    <Alert icon={<IconHelpCircle />} title={t('page_help_title')} mb="md" variant="light">
      <Text size="sm">{t(`page_help_${page}_summary`)}</Text>
      {open && (
        <List size="sm" mt="xs" spacing={4}>
          {t(`page_help_${page}_steps`)
            .split('\n')
            .map((step) => (
              <List.Item key={step}>{step}</List.Item>
            ))}
        </List>
      )}
      <Button
        variant="subtle"
        size="compact-sm"
        mt="xs"
        px={0}
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        rightSection={open ? <IconChevronUp size={14} /> : <IconChevronDown size={14} />}
      >
        {open ? t('page_help_hide') : t('page_help_show')}
      </Button>
    </Alert>
  );
}
