import { createAxios, handleRequestError } from './adapter';

export async function createStage(tournament_id: number) {
  return createAxios()
    .post(`tournaments/${tournament_id}/stages`)
    .catch((response: any) => handleRequestError(response));
}

export async function updateStage(tournament_id: number, stage_id: number, name: string) {
  return createAxios()
    .put(`tournaments/${tournament_id}/stages/${stage_id}`, { name })
    .catch((response: any) => handleRequestError(response));
}

export async function activateNextStage(
  tournament_id: number,
  direction: string,
  confirm_discard_results: boolean = false,
) {
  return createAxios()
    .post(`tournaments/${tournament_id}/stages/activate`, { direction, confirm_discard_results })
    .catch((response: any) => handleRequestError(response));
}

export async function deleteStage(tournament_id: number, stage_id: number) {
  return createAxios()
    .delete(`tournaments/${tournament_id}/stages/${stage_id}`)
    .catch((response: any) => handleRequestError(response));
}
