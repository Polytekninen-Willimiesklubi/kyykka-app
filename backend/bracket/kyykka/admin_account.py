"""The organizers' shared admin account (spec section 1.1).

`ADMIN_EMAIL` holds the shared username (e.g. "powilainen") and `ADMIN_PASSWORD` its password.
The password is synced on every startup, so rotating it in Key Vault takes effect on restart.
The account is also made a member of the PoWi club.
"""

from bracket.config import config
from bracket.kyykka.club import get_or_create_powi_club
from bracket.sql.users import get_user, update_user_password
from bracket.utils.db_init import create_admin_user
from bracket.utils.logging import logger
from bracket.utils.security import hash_password, verify_password


async def ensure_admin_account() -> None:
    if not config.admin_email or not config.admin_password:
        return

    user = await get_user(config.admin_email)
    if user is None:
        logger.warning("Admin account missing, creating it")
        await get_or_create_powi_club(await create_admin_user())
        return

    if not verify_password(config.admin_password, user.password_hash):
        logger.warning("Admin password changed, updating it")
        await update_user_password(user.id, hash_password(config.admin_password))

    await get_or_create_powi_club(user.id)
