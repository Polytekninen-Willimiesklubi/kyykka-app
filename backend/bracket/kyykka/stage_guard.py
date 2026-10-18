"""Guard against silently discarding results when going back to the previous stage (spec 11).

Bracket clears all match scores of the deactivated stage. That must not happen by accident, so
the request has to confirm it explicitly when the stage has recorded results.
"""

from fastapi import HTTPException
from starlette import status

from bracket.models.db.util import StageWithStageItems
from bracket.utils.logging import logger


def count_recorded_results(stage: StageWithStageItems) -> int:
    return sum(
        1
        for stage_item in stage.stage_items
        for round_ in stage_item.rounds
        for match in round_.matches
        if match.stage_item_input1_score != 0 or match.stage_item_input2_score != 0
    )


def ensure_results_discard_confirmed(stage: StageWithStageItems, confirmed: bool) -> None:
    recorded = count_recorded_results(stage)
    if recorded == 0:
        return

    if not confirmed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Going back would discard {recorded} recorded match results. "
                "Confirm with `confirm_discard_results`."
            ),
        )

    # The discarded results are logged per match in the audit log (discard_results_of_stage_items).
    logger.warning(
        f"Stage {stage.id} of tournament {stage.tournament_id} deactivated, "
        f"discarding {recorded} recorded match results"
    )
