import useSWR, { SWRResponse } from 'swr';

import { createAxios, fetcher, handleRequestError } from './adapter';

export interface TimetableMatch {
  id: number;
  court_id: number | null;
  start_time: string | null;
  duration_minutes: number;
  phase: number;
  group_name: string;
  round_size: number | null;
  sides: { name: string | null; slot: number | null }[];
  played: boolean;
}

export interface TimetableWarning {
  type: 'team_overlap' | 'field_overlap' | 'phase_too_early';
  match_ids: number[];
}

export interface Timetable {
  courts: { id: number; name: string }[];
  matches: TimetableMatch[];
  warnings: TimetableWarning[];
}

export function getTimetable(tournament_id: number): SWRResponse<{ data: Timetable }> {
  return useSWR(`tournaments/${tournament_id}/kyykka/timetable`, fetcher);
}

export async function moveMatch(
  tournament_id: number,
  match_id: number,
  court_id: number,
  start_time: string,
) {
  return createAxios()
    .post(`tournaments/${tournament_id}/kyykka/timetable/move`, { match_id, court_id, start_time })
    .catch((response: any) => handleRequestError(response));
}

export async function swapMatches(
  tournament_id: number,
  first_match_id: number,
  second_match_id: number,
) {
  return createAxios()
    .post(`tournaments/${tournament_id}/kyykka/timetable/swap`, { first_match_id, second_match_id })
    .catch((response: any) => handleRequestError(response));
}
