from starlette.middleware.gzip import GZipMiddleware

from bracket.app import app


def test_responses_are_compressed() -> None:
    assert any(middleware.cls is GZipMiddleware for middleware in app.user_middleware)
