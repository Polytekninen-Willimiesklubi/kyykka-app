from fastapi import APIRouter, Depends, HTTPException
from heliclockter import datetime_utc
from pydantic import BaseModel
from starlette import status

from bracket.config import config
from bracket.database import database
from bracket.kyykka.audit import ADMIN, write_audit
from bracket.kyykka.schema import kyykka_tournament_config
from bracket.kyykka.structure import create_kyykka_tournament
from bracket.kyykka.tournament_config import (
    PRESETS,
    KyykkaPreset,
    KyykkaTournamentEstimate,
    KyykkaTournamentSettings,
    KyykkaTournamentStatus,
    PlayoffSeedingMode,
    RegistrationFormat,
    estimate_schedule,
)
from bracket.models.db.user import UserPublic
from bracket.routes.auth import user_authenticated, user_authenticated_for_tournament
from bracket.routes.models import DataResponse, SuccessResponse
from bracket.utils.id_types import TournamentId

router = APIRouter(prefix=config.api_prefix)


class KyykkaTournamentConfig(BaseModel):
    tournament_id: TournamentId
    status: KyykkaTournamentStatus
    team_count: int
    group_count: int
    playoff_qualifiers: int
    playoff_seeding_mode: PlayoffSeedingMode
    field_count: int
    match_duration_min: int
    first_match_start: datetime_utc
    group_to_playoff_break_min: int
    playoff_round_break_min: int
    timezone: str
    registration_format: RegistrationFormat


class KyykkaTournamentCreated(BaseModel):
    tournament_id: TournamentId
    estimate: KyykkaTournamentEstimate


@router.get("/kyykka/presets", response_model=DataResponse[list[KyykkaPreset]])
async def get_presets(
    _: UserPublic = Depends(user_authenticated),
) -> DataResponse[list[KyykkaPreset]]:
    return DataResponse(data=PRESETS)


@router.post("/kyykka/tournaments/preview", response_model=DataResponse[KyykkaTournamentEstimate])
async def preview_tournament(
    settings: KyykkaTournamentSettings,
    _: UserPublic = Depends(user_authenticated),
) -> DataResponse[KyykkaTournamentEstimate]:
    """Match count and estimated end time, shown before the tournament is created."""
    return DataResponse(data=estimate_schedule(settings))


@router.post("/kyykka/tournaments", response_model=DataResponse[KyykkaTournamentCreated])
async def create_tournament(
    settings: KyykkaTournamentSettings,
    user: UserPublic = Depends(user_authenticated),
) -> DataResponse[KyykkaTournamentCreated]:
    tournament_id = await create_kyykka_tournament(settings, user)
    return DataResponse(
        data=KyykkaTournamentCreated(
            tournament_id=tournament_id, estimate=estimate_schedule(settings)
        )
    )


@router.get(
    "/tournaments/{tournament_id}/kyykka/config",
    response_model=DataResponse[KyykkaTournamentConfig],
)
async def get_tournament_config(
    tournament_id: TournamentId,
    _: UserPublic = Depends(user_authenticated_for_tournament),
) -> DataResponse[KyykkaTournamentConfig]:
    row = await database.fetch_one(
        kyykka_tournament_config.select().where(
            kyykka_tournament_config.c.tournament_id == tournament_id
        )
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tournament {tournament_id} has no Kyykkä configuration",
        )
    return DataResponse(data=KyykkaTournamentConfig.model_validate(dict(row._mapping)))


class KyykkaTournamentStatusBody(BaseModel):
    status: KyykkaTournamentStatus


@router.put("/tournaments/{tournament_id}/kyykka/status", response_model=SuccessResponse)
async def update_tournament_status(
    tournament_id: TournamentId,
    body: KyykkaTournamentStatusBody,
    _: UserPublic = Depends(user_authenticated_for_tournament),
) -> SuccessResponse:
    """Draft, running or finished. Players only see running tournaments (spec section 1.2)."""
    async with database.transaction():
        previous = await database.fetch_val(
            """
            SELECT status FROM kyykka_tournament_config
            WHERE tournament_id = :tournament_id FOR UPDATE
            """,
            values={"tournament_id": tournament_id},
        )
        if previous is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Tournament {tournament_id} has no Kyykkä configuration",
            )
        await database.execute(
            """
            UPDATE kyykka_tournament_config SET status = :status
            WHERE tournament_id = :tournament_id
            """,
            values={"status": body.status, "tournament_id": tournament_id},
        )
        if previous != body.status:
            await write_audit(
                tournament_id,
                None,
                ADMIN,
                None,
                "status_changed",
                {"status": previous},
                {"status": body.status},
            )
    return SuccessResponse()


class KyykkaRegistrationFormatBody(BaseModel):
    registration_format: RegistrationFormat


@router.put(
    "/tournaments/{tournament_id}/kyykka/registration_format", response_model=SuccessResponse
)
async def update_registration_format(
    tournament_id: TournamentId,
    body: KyykkaRegistrationFormatBody,
    _: UserPublic = Depends(user_authenticated_for_tournament),
) -> SuccessResponse:
    """How teams sign up (spec section 9). Can only change while the tournament is a draft."""
    async with database.transaction():
        row = await database.fetch_one(
            """
            SELECT status, registration_format FROM kyykka_tournament_config
            WHERE tournament_id = :tournament_id FOR UPDATE
            """,
            values={"tournament_id": tournament_id},
        )
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Tournament {tournament_id} has no Kyykkä configuration",
            )
        if row["registration_format"] == body.registration_format:
            return SuccessResponse()
        if row["status"] != "draft":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="The registration format can only change while the tournament is a draft",
            )
        await database.execute(
            """
            UPDATE kyykka_tournament_config SET registration_format = :registration_format
            WHERE tournament_id = :tournament_id
            """,
            values={
                "registration_format": body.registration_format,
                "tournament_id": tournament_id,
            },
        )
        await write_audit(
            tournament_id,
            None,
            ADMIN,
            None,
            "registration_format_changed",
            {"registration_format": row["registration_format"]},
            {"registration_format": body.registration_format},
        )
    return SuccessResponse()
