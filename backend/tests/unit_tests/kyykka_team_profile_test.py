import pytest
from pydantic import ValidationError

from bracket.kyykka.team_profile import TeamProfile, changed_fields


def test_blank_fields_become_empty() -> None:
    profile = TeamProfile(short_name="  ", captain_name="", phone=None)
    assert profile == TeamProfile()


def test_fields_are_trimmed() -> None:
    profile = TeamProfile(
        short_name=" KK ", captain_name=" Matti Meikäläinen ", phone=" 040 123 4567 "
    )
    assert profile.short_name == "KK"
    assert profile.captain_name == "Matti Meikäläinen"
    assert profile.phone == "040 123 4567"


@pytest.mark.parametrize(
    "phone", ["0401234567", "+358 40 123 4567", "040-123 4567", "(09) 123 456"]
)
def test_valid_phone_numbers(phone: str) -> None:
    assert TeamProfile(phone=phone).phone == phone


@pytest.mark.parametrize("phone", ["soita minulle", "040 123 4567 tai 050", "+", "-040"])
def test_invalid_phone_numbers(phone: str) -> None:
    with pytest.raises(ValidationError):
        TeamProfile(phone=phone)


@pytest.mark.parametrize(
    ("field", "length"), [("short_name", 16), ("captain_name", 101), ("phone", 31)]
)
def test_too_long_fields(field: str, length: int) -> None:
    value = "1" * length
    with pytest.raises(ValidationError):
        TeamProfile.model_validate({field: value})


def test_changed_fields_lists_names_only() -> None:
    before = TeamProfile(short_name="KK", captain_name="Matti")
    after = TeamProfile(short_name="KK", captain_name="Maija", phone="040")
    assert changed_fields(before, after) == ["captain_name", "phone"]
    assert changed_fields(after, after) == []
