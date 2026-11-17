"""Test environment (staging): kept out of search engines and marked in the UI.

TEST_ENVIRONMENT=true is set only on staging (infra/app.bicep). Staging has no Microsoft or
other login in front of it (decided 2026-11-17), so this keeps strangers from finding it by
search and players from mistaking it for the real service.
"""

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel
from starlette.middleware.base import RequestResponseEndpoint

from bracket.config import config
from bracket.routes.models import DataResponse

router = APIRouter(prefix=config.api_prefix)


class EnvironmentInfo(BaseModel):
    test_environment: bool


@router.get("/kyykka/public/environment", response_model=DataResponse[EnvironmentInfo])
async def get_environment() -> DataResponse[EnvironmentInfo]:
    return DataResponse(data=EnvironmentInfo(test_environment=config.test_environment))


async def add_noindex_header(request: Request, call_next: RequestResponseEndpoint) -> Response:
    response = await call_next(request)
    if config.test_environment:
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
    return response
