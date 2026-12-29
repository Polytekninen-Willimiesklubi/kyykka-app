"""Sign-up import routes (spec section 9): preview, then import the teams the admin selected."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from starlette import status

from bracket.config import config
from bracket.database import database
from bracket.kyykka.audit import ADMIN, write_audit
from bracket.kyykka.team_access import generate_missing_pins
from bracket.kyykka.team_import import (
    MAX_TEXT_LENGTH,
    CandidateEdit,
    ColumnMapping,
    ExistingTeam,
    ImportCandidate,
    ImportTextError,
    build_candidates,
    parse_table,
    suggest_mapping,
)
from bracket.kyykka.team_profile import TeamProfile, save_team_profile
from bracket.kyykka.team_routes import PIN_CONSTRAINTS
from bracket.kyykka.tournament_config import RegistrationFormat
from bracket.logic.subscriptions import check_requirement
from bracket.models.db.tournament import Tournament
from bracket.models.db.user import UserPublic
from bracket.routes.auth import user_authenticated_for_tournament
from bracket.routes.models import DataResponse
from bracket.routes.util import disallow_archived_tournament
from bracket.utils.errors import check_unique_constraint_violation
from bracket.utils.id_types import TeamId, TournamentId

router = APIRouter(prefix=config.api_prefix)

MAX_CANDIDATES = 5000


class ImportPreviewBody(BaseModel):
    text: str = Field(max_length=MAX_TEXT_LENGTH)
    # None: the server suggests a mapping from the header names.
    mapping: ColumnMapping | None = None
    # Corrections by candidate key.
    edits: dict[str, CandidateEdit] = Field(default={}, max_length=MAX_CANDIDATES)


class ImportPreview(BaseModel):
    registration_format: RegistrationFormat
    headers: list[str]
    mapping: ColumnMapping | None
    candidates: list[ImportCandidate]
    existing_team_count: int
    team_count: int


class ImportBody(BaseModel):
    text: str = Field(max_length=MAX_TEXT_LENGTH)
    mapping: ColumnMapping
    selected: list[str] = Field(max_length=MAX_CANDIDATES)
    # Duplicates are only imported when the admin chose them explicitly. A repeated request
    # (double click, retry) finds the teams it just created as duplicates and is rejected.
    allow_duplicates: list[str] = Field(default=[], max_length=MAX_CANDIDATES)
    edits: dict[str, CandidateEdit] = Field(default={}, max_length=MAX_CANDIDATES)


class ImportResult(BaseModel):
    team_names: list[str]


class _Config(BaseModel):
    registration_format: RegistrationFormat
    team_count: int


async def _config(tournament_id: TournamentId, lock: bool = False) -> _Config:
    row = await database.fetch_one(
        f"""
        SELECT registration_format, team_count FROM kyykka_tournament_config
        WHERE tournament_id = :tournament_id {"FOR UPDATE" if lock else ""}
        """,
        values={"tournament_id": tournament_id},
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tournament {tournament_id} has no Kyykkä configuration",
        )
    return _Config.model_validate(dict(row._mapping))


async def _existing_teams(tournament_id: TournamentId) -> list[ExistingTeam]:
    rows = await database.fetch_all(
        """
        SELECT teams.name, profile.short_name
        FROM teams LEFT JOIN kyykka_team_profile profile ON profile.team_id = teams.id
        WHERE teams.tournament_id = :tournament_id
        ORDER BY teams.id
        """,
        values={"tournament_id": tournament_id},
    )
    return [ExistingTeam.model_validate(dict(row._mapping)) for row in rows]


def _bad_request(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


def _candidates(
    text: str,
    mapping: ColumnMapping | None,
    registration_format: RegistrationFormat,
    existing: list[ExistingTeam],
    edits: dict[str, CandidateEdit],
) -> tuple[list[str], ColumnMapping | None, list[ImportCandidate]]:
    try:
        table = parse_table(text)
    except ImportTextError as error:
        raise _bad_request(f"import_{error}") from error
    mapping = mapping or suggest_mapping(table.headers, registration_format)
    if mapping is None:
        return table.headers, None, []
    try:
        candidates = build_candidates(table, mapping, registration_format, existing, edits)
    except ValueError as error:
        raise _bad_request("import_invalid_mapping") from error
    return table.headers, mapping, candidates


@router.post(
    "/tournaments/{tournament_id}/kyykka/team_import/preview",
    response_model=DataResponse[ImportPreview],
)
async def preview_import(
    tournament_id: TournamentId,
    body: ImportPreviewBody,
    _: UserPublic = Depends(user_authenticated_for_tournament),
) -> DataResponse[ImportPreview]:
    """Nothing is written: the admin reviews the teams and picks which to import."""
    config_row = await _config(tournament_id)
    existing = await _existing_teams(tournament_id)
    headers, mapping, candidates = _candidates(
        body.text, body.mapping, config_row.registration_format, existing, body.edits
    )
    return DataResponse(
        data=ImportPreview(
            registration_format=config_row.registration_format,
            headers=headers,
            mapping=mapping,
            candidates=candidates,
            existing_team_count=len(existing),
            team_count=config_row.team_count,
        )
    )


@router.post(
    "/tournaments/{tournament_id}/kyykka/team_import", response_model=DataResponse[ImportResult]
)
async def import_teams(
    tournament_id: TournamentId,
    body: ImportBody,
    user: UserPublic = Depends(user_authenticated_for_tournament),
    _: Tournament = Depends(disallow_archived_tournament),
) -> DataResponse[ImportResult]:
    """
    Import the selected teams and give them PINs, all or nothing.

    The text is parsed and validated again here: the preview is only a suggestion to the admin.
    """
    async with database.transaction():
        # Serializes imports of the same tournament, so two admins cannot both fill it up.
        config_row = await _config(tournament_id, lock=True)
        existing = await _existing_teams(tournament_id)
        _headers, _mapping, candidates = _candidates(
            body.text, body.mapping, config_row.registration_format, existing, body.edits
        )
        by_key = {candidate.key: candidate for candidate in candidates}
        allowed_duplicates = set(body.allow_duplicates)

        chosen: list[ImportCandidate] = []
        for key in dict.fromkeys(body.selected):
            candidate = by_key.get(key)
            if (
                candidate is None
                or candidate.status == "invalid"
                or (candidate.status == "duplicate" and key not in allowed_duplicates)
            ):
                # The teams or the text changed after the preview; show a fresh preview.
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="import_outdated")
            chosen.append(candidate)

        if not chosen:
            raise _bad_request("import_nothing_selected")
        if len(existing) + len(chosen) > config_row.team_count:
            raise _bad_request("import_too_many_teams")
        check_requirement(existing, user, "max_teams", additions=len(chosen))

        for candidate in chosen:
            team_id = TeamId(
                await database.fetch_val(
                    """
                    INSERT INTO teams (name, tournament_id, active, created)
                    VALUES (:name, :tournament_id, true, now()) RETURNING id
                    """,
                    values={"name": candidate.name, "tournament_id": tournament_id},
                )
            )
            await save_team_profile(
                tournament_id,
                team_id,
                TeamProfile(
                    short_name=candidate.short_name,
                    captain_name=candidate.captain_name,
                    phone=candidate.phone,
                ),
            )
        with check_unique_constraint_violation(PIN_CONSTRAINTS):
            await generate_missing_pins(tournament_id)

        # Team names are public anyway; captains and phone numbers stay out of the log.
        team_names = [candidate.name for candidate in chosen]
        await write_audit(
            tournament_id,
            None,
            ADMIN,
            None,
            "teams_imported",
            None,
            {"count": len(chosen), "team_names": team_names},
        )
    return DataResponse(data=ImportResult(team_names=team_names))
