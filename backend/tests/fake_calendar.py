"""A fake Google Calendar API that behaves as Google documents it.

It stores inserted events, refuses a repeated ID with 409 "duplicate", and serves them back.
Tests queue failures, or make it lose a response after storing the event, as a timeout does.
"""

import asyncio
import json
from typing import Any

import httpx2

EVENTS_PATH = "/calendar/v3/calendars/primary/events"


class FakeCalendar:
    def __init__(self) -> None:
        self.events: dict[str, dict[str, Any]] = {}
        self.insert_requests: list[httpx2.Request] = []
        # Replies used up in order by the next inserts, before normal behaviour resumes.
        self.failures: list[httpx2.Response | Exception] = []
        # Store the next event, then fail the way a timed-out request does.
        self.lose_next_response = False
        self.delay = 0.0
        self.transport = httpx2.MockTransport(self.handle)

    async def handle(self, request: httpx2.Request) -> httpx2.Response:
        if request.method == "POST" and request.url.path == EVENTS_PATH:
            return await self.insert(request)
        if request.method == "GET" and request.url.path.startswith(EVENTS_PATH + "/"):
            return self.get(request.url.path.rsplit("/", 1)[1])
        return httpx2.Response(404)

    async def insert(self, request: httpx2.Request) -> httpx2.Response:
        self.insert_requests.append(request)
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.failures:
            failure = self.failures.pop(0)
            if isinstance(failure, Exception):
                raise failure
            return failure
        body = json.loads(request.content)
        if body["id"] in self.events:
            return _error(409, "duplicate")
        self.events[body["id"]] = {**body, "status": "confirmed"}
        if self.lose_next_response:
            self.lose_next_response = False
            raise httpx2.ReadTimeout("no answer")
        return httpx2.Response(200, json=self.resource(body["id"]))

    def get(self, event_id: str) -> httpx2.Response:
        if event_id not in self.events:
            return _error(404, "notFound")
        return httpx2.Response(200, json=self.resource(event_id))

    def resource(self, event_id: str) -> dict[str, Any]:
        stored = self.events[event_id]
        # The user organizes what they insert. A test stores `"organizer_self": False`
        # for a copy of someone else's event that the user was invited to.
        return {
            "id": event_id,
            "status": stored["status"],
            "htmlLink": f"https://calendar.example/event/{event_id}",
            "organizer": {
                "email": "organizer@example.com",
                "self": stored.get("organizer_self", True),
            },
        }


def _error(status: int, reason: str) -> httpx2.Response:
    return httpx2.Response(status, json={"error": {"code": status, "errors": [{"reason": reason}]}})
