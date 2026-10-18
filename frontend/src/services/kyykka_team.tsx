import axios, { AxiosError } from 'axios';
import dayjs from 'dayjs';
import timezone from 'dayjs/plugin/timezone';
import utc from 'dayjs/plugin/utc';
import useSWR, { SWRResponse } from 'swr';

import { getBaseApiUrl } from './adapter';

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

export interface TeamMatch {
  match_id: number;
  stage_name: string;
  stage_item_name: string;
  round_name: string;
  is_home: boolean;
  opponent_name: string | null;
  court_name: string | null;
  start_time: string | null;
}

export interface TeamView {
  tournament_id: number;
  tournament_name: string;
  team_id: number;
  team_name: string;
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

export async function loginWithPin(tournamentId: number, pin: string): Promise<TeamLoginResult> {
  try {
    const response = await teamAxios().post('kyykka/team/login', {
      tournament_id: tournamentId,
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
