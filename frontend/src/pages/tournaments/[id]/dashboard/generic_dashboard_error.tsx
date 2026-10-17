import { Container, Text, Title } from '@mantine/core';

import classes from '@pages/404.module.css';
import i18n from '../../../../../i18n';

export default function GenericErrorPage() {
  return (
    <Container className={classes.root}>
      <div className={classes.label}>500</div>
      <Title className={classes.title}>{i18n.t('unknown_error_title')}</Title>
      <Text c="dimmed" size="lg" ta="center" className={classes.description}></Text>
    </Container>
  );
}
