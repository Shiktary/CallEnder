import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.drafts import EventDraft
from app.models import SavedDraft
from app.parsing import ParseResult, ParserResponseError, ParserUnavailableError
from app.recurrence import Recurrence
from tests.fake_google import FakeGoogle
from tests.fake_parser import FakeParser
from tests.settings import make_settings
from tests.signin import client_for, sign_in

pytestmark = pytest.mark.anyio

SAME_ORIGIN = {"Origin": "http://localhost:3000"}
ZONE = "Europe/Istanbul"


def body(**overrides: Any) -> dict[str, Any]:
    return {"text": "dentist friday 2pm", "time_zone": ZONE, **overrides}


async def create(client: httpx2.AsyncClient, **overrides: Any) -> httpx2.Response:
    return await client.post("/api/drafts", json=body(**overrides), headers=SAME_ORIGIN)


async def draft_count(db_session: AsyncSession) -> int | None:
    return await db_session.scalar(select(func.count()).select_from(SavedDraft))


@pytest.fixture
async def signed_in(client: httpx2.AsyncClient, google: FakeGoogle) -> httpx2.AsyncClient:
    await sign_in(client, google)
    return client


async def test_a_signed_in_user_gets_a_saved_draft(
    signed_in: httpx2.AsyncClient, fake_parser: FakeParser, db_session: AsyncSession
) -> None:
    fake_parser.result = ParseResult(
        EventDraft(
            title="Standup",
            time_zone=ZONE,
            recurrence=Recurrence(frequency="daily", count=3),
        ),
        assumptions=["Lasts 60 minutes"],
        warnings=["Check the day"],
    )

    response = await create(signed_in)

    assert response.status_code == 201
    created = response.json()
    assert created["draft"]["title"] == "Standup"
    assert created["draft"]["time_zone"] == ZONE
    assert created["assumptions"] == ["Lasts 60 minutes"]
    assert created["warnings"] == ["Check the day"]
    assert await draft_count(db_session) == 1
    fetched = await signed_in.get(f"/api/drafts/{created['id']}")
    assert fetched.status_code == 200
    assert fetched.json() == created


async def test_the_parser_gets_the_text_and_the_current_time_in_the_users_zone(
    signed_in: httpx2.AsyncClient, fake_parser: FakeParser
) -> None:
    before = datetime.now(UTC)

    await create(signed_in, text="  lunch tomorrow  ")

    ((text, now, zone),) = fake_parser.calls
    assert text == "lunch tomorrow"
    assert zone == ZONE
    assert now.utcoffset() == timedelta(hours=3)
    assert before <= now


async def test_a_signed_out_request_is_rejected_without_calling_the_parser(
    client: httpx2.AsyncClient, fake_parser: FakeParser
) -> None:
    response = await create(client)

    assert response.status_code == 401
    assert fake_parser.calls == []


async def test_a_foreign_origin_is_rejected(
    signed_in: httpx2.AsyncClient, fake_parser: FakeParser
) -> None:
    response = await signed_in.post(
        "/api/drafts", json=body(), headers={"Origin": "https://evil.example"}
    )

    assert response.status_code == 403
    assert fake_parser.calls == []


@pytest.mark.parametrize(
    "overrides",
    [
        {"text": "x" * 2001},
        {"text": ""},
        {"text": "   "},
        {"time_zone": "Mars/Olympus"},
        {"time_zone": "localtime"},
        {"time_zone": ""},
    ],
)
async def test_an_invalid_request_is_rejected_without_calling_the_parser(
    signed_in: httpx2.AsyncClient,
    fake_parser: FakeParser,
    db_session: AsyncSession,
    overrides: dict[str, Any],
) -> None:
    response = await create(signed_in, **overrides)

    assert response.status_code == 422
    assert fake_parser.calls == []
    assert await draft_count(db_session) == 0


async def test_the_longest_allowed_text_is_accepted(
    signed_in: httpx2.AsyncClient,
) -> None:
    response = await create(signed_in, text="x" * 2000)

    assert response.status_code == 201


async def test_requests_over_the_limit_are_refused_with_a_wait_time(
    settings: Any, google: FakeGoogle, db_session: AsyncSession, fake_parser: FakeParser
) -> None:
    async with client_for(settings, google, db_session, fake_parser, parse_limit=(2, 60)) as client:
        await sign_in(client, google)

        statuses = [(await create(client)).status_code for _ in range(3)]
        refused = await create(client)

    assert statuses == [201, 201, 429]
    assert 0 < int(refused.headers["retry-after"]) <= 60
    assert len(fake_parser.calls) == 2


async def test_the_limit_is_per_user(
    google: FakeGoogle, db_session: AsyncSession, fake_parser: FakeParser
) -> None:
    settings = make_settings()
    async with client_for(settings, google, db_session, fake_parser, parse_limit=(1, 60)) as first:
        await sign_in(first, google)
        assert (await create(first)).status_code == 201
        assert (await create(first)).status_code == 429

        google.sub, google.email = "google-456", "second@example.com"
        async with client_for(
            settings, google, db_session, fake_parser, parse_limit=(1, 60)
        ) as second:
            await sign_in(second, google)
            assert (await create(second)).status_code == 201


async def test_failed_parses_count_against_the_limit(
    settings: Any, google: FakeGoogle, db_session: AsyncSession, fake_parser: FakeParser
) -> None:
    fake_parser.error = ParserUnavailableError("down")
    async with client_for(settings, google, db_session, fake_parser, parse_limit=(1, 60)) as client:
        await sign_in(client, google)

        assert (await create(client)).status_code == 503
        assert (await create(client)).status_code == 429


async def test_an_unavailable_parser_is_a_retryable_error_and_saves_nothing(
    signed_in: httpx2.AsyncClient, fake_parser: FakeParser, db_session: AsyncSession
) -> None:
    fake_parser.error = ParserUnavailableError("down")

    response = await create(signed_in)

    assert response.status_code == 503
    assert await draft_count(db_session) == 0


async def test_an_unusable_answer_asks_the_user_to_rephrase_and_saves_nothing(
    signed_in: httpx2.AsyncClient, fake_parser: FakeParser, db_session: AsyncSession
) -> None:
    fake_parser.error = ParserResponseError("bad")

    response = await create(signed_in, text="secret event text")

    assert response.status_code == 502
    assert "secret event text" not in response.text
    assert await draft_count(db_session) == 0


async def test_drafts_are_visible_only_to_their_owner(
    signed_in: httpx2.AsyncClient, google: FakeGoogle, db_session: AsyncSession
) -> None:
    draft_id = (await create(signed_in)).json()["id"]
    google.sub, google.email = "google-456", "second@example.com"
    async with client_for(make_settings(), google, db_session, FakeParser()) as other:
        await sign_in(other, google)

        response = await other.get(f"/api/drafts/{draft_id}")

    assert response.status_code == 404


async def test_a_missing_draft_is_not_found_and_a_malformed_id_is_invalid(
    signed_in: httpx2.AsyncClient,
) -> None:
    assert (await signed_in.get(f"/api/drafts/{uuid.uuid4()}")).status_code == 404
    assert (await signed_in.get("/api/drafts/not-a-uuid")).status_code == 422


async def test_reading_a_draft_requires_sign_in(client: httpx2.AsyncClient) -> None:
    response = await client.get(f"/api/drafts/{uuid.uuid4()}")

    assert response.status_code == 401


async def test_the_default_limit_keeps_a_few_users_under_the_models_per_minute_quota(
    settings: Any, google: FakeGoogle, db_session: AsyncSession, fake_parser: FakeParser
) -> None:
    # Free-tier Gemini allows 15 requests a minute for the whole project. Two testers at
    # 5 each stay at 10; the limit must not creep back up unnoticed.
    async with client_for(settings, google, db_session, fake_parser) as client:
        await sign_in(client, google)

        statuses = [(await create(client)).status_code for _ in range(6)]

    assert statuses == [201] * 5 + [429]
