import { Badge, Group, Table, Text, Title } from '@mantine/core';
import { useTranslation } from 'react-i18next';

import { GroupStanding, StandingRow, formatOka } from '@services/kyykka_standings';

const STATUS_COLORS = { in_progress: 'blue', complete: 'green', needs_admin_decision: 'orange' };

/** Position with markers: "=" for a shared position, "k" head-to-head, "*" admin decision. */
function positionLabel(row: StandingRow) {
  const marker = row.shared
    ? '='
    : row.decided_by === 'head_to_head'
      ? 'k'
      : row.decided_by === 'admin'
        ? '*'
        : '';
  return `${row.position}.${marker}`;
}

export function GroupStatusBadge({ group }: { group: GroupStanding }) {
  const { t } = useTranslation();
  return (
    <Badge color={STATUS_COLORS[group.status]} variant="light">
      {group.status === 'in_progress'
        ? t('standings_status_in_progress', { count: group.unfinished_matches })
        : t(`standings_status_${group.status}`)}
    </Badge>
  );
}

/**
 * One group's table (spec section 6). Phone first: the win/draw/loss columns are hidden on
 * narrow screens. Teams in a playoff place have a green edge; the own team is highlighted.
 */
export function StandingsTable({
  group,
  ownTeamId = null,
}: {
  group: GroupStanding;
  ownTeamId?: number | null;
}) {
  const { t } = useTranslation();
  const markers = new Set(
    group.rows.flatMap((row) => {
      const label = positionLabel(row);
      return label.endsWith('.') ? [] : [label.slice(-1)];
    }),
  );

  return (
    <>
      <Group justify="space-between" mb="xs">
        <Title order={4}>{group.name}</Title>
        <GroupStatusBadge group={group} />
      </Group>
      <Table fz="sm" horizontalSpacing={6} verticalSpacing={6}>
        <Table.Thead>
          <Table.Tr>
            <Table.Th w={36} />
            <Table.Th>{t('team_title')}</Table.Th>
            <Table.Th ta="right" title={t('standings_played_title')}>
              {t('standings_played')}
            </Table.Th>
            <Table.Th ta="right" visibleFrom="sm">
              {t('standings_wins')}
            </Table.Th>
            <Table.Th ta="right" visibleFrom="sm">
              {t('standings_draws')}
            </Table.Th>
            <Table.Th ta="right" visibleFrom="sm">
              {t('standings_losses')}
            </Table.Th>
            <Table.Th ta="right" title={t('standings_points_title')}>
              {t('standings_points')}
            </Table.Th>
            <Table.Th ta="right" title={t('standings_oka_title')}>
              {t('standings_oka')}
            </Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {group.rows.map((row, index) => {
            const advancing = index < group.qualifiers;
            const own = row.team_id === ownTeamId;
            return (
              <Table.Tr
                key={row.team_id}
                bg={own ? 'var(--mantine-color-blue-light)' : undefined}
                style={{
                  borderLeft: `4px solid ${advancing ? 'var(--mantine-color-green-6)' : 'transparent'}`,
                }}
              >
                <Table.Td>{positionLabel(row)}</Table.Td>
                <Table.Td fw={own ? 700 : 500} style={{ overflowWrap: 'anywhere' }}>
                  {row.short_name || row.team_name}
                  {row.short_name && (
                    <Text size="xs" c="dimmed" fw={400}>
                      {row.team_name}
                    </Text>
                  )}
                </Table.Td>
                <Table.Td ta="right">{row.played}</Table.Td>
                <Table.Td ta="right" visibleFrom="sm">
                  {row.wins}
                </Table.Td>
                <Table.Td ta="right" visibleFrom="sm">
                  {row.draws}
                </Table.Td>
                <Table.Td ta="right" visibleFrom="sm">
                  {row.losses}
                </Table.Td>
                <Table.Td ta="right" fw={700}>
                  {row.points}
                </Table.Td>
                <Table.Td ta="right">{formatOka(row.oka)}</Table.Td>
              </Table.Tr>
            );
          })}
        </Table.Tbody>
      </Table>
      <Text size="xs" c="dimmed" mt={4}>
        {t('standings_legend_advancing', { count: group.qualifiers })}
        {markers.has('=') && ` ${t('standings_legend_shared')}`}
        {markers.has('k') && ` ${t('standings_legend_head_to_head')}`}
        {markers.has('*') && ` ${t('standings_legend_admin')}`}
      </Text>
    </>
  );
}
