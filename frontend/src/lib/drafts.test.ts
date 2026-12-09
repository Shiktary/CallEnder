import { afterEach, expect, test, vi } from "vitest";

import {
  browserTimeZone,
  createDraft,
  DraftError,
  MAX_TEXT_LENGTH,
  textLength,
} from "@/lib/drafts";

const created = {
  id: "11111111-1111-1111-1111-111111111111",
  draft: {
    title: "Dentist",
    all_day: false,
    start_date: "2026-12-11",
    start_time: "14:00:00",
    end_date: null,
    end_time: null,
    time_zone: "Europe/Istanbul",
    location: null,
    description: null,
    guests: [],
    recurrence: null,
  },
  assumptions: ["Lasts 60 minutes"],
  warnings: [],
  html_link: null,
};

function respond(
  status: number,
  body?: unknown,
  headers?: Record<string, string>,
) {
  const fetchMock = vi.fn(
    async () =>
      new Response(body === undefined ? null : JSON.stringify(body), {
        status,
        headers,
      }),
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

async function failure(): Promise<DraftError> {
  try {
    await createDraft("anything", "Europe/Istanbul");
  } catch (error) {
    if (error instanceof DraftError) return error;
    throw error;
  }
  throw new Error("expected createDraft to fail");
}

afterEach(() => vi.unstubAllGlobals());

test("the text and the time zone are posted as JSON and the draft comes back", async () => {
  const fetchMock = respond(201, created);

  const result = await createDraft("dentist friday 2pm", "Europe/Istanbul");

  expect(result).toEqual(created);
  const [url, init] = fetchMock.mock.calls[0] as unknown as [
    string,
    RequestInit,
  ];
  expect(url).toBe("/api/drafts");
  expect(init.method).toBe("POST");
  expect(new Headers(init.headers).get("content-type")).toBe(
    "application/json",
  );
  expect(JSON.parse(init.body as string)).toEqual({
    text: "dentist friday 2pm",
    time_zone: "Europe/Istanbul",
  });
});

test.each([
  [401, "signed-out"],
  [422, "invalid"],
  [502, "unreadable"],
  [503, "unavailable"],
  [500, "unknown"],
  [404, "unknown"],
])("status %i is the %s error", async (status, kind) => {
  respond(status, { detail: "x" });

  expect((await failure()).kind).toBe(kind);
});

test("a 429 carries how long to wait", async () => {
  respond(429, { detail: "Too many requests" }, { "Retry-After": "42" });

  const error = await failure();

  expect(error.kind).toBe("rate-limited");
  expect(error.retryAfter).toBe(42);
});

test.each([[undefined], ["soon"], ["-3"], ["0"]])(
  "a 429 with Retry-After %s has no wait time",
  async (value) => {
    respond(
      429,
      {},
      value === undefined ? undefined : { "Retry-After": value },
    );

    expect((await failure()).retryAfter).toBeUndefined();
  },
);

test("a network failure is its own error", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => Promise.reject(new TypeError("down"))),
  );

  expect((await failure()).kind).toBe("network");
});

test.each([[{ id: 3 }], [{ id: "x", draft: null }], [null]])(
  "a success answer of the wrong shape is an unknown error",
  async (body) => {
    respond(201, body);

    expect((await failure()).kind).toBe("unknown");
  },
);

test("the browser time zone is an IANA name", () => {
  expect(browserTimeZone()).toBe(
    Intl.DateTimeFormat().resolvedOptions().timeZone,
  );
});

test("length counts characters the way the server does, ignoring outer spaces", () => {
  expect(MAX_TEXT_LENGTH).toBe(2000);
  expect(textLength("  hi  ")).toBe(2);
  expect(textLength("😀😀")).toBe(2);
});
