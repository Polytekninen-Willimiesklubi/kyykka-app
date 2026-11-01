// Players use the front page, organizers the /admin pages (spec section 0).
export const PLAYER_HOME = '/';
export const ADMIN_HOME = '/admin';
export const ADMIN_LOGIN = '/admin/login';

export function seriesLoginPath(tournamentId: number) {
  return `/sarja/${tournamentId}`;
}

export function boardPath(tournamentId: number) {
  return `/sarja/${tournamentId}/taulu`;
}

export const TEAM_PAGE = '/joukkue';

export function teamMatchPath(matchId: number) {
  return `/joukkue/ottelu/${matchId}`;
}
