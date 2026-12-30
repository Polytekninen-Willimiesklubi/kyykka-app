"""Team access routes: public series list, PIN login, the team's own view and PIN admin."""

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from starlette import status

from bracket.config import config
from bracket.database import database
from bracket.kyykka.audit import ADMIN, TEAM, write_audit
from bracket.kyykka.board import Board, get_board
from bracket.kyykka.rate_limit import (
    TEAM_LOGIN_LIMIT,
    check_rate_limit,
    get_client_ip,
    record_failure,
)
from bracket.kyykka.team_access import (
    LoginTeam,
    TeamLogin,
    TeamMatch,
    TeamPin,
    TeamSession,
    change_own_pin,
    generate_missing_pins,
    get_login_teams,
    get_team_matches,
    get_team_pins,
    is_pin_change_suggested,
    keep_pin,
    login_with_pin,
    regenerate_pin,
    team_authenticated,
)
from bracket.kyykka.team_profile import (
    TeamProfile,
    changed_fields,
    get_team_profile,
    save_team_profile,
)
from bracket.models.db.team import Team
from bracket.models.db.user import UserPublic
from bracket.routes.auth import user_authenticated_for_tournament
from bracket.routes.models import DataResponse, SuccessResponse
from bracket.routes.util import team_dependency
from bracket.utils.errors import UniqueIndex, check_unique_constraint_violation
from bracket.utils.id_types import TeamId, TournamentId

router = APIRouter(prefix=config.api_prefix)

# Two admins generating PINs at the same moment can collide; report it instead of a 500.
PIN_CONSTRAINTS = {
    UniqueIndex.kyykka_team_access_team_id_key,
}


class PublicTournament(BaseModel):
    id: TournamentId
    name: str


class TeamLoginBody(BaseModel):
    tournament_id: TournamentId
    team_id: TeamId
    pin: str = Field(pattern=r"^\d{6}$")


class NewPinBody(BaseModel):
    pin: str = Field(pattern=r"^\d{6}$")


class TeamView(BaseModel):
    tournament_id: TournamentId
    tournament_name: str
    team_id: TeamId
    team_name: str
    suggest_pin_change: bool
    matches: list[TeamMatch]


@router.get("/kyykka/public/tournaments", response_model=DataResponse[list[PublicTournament]])
async def get_running_tournaments() -> DataResponse[list[PublicTournament]]:
    """Series a player can pick on the front page: only running tournaments (spec 1.2)."""
    rows = await database.fetch_all(
        """
        SELECT tournaments.id, tournaments.name
        FROM tournaments
        JOIN kyykka_tournament_config config ON config.tournament_id = tournaments.id
        WHERE config.status = 'running'
        ORDER BY tournaments.name, tournaments.id
        """
    )
    return DataResponse(data=[PublicTournament.model_validate(dict(r._mapping)) for r in rows])


@router.get("/kyykka/public/tournaments/{tournament_id}/board", response_model=DataResponse[Board])
async def get_public_board(tournament_id: TournamentId) -> DataResponse[Board]:
    """Public results board of a running or finished series; no login (spec section 10)."""
    return DataResponse(data=await get_board(tournament_id))


@router.get(
    "/kyykka/public/tournaments/{tournament_id}/teams",
    response_model=DataResponse[list[LoginTeam]],
)
async def get_teams_for_login(tournament_id: TournamentId) -> DataResponse[list[LoginTeam]]:
    teams = await get_login_teams(tournament_id)
    if teams is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Series not found")
    return DataResponse(data=teams)


@router.post("/kyykka/team/login", response_model=DataResponse[TeamLogin])
async def team_login(body: TeamLoginBody, request: Request) -> DataResponse[TeamLogin]:
    client_ip = get_client_ip(request)
    await check_rate_limit(TEAM_LOGIN_LIMIT, client_ip)

    login = await login_with_pin(body.tournament_id, body.team_id, body.pin)
    if login is None:
        await record_failure(TEAM_LOGIN_LIMIT, client_ip)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid PIN")
    return DataResponse(data=login)


@router.get("/kyykka/team/me", response_model=DataResponse[TeamView])
async def get_team_view(
    session: TeamSession = Depends(team_authenticated),
) -> DataResponse[TeamView]:
    row = await database.fetch_one(
        """
        SELECT teams.name AS team_name, tournaments.name AS tournament_name
        FROM teams JOIN tournaments ON tournaments.id = teams.tournament_id
        WHERE teams.id = :team_id AND teams.tournament_id = :tournament_id
        """,
        values={"team_id": session.team_id, "tournament_id": session.tournament_id},
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Team not found")
    return DataResponse(
        data=TeamView(
            tournament_id=session.tournament_id,
            tournament_name=row["tournament_name"],
            team_id=session.team_id,
            team_name=row["team_name"],
            suggest_pin_change=await is_pin_change_suggested(session.team_id),
            matches=await get_team_matches(session.tournament_id, session.team_id),
        )
    )


@router.put("/kyykka/team/pin", response_model=SuccessResponse)
async def change_team_pin(
    body: NewPinBody, session: TeamSession = Depends(team_authenticated)
) -> SuccessResponse:
    async with database.transaction():
        await change_own_pin(session.team_id, body.pin)
        team_name = await database.fetch_val(
            "SELECT name FROM teams WHERE id = :team_id", values={"team_id": session.team_id}
        )
        # The log records that the PIN changed, not the PIN.
        await write_audit(
            session.tournament_id,
            None,
            TEAM,
            session.team_id,
            "team_pin_changed",
            None,
            {"team_id": session.team_id, "team_name": team_name},
        )
    return SuccessResponse()


@router.post("/kyykka/team/pin/keep", response_model=SuccessResponse)
async def keep_team_pin(session: TeamSession = Depends(team_authenticated)) -> SuccessResponse:
    await keep_pin(session.team_id)
    return SuccessResponse()


@router.get(
    "/tournaments/{tournament_id}/kyykka/team_pins", response_model=DataResponse[list[TeamPin]]
)
async def get_pins(
    tournament_id: TournamentId,
    _: UserPublic = Depends(user_authenticated_for_tournament),
) -> DataResponse[list[TeamPin]]:
    return DataResponse(data=await get_team_pins(tournament_id))


@router.post(
    "/tournaments/{tournament_id}/kyykka/team_pins/generate",
    response_model=DataResponse[list[TeamPin]],
)
async def generate_pins(
    tournament_id: TournamentId,
    _: UserPublic = Depends(user_authenticated_for_tournament),
) -> DataResponse[list[TeamPin]]:
    before = await get_team_pins(tournament_id)
    with check_unique_constraint_violation(PIN_CONSTRAINTS):
        after = await generate_missing_pins(tournament_id)
    # The log records which teams got a PIN, not the PINs themselves.
    had_pin = {team.team_id for team in before if team.pin is not None}
    new_teams = [team.team_name for team in after if team.pin and team.team_id not in had_pin]
    if new_teams:
        await write_audit(
            tournament_id, None, ADMIN, None, "pins_generated", None, {"team_names": new_teams}
        )
    return DataResponse(data=after)


@router.post(
    "/tournaments/{tournament_id}/kyykka/teams/{team_id}/pin",
    response_model=DataResponse[TeamPin],
)
async def regenerate_team_pin(
    tournament_id: TournamentId,
    _: UserPublic = Depends(user_authenticated_for_tournament),
    team: Team = Depends(team_dependency),
) -> DataResponse[TeamPin]:
    with check_unique_constraint_violation(PIN_CONSTRAINTS):
        pin = await regenerate_pin(tournament_id, team.id)
    await write_audit(
        tournament_id,
        None,
        ADMIN,
        None,
        "pin_regenerated",
        None,
        {"team_id": team.id, "team_name": team.name},
    )
    return DataResponse(data=TeamPin(team_id=team.id, team_name=team.name, pin=pin))


@router.put(
    "/tournaments/{tournament_id}/kyykka/teams/{team_id}/profile", response_model=SuccessResponse
)
async def update_team_profile(
    tournament_id: TournamentId,
    body: TeamProfile,
    _: UserPublic = Depends(user_authenticated_for_tournament),
    team: Team = Depends(team_dependency),
) -> SuccessResponse:
    async with database.transaction():
        before = await get_team_profile(team.id)
        await save_team_profile(tournament_id, team.id, body)
        changed = changed_fields(before, body)
        if changed:
            await write_audit(
                tournament_id,
                None,
                ADMIN,
                None,
                "team_profile_updated",
                None,
                {"team_id": team.id, "team_name": team.name, "fields": changed},
            )
    return SuccessResponse()
