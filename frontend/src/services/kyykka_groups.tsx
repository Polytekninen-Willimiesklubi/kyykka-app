import useSWR, { SWRResponse } from 'swr';

import { createAxios, fetcher, handleRequestError } from './adapter';

export interface GroupSlot {
  input_id: number;
  slot: number;
  team_id: number | null;
  team_name: string | null;
}

export interface GroupDraw {
  groups: { stage_item_id: number; name: string; slots: GroupSlot[] }[];
  unplaced: { team_id: number; team_name: string }[];
  locked: boolean;
}

export function getGroupDraw(tournament_id: number): SWRResponse<{ data: GroupDraw }> {
  return useSWR(`tournaments/${tournament_id}/kyykka/groups`, fetcher);
}

export async function drawGroups(tournament_id: number) {
  return createAxios()
    .post(`tournaments/${tournament_id}/kyykka/groups/draw`)
    .catch((response: any) => handleRequestError(response));
}

export async function swapGroupSlots(
  tournament_id: number,
  first_input_id: number,
  second_input_id: number,
) {
  return createAxios()
    .post(`tournaments/${tournament_id}/kyykka/groups/swap`, { first_input_id, second_input_id })
    .catch((response: any) => handleRequestError(response));
}
