// Same rules as the backend (bracket/kyykka/results.py), so the form can show them right away.
import { ExtraRound, KyykkaResult, MatchKind } from './kyykka_team';

export const ROUND_START_POINTS = 80;
export const SCORE_MIN = -999;
export const SCORE_MAX = 999;

export type Outcome = 'home' | 'away' | 'draw';

export function totals(result: KyykkaResult): { home: number; away: number } {
  const extra = result.extra_rounds ?? [];
  return {
    home: result.home_r1 + result.home_r2 + extra.reduce((sum, r) => sum + r.home_points, 0),
    away: result.away_r1 + result.away_r2 + extra.reduce((sum, r) => sum + r.away_points, 0),
  };
}

export function baseTied(result: KyykkaResult) {
  return result.home_r1 + result.home_r2 === result.away_r1 + result.away_r2;
}

/** Extra rounds of a final until the totals differ; returns how many rows the form needs. */
export function extraRoundsNeeded(result: KyykkaResult, rounds: ExtraRound[]): number {
  let home = result.home_r1 + result.home_r2;
  let away = result.away_r1 + result.away_r2;
  let needed = 0;
  while (home === away) {
    needed += 1;
    const round = rounds[needed - 1];
    if (round == null) break;
    home += round.home_points;
    away += round.away_points;
  }
  return needed;
}

export function outcome(result: KyykkaResult, kind: MatchKind): Outcome | null {
  const { home, away } = totals(result);
  if (home < away) return 'home';
  if (away < home) return 'away';
  if (kind === 'group') return 'draw';
  if (kind === 'playoff' && result.tiebreak_home != null) {
    return result.tiebreak_home === 1 ? 'home' : 'away';
  }
  return null; // Not decided yet.
}

export function parseScore(value: string): number | null {
  if (!/^-?\d{1,3}$/.test(value.trim())) return null;
  const score = Number(value.trim());
  return score >= SCORE_MIN && score <= SCORE_MAX ? score : null;
}
