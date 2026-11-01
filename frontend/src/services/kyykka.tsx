import { Dayjs } from 'dayjs';
import useSWR, { SWRResponse } from 'swr';

import { createAxios, fetcher, handleRequestError } from './adapter';
import { KyykkaResult, MatchKind, ResultState } from './kyykka_team';

export const PLAYOFF_SIZES = [2, 4, 8, 16, 32];

/** How teams sign up: one team per sign-up, or a contact person signs up several (spec 9). */
export type RegistrationFormat = 'single_team' | 'multi_team';
export const REGISTRATION_FORMATS: RegistrationFormat[] = ['single_team', 'multi_team'];

export interface KyykkaPreset {
  key: string;
  label: string;
  team_count: number;
  group_count: number;
  playoff_qualifiers: number;
  registration_format: RegistrationFormat;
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
  registration_format: RegistrationFormat;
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

export type KyykkaTournamentStatus = 'draft' | 'running' | 'finished';

export interface TeamProfile {
  short_name: string | null;
  captain_name: string | null;
  phone: string | null;
}

/** A row of the admin's team list: PIN and the admin-only team details. */
export interface TeamPin extends TeamProfile {
  team_id: number;
  team_name: string;
  pin: string | null;
}

/** A PIN in two groups of three, e.g. "229 747": easier to read aloud and type. */
export function formatPin(pin: string): string {
  return pin.length === 6 ? `${pin.slice(0, 3)} ${pin.slice(3)}` : pin;
}

/** Same rule as the backend (bracket/kyykka/team_profile.py). */
export function isValidPhone(phone: string): boolean {
  const value = phone.trim();
  return value === '' || (/^\+?[0-9(][0-9 ()-]*$/.test(value) && /[0-9]/.test(value));
}

export function getTeamPins(tournament_id: number): SWRResponse<{ data: TeamPin[] }> {
  return useSWR(`tournaments/${tournament_id}/kyykka/team_pins`, fetcher);
}

export async function generateMissingPins(tournament_id: number) {
  return createAxios()
    .post(`tournaments/${tournament_id}/kyykka/team_pins/generate`)
    .catch((response: any) => handleRequestError(response));
}

export async function regenerateTeamPin(tournament_id: number, team_id: number) {
  return createAxios()
    .post(`tournaments/${tournament_id}/kyykka/teams/${team_id}/pin`)
    .catch((response: any) => handleRequestError(response));
}

export async function updateTeamProfile(
  tournament_id: number,
  team_id: number,
  profile: TeamProfile,
) {
  return createAxios()
    .put(`tournaments/${tournament_id}/kyykka/teams/${team_id}/profile`, profile)
    .catch((response: any) => handleRequestError(response));
}

export function getKyykkaConfig(tournament_id: number): SWRResponse<{
  data: { status: KyykkaTournamentStatus; registration_format: RegistrationFormat };
}> {
  return useSWR(`tournaments/${tournament_id}/kyykka/config`, fetcher);
}

export async function updateRegistrationFormat(
  tournament_id: number,
  registration_format: RegistrationFormat,
) {
  return createAxios()
    .put(`tournaments/${tournament_id}/kyykka/registration_format`, { registration_format })
    .catch((response: any) => handleRequestError(response));
}

export async function updateKyykkaStatus(tournament_id: number, status: KyykkaTournamentStatus) {
  return createAxios()
    .put(`tournaments/${tournament_id}/kyykka/status`, { status })
    .catch((response: any) => handleRequestError(response));
}

/** Who to call about a match; admin only. */
export interface TeamContact {
  captain_name: string | null;
  phone: string | null;
}

export interface AdminMatch {
  match_id: number;
  stage_name: string;
  stage_item_name: string;
  round_name: string;
  kind: MatchKind;
  home_team_name: string | null;
  away_team_name: string | null;
  court_name: string | null;
  start_time: string | null;
  result_state: ResultState;
  result_version: number;
  result: KyykkaResult | null;
  dispute_comment: string | null;
  home_contact: TeamContact | null;
  away_contact: TeamContact | null;
}

export function getKyykkaAdminMatches(tournament_id: number): SWRResponse<{ data: AdminMatch[] }> {
  return useSWR(`tournaments/${tournament_id}/kyykka/matches`, fetcher, {
    refreshInterval: 15_000,
  });
}

/** The admin sets the final result, e.g. to resolve a dispute (spec section 5). */
export async function adminSetResult(
  tournament_id: number,
  match_id: number,
  result: KyykkaResult,
) {
  return createAxios()
    .put(`tournaments/${tournament_id}/kyykka/matches/${match_id}/result`, { result })
    .catch((response: any) => handleRequestError(response));
}

export interface AuditEntry {
  id: number;
  created: string;
  actor_type: 'admin' | 'team';
  actor_name: string | null;
  action: string;
  match_id: number | null;
  match_label: string | null;
  before: any;
  after: any;
}

/** The audit log, newest first; with a match id only that match's history (spec section 4). */
export function getKyykkaAudit(
  tournament_id: number,
  match_id: number | null = null,
): SWRResponse<{ data: AuditEntry[] }> {
  const query = match_id != null ? `?match_id=${match_id}` : '';
  return useSWR(`tournaments/${tournament_id}/kyykka/audit${query}`, fetcher);
}
