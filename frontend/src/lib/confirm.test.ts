import { afterEach, expect, test, vi } from "vitest";

import { ConfirmError, confirmDraft } from "@/lib/confirm";
import type { ReviewedEvent } from "@/lib/event";

const DRAFT_ID = "11111111-1111-1111-1111-111111111111";

const event: ReviewedEvent = {
  title: "Lunch",
  all_day: false,
  start_date: "2026-12-11",
  start_time: "13:00:00",
  end_date: "2026-12-11",
  end_time: "14:00:00",
  time_zone: "Europe/Istanbul",
  location: null,
  description: null,
  guests: ["sam@example.com"],
  recurrence: null,
};

const confirmed = {
  id: DRAFT_ID,
  draft: { ...event },
  html_link: "https://www.google.com/calendar/event?eid=abc",
  invited: ["sam@example.com"],
};

function respond(status: number, body?: unknown) {
  const fetchMock = vi.fn(
    async () =>
      new Response(body === undefined ? null : JSON.stringify(body), {
        status,
      }),
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

async function failure(): Promise<ConfirmError> {
  try {
    await confirmDraft(DRAFT_ID, event);
  } catch (error) {
    if (error instanceof ConfirmError) return error;
    throw error;
  }
  throw new Error("expected confirmDraft to fail");
}

afterEach(() => vi.unstubAllGlobals());

test("the reviewed event is posted to the draft's confirm endpoint", async () => {
  const fetchMock = respond(200, confirmed);

  const result = await confirmDraft(DRAFT_ID, event);

  expect(result).toEqual(confirmed);
  const [url, init] = fetchMock.mock.calls[0] as unknown as [
    string,
    RequestInit,
  ];
  expect(url).toBe(`/api/drafts/${DRAFT_ID}/confirm`);
  expect(init.method).toBe("POST");
  expect(new Headers(init.headers).get("content-type")).toBe(
    "application/json",
  );
  expect(JSON.parse(init.body as string)).toEqual(event);
});

test.each([
  [401, undefined, "signed-out"],
  [
    403,
    { detail: { code: "reconnect_required", message: "Reconnect" } },
    "reconnect",
  ],
  [403, { detail: "Origin not allowed" }, "unknown"],
  [404, { detail: "Draft not found" }, "not-found"],
  [
    409,
    { detail: { code: "confirm_in_progress", message: "Being added" } },
    "in-progress",
  ],
  [409, { detail: "Conflict" }, "unknown"],
  [502, { detail: "Google Calendar did not accept the event." }, "rejected"],
  [503, { detail: "Google Calendar is unavailable." }, "unavailable"],
  [500, undefined, "unknown"],
] as const)("status %i becomes %s", async (status, body, kind) => {
  respond(status, body);

  expect((await failure()).kind).toBe(kind);
});

test("a refused event carries the server's reasons without the pydantic prefix", async () => {
  respond(422, {
    detail: [
      {
        type: "value_error",
        loc: ["body"],
        msg: "Value error, 02:30 on 2027-03-28 does not exist in Europe/Berlin",
      },
      { type: "missing", loc: ["body", "title"], msg: "Field required" },
    ],
  });

  const error = await failure();

  expect(error.kind).toBe("invalid");
  expect(error.reasons).toEqual([
    "02:30 on 2027-03-28 does not exist in Europe/Berlin",
    "Field required",
  ]);
});

test("a 422 without readable reasons still counts as invalid", async () => {
  respond(422, { detail: "nope" });

  const error = await failure();

  expect(error.kind).toBe("invalid");
  expect(error.reasons).toEqual([]);
});

test("an unreachable backend is a network error", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => {
      throw new TypeError("failed");
    }),
  );

  expect((await failure()).kind).toBe("network");
});

test("a success without a link is not treated as created", async () => {
  respond(200, { id: DRAFT_ID, invited: [] });

  expect((await failure()).kind).toBe("unknown");
});
