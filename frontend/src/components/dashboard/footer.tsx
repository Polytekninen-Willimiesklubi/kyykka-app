import { Anchor, Container, Group } from '@mantine/core';

import { BrandFooter } from '@components/navbar/_brand';
import classes from './footer.module.css';
import i18n from '../../../i18n';

export function DashboardFooter() {
  // The source code link is required by the AGPL-3.0 license.
  const links = [
    {
      link: 'https://github.com/Polytekninen-Willimiesklubi/kyykka-app',
      label: i18n.t('source_code_title'),
    },
    { link: 'https://github.com/evroon/bracket', label: i18n.t('bracket_project_title') },
  ];
  const items = links.map((link) => (
    <Anchor<'a'> c="dimmed" key={link.label} href={link.link} size="sm">
      {link.label}
    </Anchor>
  ));

  return (
    <div className={classes.footer}>
      <Container className={classes.inner}>
        <BrandFooter />
        <Group className={classes.links}>{items}</Group>
      </Container>
    </div>
  );
}
