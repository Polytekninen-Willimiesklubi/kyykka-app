"""Rate limiting of failed attempts (admin login, later PIN login and result submission).

Failures are counted per (bucket, client IP) in PostgreSQL, so the limit holds across workers,
container replicas and restarts. Only failures count: a successful attempt does not use quota.

Limits are deliberately loose: at a tournament venue many players share one public IP address.
"""

import math
from dataclasses import dataclass

from fastapi import HTTPException, Request
from heliclockter import datetime_utc, timedelta
from starlette import status

from bracket.config import config
from bracket.database import database


@dataclass(frozen=True)
class RateLimit:
    bucket: str
    max_failures: int
    window: timedelta


ADMIN_LOGIN_LIMIT = RateLimit(bucket="admin_login", max_failures=20, window=timedelta(minutes=10))
TEAM_LOGIN_LIMIT = RateLimit(bucket="team_login", max_failures=20, window=timedelta(minutes=10))
# Rejected result actions (wrong team, locked result, invalid numbers). Loose, as at login.
TEAM_RESULT_LIMIT = RateLimit(bucket="team_result", max_failures=60, window=timedelta(minutes=10))


def get_client_ip(request: Request) -> str:
    """
    Return the client IP address.

    Behind a reverse proxy (Azure Container Apps ingress) the direct peer is the proxy, and the
    real client IP is the entry the proxy appended to `X-Forwarded-For`. Entries to the left of
    the trusted hops are set by the client and can be spoofed, so they are ignored.
    """
    hops = config.trusted_proxy_hops
    if hops > 0:
        forwarded = [
            part.strip()
            for part in request.headers.get("x-forwarded-for", "").split(",")
            if part.strip()
        ]
        if len(forwarded) >= hops:
            return forwarded[-hops]

    return request.client.host if request.client is not None else "unknown"


async def check_rate_limit(limit: RateLimit, client_key: str) -> None:
    """Raise HTTP 429 if the client has used up its failures for this bucket."""
    window_start = datetime_utc.now() - limit.window
    row = await database.fetch_one(
        """
        SELECT count(*) AS failures, min(created) AS oldest
        FROM kyykka_rate_limit_events
        WHERE bucket = :bucket AND client_key = :client_key AND created > :window_start
        """,
        values={"bucket": limit.bucket, "client_key": client_key, "window_start": window_start},
    )
    assert row is not None
    if row["failures"] < limit.max_failures:
        return

    retry_after = (row["oldest"] + limit.window - datetime_utc.now()).total_seconds()
    raise HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail="Too many failed attempts, please try again later",
        headers={"Retry-After": str(max(1, math.ceil(retry_after)))},
    )


async def record_failure(limit: RateLimit, client_key: str) -> None:
    async with database.transaction():
        await database.execute(
            """
            DELETE FROM kyykka_rate_limit_events
            WHERE bucket = :bucket AND client_key = :client_key AND created <= :window_start
            """,
            values={
                "bucket": limit.bucket,
                "client_key": client_key,
                "window_start": datetime_utc.now() - limit.window,
            },
        )
        await database.execute(
            """
            INSERT INTO kyykka_rate_limit_events (bucket, client_key, created)
            VALUES (:bucket, :client_key, :created)
            """,
            values={
                "bucket": limit.bucket,
                "client_key": client_key,
                "created": datetime_utc.now(),
            },
        )
