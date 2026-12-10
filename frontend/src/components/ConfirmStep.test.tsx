import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { SessionGate } from "@/components/SessionGate";

type Reply = { status: number; body?: unknown };

const DRAFT_ID = "11111111-1111-1111-1111-111111111111";
const CONFIRM_URL = `/api/drafts/${DRAFT_ID}/confirm`;
const LINK = "https://www.google.com/calendar/event?eid=abc";

function draftWith(guests: string[]) {
  return {
    id: DRAFT_ID,
    draft: {
      title: "Dentist",
      all_day: false,
      start_date: "2026-12-11",
      start_time: "14:00:00",
      end_date: "2026-12-11",
      end_time: "15:00:00",
      time_zone: "Europe/Istanbul",
      location: "Main St 5",
      description: null,
      guests,
      recurrence: null,
    },
    assumptions: [],
    warnings: [],
    html_link: null,
  };
}

function confirmedWith(guests: string[]): Reply {
  return {
    status: 200,
    body: {
      ...draftWith(guests),
      html_link: LINK,
      invited: guests,
    },
  };
}

// Serves the session, the parse and then each confirm reply in turn.
function serve(guests: string[], ...confirms: Reply[]) {
  // init is unused here but typed so tests can read the request body.
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const reply: Reply =
      url === "/api/auth/me"
        ? {
            status: 200,
            body: { email: "ada@example.com", google_connected: true },
          }
        : url === "/api/drafts"
          ? { status: 201, body: draftWith(guests) }
          : url === CONFIRM_URL
            ? (confirms.shift() ?? { status: 500 })
            : { status: 204 };
    return new Response(reply.body ? JSON.stringify(reply.body) : null, {
      status: reply.status,
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

const confirmCalls = (fetchMock: ReturnType<typeof serve>) =>
  fetchMock.mock.calls.filter(([url]) => url === CONFIRM_URL);

beforeEach(() => window.history.replaceState(null, "", "/"));
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

// Signs in, parses a description and presses Confirm event on the valid form.
async function reachConfirmStep() {
  render(<SessionGate />);
  await act(async () => {});
  fireEvent.change(screen.getByLabelText("Describe the event"), {
    target: { value: "dentist" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Create draft" }));
  await waitFor(() => expect(screen.getByLabelText("Title")).toBeDefined());
  fireEvent.change(screen.getByLabelText("Title"), {
    target: { value: "Dentist checkup" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Confirm event" }));
}

const add = () =>
  fireEvent.click(
    screen.getByRole("button", { name: "Add to Google Calendar" }),
  );

test("confirming the form only shows a summary: nothing is sent to the calendar", async () => {
  const fetchMock = serve(["sam@example.com"]);

  await reachConfirmStep();

  expect(
    screen.getByRole("heading", { name: "Add this event?" }),
  ).toBeDefined();
  expect(screen.getByText("Dentist checkup")).toBeDefined();
  expect(
    screen.getByText(
      "Friday, December 11, 2026, 14:00 to 15:00 (Europe/Istanbul)",
    ),
  ).toBeDefined();
  expect(screen.getByText("Main St 5")).toBeDefined();
  expect(confirmCalls(fetchMock)).toHaveLength(0);
});

test("every invitation recipient is listed before adding", async () => {
  serve(["sam@example.com", "kim@example.org"]);

  await reachConfirmStep();

  const list = screen.getByRole("list", { name: /invitation by email/i });
  expect(
    [...list.querySelectorAll("li")].map((li) => li.textContent),
  ).toEqual(["sam@example.com", "kim@example.org"]);
});

test("with no guests the summary says no invitations are sent", async () => {
  serve([]);

  await reachConfirmStep();

  expect(screen.getByText("No invitations will be sent.")).toBeDefined();
});

test("going back to editing sends nothing and keeps the edits", async () => {
  const fetchMock = serve([]);

  await reachConfirmStep();
  fireEvent.click(screen.getByRole("button", { name: "Back to editing" }));

  expect((screen.getByLabelText("Title") as HTMLInputElement).value).toBe(
    "Dentist checkup",
  );
  expect(screen.queryByRole("heading", { name: "Add this event?" })).toBeNull();
  expect(confirmCalls(fetchMock)).toHaveLength(0);
});

test("adding sends the reviewed event once and links to it", async () => {
  const fetchMock = serve(["sam@example.com"], confirmedWith(["sam@example.com"]));

  await reachConfirmStep();
  const button = screen.getByRole("button", { name: "Add to Google Calendar" });
  fireEvent.click(button);
  fireEvent.click(button);

  const link = await screen.findByRole("link", {
    name: "Open in Google Calendar",
  });
  expect(link.getAttribute("href")).toBe(LINK);
  expect(confirmCalls(fetchMock)).toHaveLength(1);
  const init = confirmCalls(fetchMock)[0][1] as RequestInit;
  expect(JSON.parse(init.body as string)).toMatchObject({
    title: "Dentist checkup",
    guests: ["sam@example.com"],
  });
  expect(
    screen.getByRole("heading", { name: "Added to Google Calendar" }),
  ).toBeDefined();
  expect(screen.getByText(/sam@example\.com/)).toBeDefined();
  expect(screen.queryByLabelText("Title")).toBeNull();
});

test("while adding, the button says so and cannot be pressed again", async () => {
  let release: (value: Response) => void = () => {};
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) =>
      url === CONFIRM_URL
        ? new Promise<Response>((resolve) => {
            release = resolve;
          })
        : url === "/api/drafts"
          ? new Response(JSON.stringify(draftWith([])), { status: 201 })
          : new Response(
              JSON.stringify({ email: "a@b.c", google_connected: true }),
              { status: 200 },
            ),
    ),
  );

  await reachConfirmStep();
  add();

  const busy = screen.getByRole("button", { name: /adding/i });
  expect(busy.hasAttribute("disabled")).toBe(true);
  expect(
    screen.getByRole("button", { name: "Back to editing" }).hasAttribute(
      "disabled",
    ),
  ).toBe(true);
  await act(async () =>
    release(new Response(JSON.stringify(confirmedWith([]).body), { status: 200 })),
  );
});

test.each([
  [{ status: 503 }, /Google Calendar is not responding/],
  [{ status: 502 }, /Google Calendar did not accept/],
  [{ status: 404 }, /draft no longer exists/],
  [
    { status: 409, body: { detail: { code: "confirm_in_progress" } } },
    /already being added/,
  ],
  [{ status: 500 }, /went wrong/],
] as const)(
  "a failure (%o) is explained, and the edits are still there",
  async (reply, message) => {
    serve([], reply);

    await reachConfirmStep();
    add();

    await waitFor(() =>
      expect(screen.getByRole("alert").textContent).toMatch(message),
    );
    expect(screen.queryByRole("link", { name: /Open in Google/ })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Back to editing" }));
    expect((screen.getByLabelText("Title") as HTMLInputElement).value).toBe(
      "Dentist checkup",
    );
  },
);

test("a temporary failure can be retried from the summary", async () => {
  const fetchMock = serve([], { status: 503 }, confirmedWith([]));

  await reachConfirmStep();
  add();
  await screen.findByRole("alert");
  add();

  await screen.findByRole("link", { name: "Open in Google Calendar" });
  expect(confirmCalls(fetchMock)).toHaveLength(2);
});

test("an add already under way can be checked again for its result", async () => {
  // The server answers 409 while another request is adding this draft; asking again
  // afterwards returns the event that request created.
  const fetchMock = serve(
    [],
    { status: 409, body: { detail: { code: "confirm_in_progress" } } },
    confirmedWith([]),
  );

  await reachConfirmStep();
  add();
  await screen.findByRole("alert");
  add();

  await screen.findByRole("link", { name: "Open in Google Calendar" });
  expect(confirmCalls(fetchMock)).toHaveLength(2);
});

test("a refused event shows the server's reasons", async () => {
  serve([], {
    status: 422,
    body: {
      detail: [
        {
          type: "value_error",
          loc: ["body"],
          msg: "Value error, 02:30 on 2027-03-28 does not exist in Europe/Berlin",
        },
      ],
    },
  });

  await reachConfirmStep();
  add();

  await waitFor(() =>
    expect(screen.getByRole("alert").textContent).toMatch(
      "02:30 on 2027-03-28 does not exist in Europe/Berlin",
    ),
  );
});

test("a lost Google connection offers reconnecting", async () => {
  serve([], {
    status: 403,
    body: { detail: { code: "reconnect_required", message: "x" } },
  });

  await reachConfirmStep();
  add();

  const link = await screen.findByRole("link", { name: "Reconnect Google" });
  expect(link.getAttribute("href")).toBe("/api/auth/login");
});

test("an ended session goes back to the signed-out page", async () => {
  serve([], { status: 401 });

  await reachConfirmStep();
  add();

  await screen.findByRole("link", { name: "Sign in with Google" });
});

test("after adding, a new description starts over", async () => {
  serve([], confirmedWith([]));

  await reachConfirmStep();
  add();
  await screen.findByRole("link", { name: "Open in Google Calendar" });
  fireEvent.click(screen.getByRole("button", { name: "Create draft" }));

  await waitFor(() =>
    expect((screen.getByLabelText("Title") as HTMLInputElement).value).toBe(
      "Dentist",
    ),
  );
  expect(
    screen.queryByRole("heading", { name: "Added to Google Calendar" }),
  ).toBeNull();
});
