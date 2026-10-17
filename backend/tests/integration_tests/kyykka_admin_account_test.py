from unittest.mock import patch

import pytest

from bracket.database import database
from bracket.kyykka.admin_account import ensure_admin_account
from bracket.schema import users
from bracket.sql.users import get_user
from bracket.utils.security import verify_password

USERNAME = "powilainen-test"


@pytest.mark.asyncio(loop_scope="session")
async def test_ensure_admin_account_creates_and_syncs_password() -> None:
    try:
        with (
            patch("bracket.kyykka.admin_account.config.admin_email", USERNAME),
            patch("bracket.kyykka.admin_account.config.admin_password", "first-password"),
        ):
            await ensure_admin_account()
            created = await get_user(USERNAME)
            assert created is not None
            assert verify_password("first-password", created.password_hash)

            # Running again without changes keeps the same account and hash.
            await ensure_admin_account()
            unchanged = await get_user(USERNAME)
            assert unchanged is not None
            assert unchanged.id == created.id
            assert unchanged.password_hash == created.password_hash

        with (
            patch("bracket.kyykka.admin_account.config.admin_email", USERNAME),
            patch("bracket.kyykka.admin_account.config.admin_password", "rotated-password"),
        ):
            await ensure_admin_account()
            rotated = await get_user(USERNAME)
            assert rotated is not None
            assert rotated.id == created.id
            assert verify_password("rotated-password", rotated.password_hash)
            assert not verify_password("first-password", rotated.password_hash)
    finally:
        await database.execute(users.delete().where(users.c.email == USERNAME))
