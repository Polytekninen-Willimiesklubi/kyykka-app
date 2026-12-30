import axios, { AxiosError } from 'axios';
import dayjs from 'dayjs';
import timezone from 'dayjs/plugin/timezone';
import utc from 'dayjs/plugin/utc';
import useSWR, { SWRResponse } from 'swr';

import { getBaseApiUrl } from './adapter';
import { GroupStanding } from './kyykka_standings';

dayjs.extend(utc);
dayjs.extend(timezone);

// Times are stored in UTC and shown in Finnish time (CLAUDE.md, spec section 4).
const DISPLAY_TIMEZONE = 'Europe/Helsinki';
const TEAM_SESSION_KEY = 'kyykka_team_session';

export interface PublicTournament {
  id: number;
  name: string;
}

export interface TeamSession {
  access_token: string;
  tournament_id: number;
  tournament_name: string;
  team_id: number;
  team_name: string;
}

export type MatchKind = 'group' | 'playoff' | 'final';
export type ResultState = 'scheduled' | 'awaiting_confirmation' | 'disputed' | 'final';

export interface ExtraRound {
  home_points: number;
  away_points: number;
}

export interface KyykkaResult {
  home_r1: number;
  home_r2: number;
  away_r1: number;
  away_r2: number;
  tiebreak_home?: 0 | 1 | null;
  tiebreak_away?: 0 | 1 | null;
  extra_rounds?: ExtraRound[];
}

export interface TeamMatch {
  match_id: number;
  stage_name: string;
  stage_item_name: string;
  round_name: string;
  is_home: boolean;
  opponent_name: string | null;
  opponent_full_name: string | null;
  court_name: string | null;
  start_time: string | null;
  kind: MatchKind;
  result_state: ResultState;
  result_version: number;
  result: KyykkaResult | null;
  dispute_comment: string | null;
}

export interface TeamView {
  tournament_id: number;
  tournament_name: string;
  team_id: number;
  team_name: string;
  suggest_pin_change: boolean;
  matches: TeamMatch[];
}

export type TeamLoginResult = 'ok' | 'wrong_pin' | 'too_many_attempts' | 'error';

export function formatMatchTime(value: string) {
  return dayjs(value).tz(DISPLAY_TIMEZONE).format('dd D.M. [klo] H.mm');
}

// The team session lives in its own key, separate from the organizers' admin login.
export function getTeamSession(): TeamSession | null {
  try {
    const stored = localStorage.getItem(TEAM_SESSION_KEY);
    return stored == null ? null : JSON.parse(stored);
  } catch {
    return null;
  }
}

export function clearTeamSession() {
  try {
    localStorage.removeItem(TEAM_SESSION_KEY);
  } catch {
    // Storage unavailable: nothing to clear.
  }
}

function teamAxios() {
  const session = getTeamSession();
  return axios.create({
    baseURL: getBaseApiUrl(),
    headers: {
      Accept: 'application/json',
      ...(session != null ? { Authorization: `Bearer ${session.access_token}` } : {}),
    },
  });
}

const publicFetcher = (url: string) =>
  teamAxios()
    .get(url)
    .then((res) => res.data);

export function getRunningTournaments(): SWRResponse<{ data: PublicTournament[] }> {
  return useSWR('kyykka/public/tournaments', publicFetcher);
}

export function getTeamView(): SWRResponse<{ data: TeamView }, AxiosError> {
  return useSWR(getTeamSession() == null ? null : 'kyykka/team/me', publicFetcher, {
    refreshInterval: 30_000,
  });
}

export type BoardWinner = 'home' | 'away' | 'draw';

export interface BoardSide {
  team_name: string | null;
  projected: boolean;
  group_name: string | null;
  group_position: number | null;
  from_match_id: number | null;
}

export interface BoardMatch {
  match_id: number;
  court_name: string | null;
  start_time: string | null;
  home: BoardSide;
  away: BoardSide;
  home_points: number | null;
  away_points: number | null;
  winner: BoardWinner | null;
  decided_by_tiebreak: boolean;
}

export interface Board {
  tournament_name: string;
  groups: { standing: GroupStanding; matches: BoardMatch[] }[];
  playoff_rounds: { matches: BoardMatch[] }[];
}

/** The public results board (no login); refreshed every 30 seconds. */
export function getPublicBoard(tournamentId: number): SWRResponse<{ data: Board }, AxiosError> {
  return useSWR(`kyykka/public/tournaments/${tournamentId}/board`, publicFetcher, {
    refreshInterval: 30_000,
  });
}

/** All groups of the team's own series. */
export function getTeamStandings(): SWRResponse<
  { data: { team_id: number; groups: GroupStanding[] } },
  AxiosError
> {
  return useSWR(getTeamSession() == null ? null : 'kyykka/team/standings', publicFetcher, {
    refreshInterval: 30_000,
  });
}

export interface LoginTeam {
  team_id: number;
  team_name: string;
  short_name: string | null;
}

export function getLoginTeams(tournamentId: number): SWRResponse<{ data: LoginTeam[] }> {
  return useSWR(`kyykka/public/tournaments/${tournamentId}/teams`, publicFetcher);
}

/** Change the own team's PIN, or keep it (null). Either way it is not suggested again. */
export async function saveTeamPin(pin: string | null): Promise<boolean> {
  try {
    if (pin == null) await teamAxios().post('kyykka/team/pin/keep');
    else await teamAxios().put('kyykka/team/pin', { pin });
    return true;
  } catch {
    return false;
  }
}

export async function loginWithPin(
  tournamentId: number,
  teamId: number,
  pin: string,
): Promise<TeamLoginResult> {
  try {
    const response = await teamAxios().post('kyykka/team/login', {
      tournament_id: tournamentId,
      team_id: teamId,
      pin,
    });
    localStorage.setItem(TEAM_SESSION_KEY, JSON.stringify(response.data.data));
    return 'ok';
  } catch (error) {
    const status = (error as AxiosError).response?.status;
    if (status === 401 || status === 422) return 'wrong_pin';
    if (status === 429) return 'too_many_attempts';
    return 'error';
  }
}

export type ResultActionOutcome =
  | { ok: true; match: TeamMatch }
  | {
      ok: false;
      reason: 'network' | 'changed' | 'locked' | 'invalid' | 'rate_limited' | 'error';
      detail?: string;
    };

async function resultAction(path: string, body: object): Promise<ResultActionOutcome> {
  try {
    const response = await teamAxios().post(path, body);
    return { ok: true, match: response.data.data };
  } catch (error) {
    const response = (error as AxiosError<{ detail?: unknown }>).response;
    if (response == null) return { ok: false, reason: 'network' };
    const detail = typeof response.data?.detail === 'string' ? response.data.detail : undefined;
    if (response.status === 409) {
      return { ok: false, reason: detail?.includes('changed') ? 'changed' : 'locked', detail };
    }
    if (response.status === 400 || response.status === 422)
      return { ok: false, reason: 'invalid', detail };
    if (response.status === 429) return { ok: false, reason: 'rate_limited' };
    return { ok: false, reason: 'error', detail };
  }
}

/** The idempotency key is kept for retries of the same numbers, so a retry is stored once. */
export function submitResult(matchId: number, result: KyykkaResult, idempotencyKey: string) {
  return resultAction(`kyykka/team/matches/${matchId}/result`, {
    result,
    idempotency_key: idempotencyKey,
  });
}

export function confirmResult(matchId: number, version: number) {
  return resultAction(`kyykka/team/matches/${matchId}/confirm`, { version });
}

export function disputeResult(matchId: number, version: number, comment: string) {
  return resultAction(`kyykka/team/matches/${matchId}/dispute`, { version, comment });
}

export function newIdempotencyKey() {
  // crypto.randomUUID needs a secure context; getRandomValues also works over plain http
  // (e.g. testing on a phone in the local network).
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
}

/** Staging marks itself as a test environment (TEST_ENVIRONMENT on the backend). */
export function getEnvironment(): SWRResponse<{ data: { test_environment: boolean } }> {
  return useSWR('kyykka/public/environment', publicFetcher, {
    revalidateOnFocus: false,
    revalidateIfStale: false,
  });
}
