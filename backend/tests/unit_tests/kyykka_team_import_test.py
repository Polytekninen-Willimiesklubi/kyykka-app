import pytest
from pydantic import ValidationError

from bracket.kyykka.team_import import (
    MAX_DATA_ROWS,
    ColumnMapping,
    ExistingTeam,
    ImportTextError,
    build_candidates,
    parse_table,
    suggest_mapping,
)

# Header rows of the PoWiCup sign-up forms (2026), copied from Google Sheets (tab separated).
GENERAL_HEADERS = [
    "Aikaleima",
    "Sähköpostiosoite",
    "Joukkueen nimi",
    "Joukkueen nimen lyhenne",
    "Kapteenin nimi, kapteeni on joukkueen 1. pelaaja",
    "Pelaajan 2 nimi",
    "Pelaajan 3 nimi",
    "Pelaajan 4 nimi",
    "Pelaajan 5 nimi (ei pakollinen)",
    "Pelaajan 6 nimi (ei pakollinen)",
    "Turnauslipun hinta on 60€, maksuohjeet tulevat kapteenin sähköpostiin myöhemmin.",
    "Kysymyksiä, toiveita, jotain muuta?",
    (
        "Hyväksyn PoWin tietosuojaselosteen ja annan luvan käyttää antamiani tietoja "
        "PoWiCup-tapahtuman järjestämiseen. Tietosuojaseloste löytyy osoitteesta "
        "https://www.powi.fi/Tietosuojaseloste.pdf"
    ),
    "Kapteenin puhelinnumero",
]
PRO_HEADERS = [
    "Aikaleima",
    "Joukkueen nimi",
    "Joukkueen nimen lyhenne",
    "Kapteenin nimi, kapteeni on joukkueen 1. pelaaja",
    "Pelaajan 2. nimi",
    "Pelaajan 3. nimi",
    "Pelaajan 4. nimi",
    "Pelaajan 5. nimi (ei pakollinen)",
    "Pelaajan 6. nimi (ei pakollinen)",
    "Joukkueenne näkemys siitä, miksi juuri TE ansaitsette tulla valituksi PoWiCupin Jalosarjaan?",
    "Turnauslipun hinta on 60€, maksuohjeet tulevat kapteenin sähköpostiin myöhemmin.",
    "Onko joukkueellanne tarvetta majoitukselle? Mikäli kyllä, mainitkaa siitä tässä.",
    "Kysymyksiä, toiveita, jotain muuta?",
    (
        "Hyväksyn PoWin tietosuojaselosteen ja annan luvan käyttää antamiani tietoja "
        "PoWiCup-tapahtuman järjestämiseen."
    ),
    "Kapteenin puhelinnumero",
]
BUSINESS_HEADERS = [
    "Aikaleima",
    "Sähköpostiosoite",
    "Yhteyshenkilön nimi",
    "Yhteyshenkilön puhelinnumero",
    "Edustamanne yritys",
    "Joukkueiden määrä",
    *["Joukkueen nimi", "Pelaajien lukumäärä", "Pelaajien erityisruokavaliot"] * 5,
    "Yrityksenne logo nettisivuja varten",
    "Valotaulumainonta 200 €",
    "Nimikkokenttä 150 €",
    "Mainospaketti 400€",
    "Laskutusohjeet",
    "Toiveita alkusarjan vastustajafirmoista",
    "Kysymyksiä, odotuksia, toiveita, sana on vapaa!",
    "Hyväksyn PoWin tietosuojaselosteen ja annan luvan käyttää antamiani tietoja.",
]


def tsv(headers: list[str], *rows: dict[int, str]) -> str:
    lines = ["\t".join(headers)]
    for row in rows:
        lines.append("\t".join(row.get(i, "") for i in range(len(headers))))
    return "\n".join(lines)


def general_row(name: str, short: str = "", captain: str = "", phone: str = "") -> dict[int, str]:
    return {0: "1.3.2026 12:00", 1: "x@example.org", 2: name, 3: short, 4: captain, 5: "Pelaaja",
            13: phone}  # fmt: skip


def test_general_form_mapping() -> None:
    mapping = suggest_mapping(GENERAL_HEADERS, "single_team")
    assert mapping == ColumnMapping(
        team_name_columns=[2], short_name_column=3, captain_column=4, phone_column=13
    )


def test_pro_form_mapping() -> None:
    mapping = suggest_mapping(PRO_HEADERS, "single_team")
    assert mapping == ColumnMapping(
        team_name_columns=[1], short_name_column=2, captain_column=3, phone_column=14
    )


def test_business_form_mapping() -> None:
    mapping = suggest_mapping(BUSINESS_HEADERS, "multi_team")
    assert mapping == ColumnMapping(
        team_name_columns=[6, 9, 12, 15, 18],
        short_name_column=None,
        captain_column=2,
        phone_column=3,
    )


def test_no_team_name_column() -> None:
    assert suggest_mapping(["Aikaleima", "Nimi"], "single_team") is None


def test_general_form_candidates() -> None:
    text = tsv(
        GENERAL_HEADERS,
        general_row("Karttumiehet", "KM", "Kalle Kapteeni", "040 123 4567"),
        general_row("Puuhapetet", "", "Pirjo", ""),
    )
    table = parse_table(text)
    mapping = suggest_mapping(table.headers, "single_team")
    assert mapping is not None
    candidates = build_candidates(table, mapping, "single_team", [])
    assert len(candidates) == 2
    first, second = candidates[0], candidates[1]
    assert first.model_dump() == {
        "key": "2-1",
        "row_number": 2,
        "name": "Karttumiehet",
        "short_name": "KM",
        "captain_name": "Kalle Kapteeni",
        "phone": "040 123 4567",
        "status": "ok",
        "issues": [],
    }
    assert second.status == "warning"
    assert second.issues == ["missing_short_name", "missing_phone"]


def test_business_form_one_candidate_per_filled_team() -> None:
    row = {2: "Yrjö Yhteys", 3: "+358 50 111 2222", 4: "Firma Oy", 6: "Firma 1", 9: "Firma 2"}
    empty_row = {2: "Tyhjä Yhteys", 4: "Toinen Oy"}
    table = parse_table(tsv(BUSINESS_HEADERS, row, empty_row))
    mapping = suggest_mapping(table.headers, "multi_team")
    assert mapping is not None
    candidates = build_candidates(table, mapping, "multi_team", [])
    assert [(c.key, c.name, c.captain_name, c.phone, c.status) for c in candidates] == [
        ("2-1", "Firma 1", "Yrjö Yhteys", "+358 50 111 2222", "ok"),
        ("2-2", "Firma 2", "Yrjö Yhteys", "+358 50 111 2222", "ok"),
        ("3-1", "", "Tyhjä Yhteys", None, "invalid"),
    ]
    # No short name column in the company form, so it is not reported as missing.
    assert candidates[2].issues == ["missing_name", "missing_phone"]


def test_semicolon_csv_with_quotes_and_line_breaks() -> None:
    text = (
        "\ufeffJoukkueen nimi;Kapteenin nimi;Kysymyksiä\r\n"
        '"Kyykkä; ja kumpp.";"Matti ""Mara"" M";"rivi 1\r\nrivi 2"\r\n'
        "\r\n"
        "Toinen;Maija;\r\n"
    )
    table = parse_table(text)
    assert table.headers == ["Joukkueen nimi", "Kapteenin nimi", "Kysymyksiä"]
    assert table.rows == [
        (2, ["Kyykkä; ja kumpp.", 'Matti "Mara" M', "rivi 1\nrivi 2"]),
        (4, ["Toinen", "Maija", ""]),
    ]


def test_comma_csv() -> None:
    table = parse_table('Joukkueen nimi,Kapteenin puhelinnumero\n"Alfa, Beta",040 1\n')
    assert table.rows == [(2, ["Alfa, Beta", "040 1"])]


@pytest.mark.parametrize(
    ("text", "error"),
    [
        ("", "empty"),
        ("\n \n", "empty"),
        ("Joukkueen nimi\n", "no_rows"),
        ("Joukkueen nimi\n" + "Alfa\n" * (MAX_DATA_ROWS + 1), "too_many_rows"),
        ("x" * 1_000_001, "too_large"),
    ],
)
def test_unreadable_text(text: str, error: str) -> None:
    with pytest.raises(ImportTextError, match=error):
        parse_table(text)


def test_duplicates() -> None:
    text = tsv(
        GENERAL_HEADERS,
        general_row("Alfa", "AL", "A", "040"),  # already in the tournament
        general_row("Beta", "BE", "B", "040"),
        general_row(" beta ", "B2", "B", "040"),  # same name, sent twice
        general_row("Gamma", "be", "G", "040"),  # short name of Beta, case ignored
        general_row("Delta", "XX", "D", "040"),  # short name of an existing team
    )
    table = parse_table(text)
    mapping = suggest_mapping(table.headers, "single_team")
    assert mapping is not None
    existing = [
        ExistingTeam(name="ALFA", short_name="A1"),
        ExistingTeam(name="Omega", short_name="XX"),
    ]
    result = {
        c.name: (c.status, c.issues)
        for c in build_candidates(table, mapping, "single_team", existing)
    }
    assert result == {
        "Alfa": ("duplicate", ["duplicate_existing"]),
        "Beta": ("ok", []),
        "beta": ("duplicate", ["duplicate_in_file"]),
        "Gamma": ("duplicate", ["duplicate_short_name"]),
        "Delta": ("duplicate", ["duplicate_short_name"]),
    }


def test_invalid_optional_fields_are_dropped() -> None:
    text = tsv(
        GENERAL_HEADERS,
        general_row("Alfa", "LIIAN PITKÄ LYHENNE", "Kalle", "soita illalla"),
    )
    table = parse_table(text)
    mapping = suggest_mapping(table.headers, "single_team")
    assert mapping is not None
    candidates = build_candidates(table, mapping, "single_team", [])
    assert len(candidates) == 1
    candidate = candidates[0]
    assert candidate.status == "warning"
    assert candidate.issues == ["short_name_dropped", "phone_dropped"]
    assert (candidate.short_name, candidate.captain_name, candidate.phone) == (None, "Kalle", None)


def test_invalid_team_names() -> None:
    text = tsv(GENERAL_HEADERS, general_row(""), general_row("x" * 151), general_row("x" * 150))
    table = parse_table(text)
    mapping = suggest_mapping(table.headers, "single_team")
    assert mapping is not None
    statuses = [
        (c.status, c.issues[0]) for c in build_candidates(table, mapping, "single_team", [])
    ]
    assert statuses == [
        ("invalid", "missing_name"),
        ("invalid", "name_too_long"),
        ("warning", "missing_short_name"),
    ]


def test_short_rows_are_padded() -> None:
    table = parse_table("Joukkueen nimi\tLyhenne\tKapteenin puhelinnumero\nAlfa\n")
    mapping = ColumnMapping(team_name_columns=[0], short_name_column=1, phone_column=2)
    candidates = build_candidates(table, mapping, "single_team", [])
    assert len(candidates) == 1
    candidate = candidates[0]
    assert candidate.name == "Alfa"
    assert candidate.issues == ["missing_short_name", "missing_captain", "missing_phone"]


def test_mapping_rules() -> None:
    with pytest.raises(ValidationError):
        ColumnMapping(team_name_columns=[0], captain_column=0)
    with pytest.raises(ValidationError):
        ColumnMapping(team_name_columns=[])
    with pytest.raises(ValidationError):
        ColumnMapping(team_name_columns=[-1])

    table = parse_table("A\tB\nx\ty\n")
    with pytest.raises(ValueError, match="One team name column"):
        build_candidates(table, ColumnMapping(team_name_columns=[0, 1]), "single_team", [])
    with pytest.raises(ValueError, match="does not exist"):
        build_candidates(table, ColumnMapping(team_name_columns=[2]), "single_team", [])
    with pytest.raises(ValueError, match="does not exist"):
        build_candidates(
            table, ColumnMapping(team_name_columns=[0], phone_column=5), "single_team", []
        )
