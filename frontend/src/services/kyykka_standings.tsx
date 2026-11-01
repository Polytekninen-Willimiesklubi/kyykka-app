import useSWR, { SWRResponse } from 'swr';

import { createAxios, fetcher, handleRequestError } from './adapter';

/** Group standings (spec section 6), computed on the server (bracket/kyykka/standings.py). */
export type DecidedBy = 'points' | 'head_to_head' | 'oka' | 'admin';
export type GroupStatus = 'in_progress' | 'complete' | 'needs_admin_decision';

export interface StandingRow {
  team_id: number;
  team_name: string;
  short_name: string | null;
  position: number;
  shared: boolean;
  played: number;
  wins: number;
  draws: number;
  losses: number;
  points: number;
  game_points: number;
  oka: number | null;
  decided_by: DecidedBy;
}

export interface GroupStanding {
  stage_item_id: number;
  name: string;
  status: GroupStatus;
  qualifiers: number;
  unfinished_matches: number;
  rows: StandingRow[];
  ties_to_decide: number[][];
}

export function getKyykkaStandings(tournament_id: number): SWRResponse<{ data: GroupStanding[] }> {
  return useSWR(`tournaments/${tournament_id}/kyykka/standings`, fetcher, {
    refreshInterval: 30_000,
  });
}

/** The admin orders the teams of an unresolved tie, best first. */
export async function decideTie(tournament_id: number, stage_item_id: number, team_ids: number[]) {
  return createAxios()
    .put(`tournaments/${tournament_id}/kyykka/standings/${stage_item_id}/decision`, { team_ids })
    .catch((response: any) => handleRequestError(response));
}

/** OKA with two decimals and a decimal comma, e.g. 23,33. */
export function formatOka(oka: number | null): string {
  return oka == null ? '–' : oka.toFixed(2).replace('.', ',');
}
