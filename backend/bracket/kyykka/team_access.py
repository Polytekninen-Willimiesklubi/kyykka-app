"""Team access with a PIN (spec section 1.2).

Players have no accounts. A team logs in by choosing the series (tournament) and itself and giving
its 6-digit PIN, and gets a team session limited to that tournament and team. The PIN is stored in
plain text so admins can always look it up. A team may change its own PIN; two teams may then have
the same one. A session stays valid as long as the tournament exists, until the admin regenerates
the team's PIN (the session carries `pin_version`). A team changing its PIN keeps its sessions.
"""

import secrets
from typing import Any

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from heliclockter import datetime_utc
from pydantic import BaseModel
from starlette import status

from bracket.config import config
from bracket.database import database
from bracket.kyykka.result_service import get_result_statuses, match_kind
from bracket.kyykka.results import KyykkaResult, MatchKind, ResultState
from bracket.kyykka.schema import kyykka_team_access
from bracket.kyykka.team_profile import get_short_names
from bracket.models.db.stage_item_inputs import StageItemInputFinal
from bracket.sql.stages import get_full_tournament_details
from bracket.utils.id_types import TeamId, TournamentId

ALGORITHM = "HS256"
TOKEN_KIND = "team"
PIN_LENGTH = 6

team_oauth2_scheme = OAuth2PasswordBearer(tokenUrl="kyykka/team/login")


class TeamPin(BaseModel):
    """A row of the admin's team list: PIN and the admin-only team details (team_profile.py)."""

    team_id: TeamId
    team_name: str
    pin: str | None
    short_name: str | None = None
    captain_name: str | None = None
    phone: str | None = None


class TeamSession(BaseModel):
    tournament_id: TournamentId
    team_id: TeamId
    pin_version: int


class TeamLogin(BaseModel):
    access_token: str
    tournament_id: TournamentId
    tournament_name: str
    team_id: TeamId
    team_name: str


class LoginTeam(BaseModel):
    """A team in the public login list. Names only; no PINs or contact details."""

    team_id: TeamId
    team_name: str
    short_name: str | None


class TeamMatch(BaseModel):
    match_id: int
    stage_name: str
    stage_item_name: str
    round_name: str
    is_home: bool
    # The short name if the team has one; the full name is then in opponent_full_name.
    opponent_name: str | None
    opponent_full_name: str | None
    court_name: str | None
    start_time: datetime_utc | None
    kind: MatchKind
    result_state: ResultState
    result_version: int
    result: KyykkaResult | None
    dispute_comment: str | None


def generate_pin(taken: set[str]) -> str:
    """A random PIN that is not in `taken`. Uses a cryptographically secure random source."""
    while True:
        pin = f"{secrets.randbelow(10**PIN_LENGTH):0{PIN_LENGTH}d}"
        if pin not in taken:
            return pin


async def get_team_pins(tournament_id: TournamentId) -> list[TeamPin]:
    rows = await database.fetch_all(
        """
        SELECT teams.id AS team_id, teams.name AS team_name, access.pin,
            profile.short_name, profile.captain_name, profile.phone
        FROM teams
        LEFT JOIN kyykka_team_access access ON access.team_id = teams.id
        LEFT JOIN kyykka_team_profile profile ON profile.team_id = teams.id
        WHERE teams.tournament_id = :tournament_id
        ORDER BY teams.name, teams.id
        """,
        values={"tournament_id": tournament_id},
    )
    return [TeamPin.model_validate(dict(row._mapping)) for row in rows]


async def _taken_pins(tournament_id: TournamentId) -> set[str]:
    rows = await database.fetch_all(
        "SELECT pin FROM kyykka_team_access WHERE tournament_id = :tournament_id",
        values={"tournament_id": tournament_id},
    )
    return {row["pin"] for row in rows}


async def generate_missing_pins(tournament_id: TournamentId) -> list[TeamPin]:
    """Give a PIN to every team of the tournament that has none. Existing PINs are kept."""
    async with database.transaction():
        taken = await _taken_pins(tournament_id)
        for team in await get_team_pins(tournament_id):
            if team.pin is not None:
                continue
            pin = generate_pin(taken)
            taken.add(pin)
            await database.execute(
                kyykka_team_access.insert(),
                values={"tournament_id": tournament_id, "team_id": team.team_id, "pin": pin},
            )
    return await get_team_pins(tournament_id)


async def regenerate_pin(tournament_id: TournamentId, team_id: TeamId) -> str:
    """New PIN for one team. The old PIN and the team's existing sessions stop working."""
    async with database.transaction():
        pin = generate_pin(await _taken_pins(tournament_id))
        await database.execute(
            """
            INSERT INTO kyykka_team_access (tournament_id, team_id, pin)
            VALUES (:tournament_id, :team_id, :pin)
            ON CONFLICT (team_id) DO UPDATE
            SET pin = EXCLUDED.pin,
                pin_version = kyykka_team_access.pin_version + 1,
                rotated = now()
            """,
            values={"tournament_id": tournament_id, "team_id": team_id, "pin": pin},
        )
    return pin


def create_team_token(session: TeamSession) -> str:
    # No expiry: the session lasts as long as the tournament and the PIN (spec section 1.2).
    payload: dict[str, Any] = {"kind": TOKEN_KIND, **session.model_dump()}
    return jwt.encode(payload, config.jwt_secret, algorithm=ALGORITHM)


async def is_tournament_running(tournament_id: TournamentId) -> bool:
    status_ = await database.fetch_val(
        "SELECT status FROM kyykka_tournament_config WHERE tournament_id = :tournament_id",
        values={"tournament_id": tournament_id},
    )
    return bool(status_ == "running")


async def get_login_teams(tournament_id: TournamentId) -> list[LoginTeam] | None:
    """The teams that can log in; None if the series is not running."""
    if not await is_tournament_running(tournament_id):
        return None
    rows = await database.fetch_all(
        """
        SELECT teams.id AS team_id, teams.name AS team_name, profile.short_name
        FROM kyykka_team_access access
        JOIN teams ON teams.id = access.team_id
        LEFT JOIN kyykka_team_profile profile ON profile.team_id = teams.id
        WHERE access.tournament_id = :tournament_id
        ORDER BY lower(teams.name), teams.id
        """,
        values={"tournament_id": tournament_id},
    )
    return [LoginTeam.model_validate(dict(row._mapping)) for row in rows]


async def is_pin_change_suggested(team_id: TeamId) -> bool:
    return bool(
        await database.fetch_val(
            "SELECT suggest_pin_change FROM kyykka_team_access WHERE team_id = :team_id",
            values={"team_id": team_id},
        )
    )


async def keep_pin(team_id: TeamId) -> None:
    await database.execute(
        "UPDATE kyykka_team_access SET suggest_pin_change = false WHERE team_id = :team_id",
        values={"team_id": team_id},
    )


async def change_own_pin(team_id: TeamId, pin: str) -> None:
    # pin_version is not raised: the team's own phones stay logged in.
    await database.execute(
        """
        UPDATE kyykka_team_access
        SET pin = :pin, suggest_pin_change = false, rotated = now()
        WHERE team_id = :team_id
        """,
        values={"team_id": team_id, "pin": pin},
    )


async def login_with_pin(
    tournament_id: TournamentId, team_id: TeamId, pin: str
) -> TeamLogin | None:
    if not await is_tournament_running(tournament_id):
        return None
    row = await database.fetch_one(
        """
        SELECT access.team_id, access.pin_version, teams.name AS team_name,
               tournaments.name AS tournament_name
        FROM kyykka_team_access access
        JOIN teams ON teams.id = access.team_id
        JOIN tournaments ON tournaments.id = access.tournament_id
        WHERE access.tournament_id = :tournament_id AND access.team_id = :team_id
            AND access.pin = :pin
        """,
        values={"tournament_id": tournament_id, "team_id": team_id, "pin": pin},
    )
    if row is None:
        return None
    session = TeamSession(
        tournament_id=tournament_id, team_id=row["team_id"], pin_version=row["pin_version"]
    )
    return TeamLogin(
        access_token=create_team_token(session),
        tournament_id=tournament_id,
        tournament_name=row["tournament_name"],
        team_id=row["team_id"],
        team_name=row["team_name"],
    )


async def team_authenticated(token: str = Depends(team_oauth2_scheme)) -> TeamSession:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate team session",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, config.jwt_secret, algorithms=[ALGORITHM])
    except jwt.InvalidTokenError as exc:
        raise unauthorized from exc
    if payload.get("kind") != TOKEN_KIND:
        raise unauthorized
    try:
        session = TeamSession.model_validate(payload)
    except ValueError as exc:
        raise unauthorized from exc

    current_version = await database.fetch_val(
        """
        SELECT pin_version FROM kyykka_team_access
        WHERE tournament_id = :tournament_id AND team_id = :team_id
        """,
        values={"tournament_id": session.tournament_id, "team_id": session.team_id},
    )
    if current_version != session.pin_version:
        raise unauthorized
    return session


async def get_team_matches(tournament_id: TournamentId, team_id: TeamId) -> list[TeamMatch]:
    """The team's own matches. A match without a court or start time is shown as TBA."""
    team_matches: list[TeamMatch] = []
    statuses = await get_result_statuses(tournament_id)
    short_names = await get_short_names(tournament_id)
    for stage in await get_full_tournament_details(tournament_id, no_draft_rounds=True):
        for stage_item in stage.stage_items:
            last_round_id = max((r.id for r in stage_item.rounds), default=0)
            for round_ in stage_item.rounds:
                for match in round_.matches:
                    inputs = [match.stage_item_input1, match.stage_item_input2]
                    team_ids = [
                        i.team_id if isinstance(i, StageItemInputFinal) else None for i in inputs
                    ]
                    if team_id not in team_ids:
                        continue
                    is_home = team_ids[0] == team_id
                    opponent = inputs[1] if is_home else inputs[0]
                    result_status = statuses.get(match.id)
                    team_matches.append(
                        TeamMatch(
                            match_id=match.id,
                            stage_name=stage.name,
                            stage_item_name=stage_item.name,
                            round_name=round_.name,
                            is_home=is_home,
                            opponent_name=(
                                short_names.get(opponent.team.id, opponent.team.name)
                                if isinstance(opponent, StageItemInputFinal)
                                else None
                            ),
                            opponent_full_name=(
                                opponent.team.name
                                if isinstance(opponent, StageItemInputFinal)
                                and opponent.team.id in short_names
                                else None
                            ),
                            court_name=match.court.name if match.court is not None else None,
                            start_time=match.start_time if match.court is not None else None,
                            kind=match_kind(stage_item.type.value, round_.id, last_round_id),
                            result_state=(
                                result_status.state if result_status else ResultState.SCHEDULED
                            ),
                            result_version=result_status.version if result_status else 0,
                            result=result_status.result if result_status else None,
                            dispute_comment=(
                                result_status.dispute_comment if result_status else None
                            ),
                        )
                    )
    # Scheduled matches first in time order, TBA matches last.
    return sorted(
        team_matches,
        key=lambda m: (m.start_time is None, m.start_time or datetime_utc.now(), m.match_id),
    )
