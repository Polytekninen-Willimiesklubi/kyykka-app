"""Sign-up import (spec section 9): parse a CSV or pasted spreadsheet rows into team candidates.

Pure functions without a database, so every rule can be unit tested. The routes
(team_import_routes.py) pass in the existing teams and write the selected candidates.

The admin maps columns to fields; the server suggests a mapping from the header names, so a
changed Google Form does not break the import. Only the team name is required. Everything the
sign-up form asks besides the fields below (email, other players, payments, diets, ...) is
ignored and never stored.
"""

import csv
import io
from collections import Counter
from collections.abc import Callable, Mapping
from typing import Literal

from pydantic import BaseModel, Field, ValidationError, model_validator

from bracket.kyykka.team_profile import TeamProfile
from bracket.kyykka.tournament_config import RegistrationFormat
from bracket.models.db.team import TEAM_NAME_MAX_LENGTH

MAX_TEXT_LENGTH = 1_000_000
MAX_DATA_ROWS = 500
# The company form asks for up to five teams; leave some room for form changes.
MAX_TEAM_COLUMNS = 10
DELIMITERS = ("\t", ";", ",")

IssueCode = Literal[
    "missing_name",
    "name_too_long",
    "duplicate_existing",
    "duplicate_in_file",
    "duplicate_short_name",
    "missing_short_name",
    "missing_captain",
    "missing_phone",
    "short_name_dropped",
    "captain_dropped",
    "phone_dropped",
]
# ok: imported as is. warning: imported, but something is missing or was dropped.
# duplicate: not selected by default, the admin may still import it. invalid: cannot import.
CandidateStatus = Literal["ok", "warning", "duplicate", "invalid"]

DUPLICATE_CODES = {"duplicate_existing", "duplicate_in_file", "duplicate_short_name"}
INVALID_CODES = {"missing_name", "name_too_long"}


class ImportTextError(ValueError):
    """The text cannot be read at all (empty, too large, no data rows)."""


class ColumnMapping(BaseModel):
    """Column indexes (0-based) of the parsed header row."""

    team_name_columns: list[int] = Field(min_length=1, max_length=MAX_TEAM_COLUMNS)
    short_name_column: int | None = None
    captain_column: int | None = None
    phone_column: int | None = None

    @model_validator(mode="after")
    def check_columns(self) -> "ColumnMapping":
        used = [*self.team_name_columns]
        used += [
            c
            for c in (self.short_name_column, self.captain_column, self.phone_column)
            if c is not None
        ]
        if any(column < 0 for column in used):
            raise ValueError("Column indexes cannot be negative")
        if len(used) != len(set(used)):
            raise ValueError("A column can only be mapped to one field")
        return self


class CandidateEdit(BaseModel):
    """The admin's corrections to one team; None keeps the value from the text."""

    name: str | None = Field(default=None, max_length=1000)
    short_name: str | None = Field(default=None, max_length=1000)
    captain_name: str | None = Field(default=None, max_length=1000)
    phone: str | None = Field(default=None, max_length=1000)


def _edited(value: str, correction: str | None) -> str:
    return value if correction is None else correction.strip()


class ParsedTable(BaseModel):
    headers: list[str]
    # Each data row with its 1-based line number in the spreadsheet (header = row 1).
    rows: list[tuple[int, list[str]]]


class ImportCandidate(BaseModel):
    key: str  # "<row>-<n>": row number and team number on that row (multi_team: 1..5)
    row_number: int
    name: str
    short_name: str | None
    captain_name: str | None
    phone: str | None
    status: CandidateStatus
    issues: list[IssueCode]


class ExistingTeam(BaseModel):
    name: str
    short_name: str | None


def _detect_delimiter(text: str) -> str:
    header = next((line for line in text.splitlines() if line.strip()), "")
    counts = {delimiter: header.count(delimiter) for delimiter in DELIMITERS}
    best = max(DELIMITERS, key=lambda delimiter: counts[delimiter])
    return best if counts[best] > 0 else ","


def parse_table(text: str) -> ParsedTable:
    """
    Parse CSV (comma or semicolon) or rows pasted from a spreadsheet (tab separated).

    Quoted cells may contain delimiters, quotes and line breaks. Empty rows are skipped.
    """
    if len(text) > MAX_TEXT_LENGTH:
        raise ImportTextError("too_large")
    # Byte order mark from Excel, and Windows line breaks (also inside quoted cells).
    text = text.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    reader = csv.reader(io.StringIO(text), delimiter=_detect_delimiter(text))
    headers: list[str] | None = None
    header_line = 0
    rows: list[tuple[int, list[str]]] = []
    for line_number, row in enumerate(reader, start=1):
        cells = [cell.strip() for cell in row]
        if not any(cells):
            continue
        if headers is None:
            headers = cells
            header_line = line_number
            continue
        rows.append((line_number - header_line + 1, cells))
        if len(rows) > MAX_DATA_ROWS:
            raise ImportTextError("too_many_rows")
    if headers is None:
        raise ImportTextError("empty")
    if not rows:
        raise ImportTextError("no_rows")
    return ParsedTable(headers=headers, rows=rows)


def _normalize(header: str) -> str:
    return " ".join(header.lower().split())


def suggest_mapping(
    headers: list[str], registration_format: RegistrationFormat
) -> ColumnMapping | None:
    """
    Guess the columns from the header names of the PoWiCup sign-up forms.

    Returns None if no team name column is found; the admin then picks the columns by hand.
    """
    normalized = [_normalize(header) for header in headers]
    team_names = [
        i for i, h in enumerate(normalized) if "joukkueen nimi" in h and "lyhenne" not in h
    ]
    if not team_names:
        team_names = [i for i, h in enumerate(normalized) if h in ("joukkue", "team", "team name")]
    if not team_names:
        return None
    if registration_format == "single_team":
        team_names = team_names[:1]
    else:
        team_names = team_names[:MAX_TEAM_COLUMNS]

    def first(predicate: Callable[[str], bool]) -> int | None:
        return next(
            (i for i, h in enumerate(normalized) if i not in team_names and predicate(h)),
            None,
        )

    short_name = first(lambda h: "lyhenne" in h) if registration_format == "single_team" else None
    phone = first(lambda h: "puhelin" in h)
    captain = first(lambda h: ("kapteeni" in h or "yhteyshenkilö" in h) and "puhelin" not in h)
    return ColumnMapping(
        team_name_columns=team_names,
        short_name_column=short_name,
        captain_column=captain,
        phone_column=phone,
    )


def _cell(cells: list[str], column: int | None) -> str:
    if column is None or column >= len(cells):
        return ""
    return cells[column]


def _clean_profile(
    short_name: str, captain_name: str, phone: str, issues: list[IssueCode]
) -> TeamProfile:
    """Validate each field on its own; an invalid optional field is dropped with a warning."""
    values: dict[str, str | None] = {}
    fields: tuple[tuple[str, str, IssueCode], ...] = (
        ("short_name", short_name, "short_name_dropped"),
        ("captain_name", captain_name, "captain_dropped"),
        ("phone", phone, "phone_dropped"),
    )
    for field, value, dropped in fields:
        try:
            values[field] = getattr(TeamProfile.model_validate({field: value}), field)
        except ValidationError:
            values[field] = None
            issues.append(dropped)
    return TeamProfile.model_validate(values)


def _status(issues: list[IssueCode]) -> CandidateStatus:
    if INVALID_CODES.intersection(issues):
        return "invalid"
    if DUPLICATE_CODES.intersection(issues):
        return "duplicate"
    return "warning" if issues else "ok"


class _DuplicateCheck:
    """Names and short names are compared case-insensitively, ignoring extra spaces."""

    def __init__(self, existing: list[ExistingTeam]) -> None:
        self.existing_names = {_normalize(team.name) for team in existing}
        self.existing_short = {_normalize(team.short_name) for team in existing if team.short_name}
        self.seen_names: Counter[str] = Counter()
        self.seen_short: Counter[str] = Counter()

    def issues(self, name: str, short_name: str | None) -> list[IssueCode]:
        issues: list[IssueCode] = []
        if name:
            key = _normalize(name)
            if key in self.existing_names:
                issues.append("duplicate_existing")
            elif self.seen_names[key] > 0:
                issues.append("duplicate_in_file")
            self.seen_names[key] += 1
        if short_name is not None:
            key = _normalize(short_name)
            if key in self.existing_short or self.seen_short[key] > 0:
                issues.append("duplicate_short_name")
            self.seen_short[key] += 1
        return issues


def _missing(
    profile: TeamProfile, issues: list[IssueCode], registration_format: RegistrationFormat
) -> list[IssueCode]:
    """Empty optional fields; a dropped (invalid) field is already reported."""
    missing: list[IssueCode] = []
    checks: tuple[tuple[str | None, IssueCode, IssueCode, bool], ...] = (
        (
            profile.short_name,
            "missing_short_name",
            "short_name_dropped",
            registration_format == "single_team",
        ),
        (profile.captain_name, "missing_captain", "captain_dropped", True),
        (profile.phone, "missing_phone", "phone_dropped", True),
    )
    for value, missing_code, dropped_code, applies in checks:
        if applies and value is None and dropped_code not in issues:
            missing.append(missing_code)
    return missing


def _team_slots(names: list[str], registration_format: RegistrationFormat) -> list[tuple[int, str]]:
    """(team number on the row, name). Empty team slots of the company form are unused."""
    if registration_format == "single_team":
        return [(1, names[0])]
    filled = [(number, name) for number, name in enumerate(names, start=1) if name]
    return filled or [(1, "")]


def _check_mapping(
    table: ParsedTable, mapping: ColumnMapping, registration_format: RegistrationFormat
) -> None:
    if registration_format == "single_team" and len(mapping.team_name_columns) != 1:
        raise ValueError("One team name column is needed when each sign-up is one team")
    mapped = [
        *mapping.team_name_columns,
        mapping.short_name_column,
        mapping.captain_column,
        mapping.phone_column,
    ]
    if max(column for column in mapped if column is not None) >= len(table.headers):
        raise ValueError("The mapping refers to a column that does not exist")


def build_candidates(
    table: ParsedTable,
    mapping: ColumnMapping,
    registration_format: RegistrationFormat,
    existing: list[ExistingTeam],
    edits: Mapping[str, CandidateEdit] | None = None,
) -> list[ImportCandidate]:
    """One candidate per team: per row (single_team) or per filled team column (multi_team)."""
    _check_mapping(table, mapping, registration_format)
    duplicates = _DuplicateCheck(existing)
    candidates: list[ImportCandidate] = []

    for row_number, cells in table.rows:
        names = [_cell(cells, column) for column in mapping.team_name_columns]
        # The company form has no short name; its contact person is every team's captain.
        short_name = (
            _cell(cells, mapping.short_name_column) if registration_format == "single_team" else ""
        )
        for team_number, text_name in _team_slots(names, registration_format):
            key = f"{row_number}-{team_number}"
            edit = (edits or {}).get(key, CandidateEdit())
            name = _edited(text_name, edit.name)
            issues: list[IssueCode] = []
            profile = _clean_profile(
                _edited(short_name, edit.short_name),
                _edited(_cell(cells, mapping.captain_column), edit.captain_name),
                _edited(_cell(cells, mapping.phone_column), edit.phone),
                issues,
            )
            if not name:
                issues.append("missing_name")
            elif len(name) > TEAM_NAME_MAX_LENGTH:
                issues.append("name_too_long")
            issues += duplicates.issues(name, profile.short_name)
            issues += _missing(profile, issues, registration_format)

            candidates.append(
                ImportCandidate(
                    key=key,
                    row_number=row_number,
                    name=name,
                    short_name=profile.short_name,
                    captain_name=profile.captain_name,
                    phone=profile.phone,
                    status=_status(issues),
                    issues=issues,
                )
            )
    return candidates
