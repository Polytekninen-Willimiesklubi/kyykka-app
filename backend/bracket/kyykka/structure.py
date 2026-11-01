"""Create a Kyykkä tournament with its whole structure in one transaction.

Uses Bracket's own building blocks (tournament, ranking, courts, stages, stage items, rounds and
matches), so Bracket's engine generates the round robin groups and the playoff tree.
Group slots stay empty (teams are imported later) and so do playoff slots (manual seeding).
"""

from decimal import Decimal

from heliclockter import datetime_utc

from bracket.database import database
from bracket.kyykka.audit import ADMIN, write_audit
from bracket.kyykka.club import get_or_create_powi_club
from bracket.kyykka.schema import kyykka_tournament_config
from bracket.kyykka.tournament_config import (
    TIMEZONE,
    KyykkaTournamentSettings,
    group_name,
    split_into_groups,
)
from bracket.logic.scheduling.builder import build_matches_for_stage_item
from bracket.logic.subscriptions import check_requirement
from bracket.models.db.court import CourtToInsert
from bracket.models.db.ranking import RankingCreateBody
from bracket.models.db.stage import StageInsertable
from bracket.models.db.stage_item import StageItemCreateBody, StageType
from bracket.models.db.tournament import TournamentBody
from bracket.models.db.user import UserPublic
from bracket.schema import courts, stages
from bracket.sql.rankings import sql_create_ranking
from bracket.sql.stage_items import sql_create_stage_item_with_empty_inputs
from bracket.sql.tournaments import sql_create_tournament, sql_get_tournaments
from bracket.utils.id_types import RankingId, StageId, StageItemId, TournamentId

GROUP_STAGE_NAME = "Lohkovaihe"
PLAYOFF_STAGE_NAME = "Pudotuspelit"
PLAYOFF_STAGE_ITEM_NAME = "Pudotuspelit"


async def _create_stage(tournament_id: TournamentId, name: str) -> StageId:
    stage = StageInsertable(
        tournament_id=tournament_id, name=name, created=datetime_utc.now(), is_active=False
    )
    return StageId(await database.execute(stages.insert(), values=stage.model_dump()))


async def _balance_home_and_away(stage_item_id: StageItemId) -> None:
    """
    Make the home team (stage item input 1) follow `home_slot` in a round robin group.

    Bracket's round robin makes the first team of a group input 1 in all its matches, so the
    inputs (and their per-input fields) are swapped where needed.
    """
    await database.execute(
        """
        UPDATE matches
        SET stage_item_input1_id = matches.stage_item_input2_id,
            stage_item_input2_id = matches.stage_item_input1_id,
            stage_item_input1_score = matches.stage_item_input2_score,
            stage_item_input2_score = matches.stage_item_input1_score,
            stage_item_input1_conflict = matches.stage_item_input2_conflict,
            stage_item_input2_conflict = matches.stage_item_input1_conflict
        FROM rounds, stage_item_inputs first_input, stage_item_inputs second_input
        WHERE rounds.id = matches.round_id
            AND rounds.stage_item_id = :stage_item_id
            AND first_input.id = matches.stage_item_input1_id
            AND second_input.id = matches.stage_item_input2_id
            AND first_input.slot <> CASE
                WHEN (first_input.slot + second_input.slot) % 2 = 1
                THEN LEAST(first_input.slot, second_input.slot)
                ELSE GREATEST(first_input.slot, second_input.slot)
            END
        """,
        values={"stage_item_id": stage_item_id},
    )


async def create_kyykka_tournament(
    settings: KyykkaTournamentSettings, user: UserPublic
) -> TournamentId:
    club = await get_or_create_powi_club(user.id)
    check_requirement(await sql_get_tournaments((club.id,)), user, "max_tournaments")

    async with database.transaction():
        tournament_id = await sql_create_tournament(
            TournamentBody(
                club_id=club.id,
                name=settings.name,
                start_time=settings.first_match_start,
                dashboard_public=True,
                dashboard_endpoint=None,
                players_can_be_in_multiple_teams=False,
                auto_assign_courts=False,
                duration_minutes=settings.match_duration_min,
                margin_minutes=0,
            )
        )
        await database.execute(
            kyykka_tournament_config.insert(),
            values={
                "tournament_id": tournament_id,
                "status": "draft",
                "team_count": settings.team_count,
                "group_count": settings.group_count,
                "playoff_qualifiers": settings.playoff_qualifiers,
                "playoff_seeding_mode": settings.playoff_seeding_mode,
                "field_count": settings.field_count,
                "match_duration_min": settings.match_duration_min,
                "first_match_start": settings.first_match_start,
                "group_to_playoff_break_min": settings.group_to_playoff_break_min,
                "playoff_round_break_min": settings.playoff_round_break_min,
                "timezone": TIMEZONE,
                "registration_format": settings.registration_format,
            },
        )

        # Group stage points: win 2, draw 1, loss 0 (spec section 3.4).
        await sql_create_ranking(
            tournament_id,
            RankingCreateBody(
                win_points=Decimal(2),
                draw_points=Decimal(1),
                loss_points=Decimal(0),
                add_score_points=False,
            ),
            position=0,
        )
        ranking_id = RankingId(
            await database.fetch_val(
                "SELECT id FROM rankings WHERE tournament_id = :tournament_id",
                values={"tournament_id": tournament_id},
            )
        )

        for i in range(settings.field_count):
            await database.execute(
                courts.insert(),
                values=CourtToInsert(
                    name=f"Kenttä {i + 1}", created=datetime_utc.now(), tournament_id=tournament_id
                ).model_dump(),
            )

        group_stage_id = await _create_stage(tournament_id, GROUP_STAGE_NAME)
        for i, size in enumerate(split_into_groups(settings.team_count, settings.group_count)):
            group = await sql_create_stage_item_with_empty_inputs(
                tournament_id,
                StageItemCreateBody(
                    stage_id=group_stage_id,
                    name=group_name(i),
                    type=StageType.ROUND_ROBIN,
                    team_count=size,
                    ranking_id=ranking_id,
                ),
            )
            await build_matches_for_stage_item(group, tournament_id)
            await _balance_home_and_away(group.id)

        playoff_stage_id = await _create_stage(tournament_id, PLAYOFF_STAGE_NAME)
        playoff = await sql_create_stage_item_with_empty_inputs(
            tournament_id,
            StageItemCreateBody(
                stage_id=playoff_stage_id,
                name=PLAYOFF_STAGE_ITEM_NAME,
                type=StageType.SINGLE_ELIMINATION,
                team_count=settings.playoff_qualifiers,
                ranking_id=ranking_id,
            ),
        )
        await build_matches_for_stage_item(playoff, tournament_id)

        await write_audit(
            tournament_id,
            None,
            ADMIN,
            None,
            "tournament_created",
            None,
            settings.model_dump(mode="json"),
        )

    return tournament_id
