import { AxiosError } from 'axios';

import { createAxios, handleRequestError } from './adapter';
import { RegistrationFormat } from './kyykka';

/** Column indexes (0-based) of the header row (bracket/kyykka/team_import.py). */
export interface ColumnMapping {
  team_name_columns: number[];
  short_name_column: number | null;
  captain_column: number | null;
  phone_column: number | null;
}

/** The admin's corrections to one team; a missing field keeps the value from the text. */
export type CandidateEdit = Partial<
  Record<'name' | 'short_name' | 'captain_name' | 'phone', string>
>;
export type CandidateEdits = Record<string, CandidateEdit>;

export type CandidateStatus = 'ok' | 'warning' | 'duplicate' | 'invalid';

export interface ImportCandidate {
  key: string;
  row_number: number;
  name: string;
  short_name: string | null;
  captain_name: string | null;
  phone: string | null;
  status: CandidateStatus;
  issues: string[];
}

export interface ImportPreview {
  registration_format: RegistrationFormat;
  headers: string[];
  mapping: ColumnMapping | null;
  candidates: ImportCandidate[];
  existing_team_count: number;
  team_count: number;
}

/** Error codes of the import endpoints; each has a translation `team_import_error_<code>`. */
export const IMPORT_ERRORS = [
  'import_empty',
  'import_no_rows',
  'import_too_many_rows',
  'import_too_large',
  'import_invalid_mapping',
  'import_outdated',
  'import_nothing_selected',
  'import_too_many_teams',
];

export type ImportOutcome<T> = { data: T; error: null } | { data: null; error: string | null };

function importError<T>(error: AxiosError): ImportOutcome<T> {
  const detail = (error.response?.data as { detail?: unknown } | undefined)?.detail;
  if (typeof detail === 'string' && IMPORT_ERRORS.includes(detail)) {
    return { data: null, error: detail };
  }
  handleRequestError(error);
  return { data: null, error: null };
}

export async function previewImport(
  tournament_id: number,
  text: string,
  mapping: ColumnMapping | null,
  edits: CandidateEdits,
): Promise<ImportOutcome<ImportPreview>> {
  return createAxios()
    .post(`tournaments/${tournament_id}/kyykka/team_import/preview`, { text, mapping, edits })
    .then((response) => ({ data: response.data.data as ImportPreview, error: null }))
    .catch((error: AxiosError) => importError<ImportPreview>(error));
}

export async function importTeams(
  tournament_id: number,
  text: string,
  mapping: ColumnMapping,
  selected: string[],
  allow_duplicates: string[],
  edits: CandidateEdits,
): Promise<ImportOutcome<{ team_names: string[] }>> {
  return createAxios()
    .post(`tournaments/${tournament_id}/kyykka/team_import`, {
      text,
      mapping,
      selected,
      allow_duplicates,
      edits,
    })
    .then((response) => ({ data: response.data.data as { team_names: string[] }, error: null }))
    .catch((error: AxiosError) => importError<{ team_names: string[] }>(error));
}

/**
 * Read a CSV file as text. Google Sheets and "CSV UTF-8" from Excel are UTF-8; plain "CSV"
 * from a Finnish Excel is Windows-1252, which would otherwise break ä and ö.
 */
export async function readCsvFile(file: File): Promise<string> {
  const bytes = await file.arrayBuffer();
  try {
    return new TextDecoder('utf-8', { fatal: true }).decode(bytes);
  } catch {
    return new TextDecoder('windows-1252').decode(bytes);
  }
}
