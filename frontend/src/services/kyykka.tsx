import { Dayjs } from 'dayjs';
import useSWR, { SWRResponse } from 'swr';

import { createAxios, fetcher, handleRequestError } from './adapter';

export const PLAYOFF_SIZES = [2, 4, 8, 16, 32];

export interface KyykkaPreset {
  key: string;
  label: string;
  team_count: number;
  group_count: number;
  playoff_qualifiers: number;
}

export interface KyykkaTournamentSettings {
  name: string;
  team_count: number;
  group_count: number;
  playoff_qualifiers: number;
  field_count: number;
  match_duration_min: number;
  first_match_start: Dayjs;
  group_to_playoff_break_min: number;
  playoff_round_break_min: number;
}

export interface KyykkaTournamentEstimate {
  group_sizes: number[];
  group_match_count: number;
  playoff_match_count: number;
  total_match_count: number;
  group_stage_end: string;
  playoff_start: string;
  estimated_end: string;
}

interface KyykkaTournamentCreated {
  tournament_id: number;
  estimate: KyykkaTournamentEstimate;
}

/**
 * Same structure rules as the backend (bracket/kyykka/tournament_config.py), so the form can
 * show them right away. Returns a translation key, or null when the structure is valid.
 */
export function validateKyykkaStructure(
  team_count: number,
  group_count: number,
  playoff_qualifiers: number,
): string | null {
  if (Math.floor(team_count / group_count) < 2) return 'kyykka_validation_min_two_per_group';
  if (playoff_qualifiers > team_count) return 'kyykka_validation_qualifiers_exceed_teams';
  if (playoff_qualifiers % group_count !== 0) return 'kyykka_validation_qualifiers_divide';
  return null;
}

function toRequestBody(settings: KyykkaTournamentSettings) {
  return { ...settings, first_match_start: settings.first_match_start.toISOString() };
}

export function getKyykkaPresets(): SWRResponse<{ data: KyykkaPreset[] }> {
  return useSWR('kyykka/presets', fetcher);
}

export async function previewKyykkaTournament(
  settings: KyykkaTournamentSettings,
): Promise<KyykkaTournamentEstimate | null> {
  try {
    const response = await createAxios().post(
      'kyykka/tournaments/preview',
      toRequestBody(settings),
    );
    return response.data.data;
  } catch {
    // The form shows its own validation messages; a failed preview just hides the estimate.
    return null;
  }
}

export async function createKyykkaTournament(
  settings: KyykkaTournamentSettings,
): Promise<KyykkaTournamentCreated | null> {
  return createAxios()
    .post('kyykka/tournaments', toRequestBody(settings))
    .then((response) => response.data.data)
    .catch((response: any) => {
      handleRequestError(response);
      return null;
    });
}
