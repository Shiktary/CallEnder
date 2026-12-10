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

function serve(
  me: Reply | (() => Reply),
  logout: Reply = { status: 204 },
  logoutAll: Reply = { status: 204 },
) {
  const fetchMock = vi.fn(async (url: string) => {
    const reply =
      url === "/api/auth/logout"
        ? logout
        : url === "/api/auth/logout-all"
          ? logoutAll
          : typeof me === "function"
          ? me()
          : me;
    return new Response(reply.body ? JSON.stringify(reply.body) : null, {
      status: reply.status,
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

const signedOut: Reply = { status: 401, body: { detail: "Not signed in" } };
const signedIn: Reply = {
  status: 200,
  body: { email: "ada@example.com", google_connected: true },
};
const needsReconnect: Reply = {
  status: 200,
  body: { email: "ada@example.com", google_connected: false },
};

beforeEach(() => window.history.replaceState(null, "", "/"));
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function open() {
  render(<SessionGate />);
  await act(async () => {});
}

test("while the session loads the page says so and is marked busy", () => {
  serve(signedOut);

  render(<SessionGate />);

  expect(screen.getByRole("status").textContent).toMatch(/checking/i);
  expect(screen.getByRole("main").getAttribute("aria-busy")).toBe("true");
});

test("signed out: a heading, the example, and a sign-in link to the backend", async () => {
  serve(signedOut);

  await open();

  expect(screen.getByRole("heading", { level: 1 })).toBeDefined();
  expect(screen.getAllByText(/sam@example\.com/).length).toBe(2);
  const link = screen.getByRole("link", { name: "Sign in with Google" });
  expect(link.getAttribute("href")).toBe("/api/auth/login");
  expect(screen.queryByRole("button", { name: "Sign out" })).toBeNull();
});

test("signed in: the email and a sign-out button, with no reconnect prompt", async () => {
  serve(signedIn);

  await open();

  expect(screen.getAllByText("ada@example.com").length).toBeGreaterThan(0);
  expect(screen.getByRole("button", { name: "Sign out" })).toBeDefined();
  expect(screen.getByRole("heading", { level: 1 })).toBeDefined();
  expect(screen.queryByRole("link", { name: /reconnect/i })).toBeNull();
});

test("signed in without a Google connection: reconnect is offered and sign out still works", async () => {
  serve(needsReconnect);

  await open();

  const reconnect = screen.getByRole("link", { name: "Reconnect Google" });
  expect(reconnect.getAttribute("href")).toBe("/api/auth/login");
  expect(screen.getByRole("button", { name: "Sign out" })).toBeDefined();
});

test.each([
  ["a server error", { status: 500 }],
  ["a network failure", null],
])("%s shows a retry that loads the session again", async (_name, failure) => {
  let calls = 0;
  const fetchMock = vi.fn(async () => {
    calls += 1;
    if (calls === 1) {
      if (failure === null) throw new TypeError("down");
      return new Response(null, { status: failure.status });
    }
    return new Response(JSON.stringify({ detail: "Not signed in" }), {
      status: 401,
    });
  });
  vi.stubGlobal("fetch", fetchMock);

  await open();
  expect(screen.getByRole("alert").textContent).toMatch(
    /can.t reach the server/i,
  );
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));

  await waitFor(() =>
    expect(
      screen.getByRole("link", { name: "Sign in with Google" }),
    ).toBeDefined(),
  );
  expect(screen.queryByRole("alert")).toBeNull();
});

test("signing out ends the session and shows the signed-out page", async () => {
  const fetchMock = serve(() =>
    fetchMock.mock.calls.some(([u]) => u === "/api/auth/logout")
      ? signedOut
      : signedIn,
  );

  await open();
  fireEvent.click(screen.getByRole("button", { name: "Sign out" }));

  await waitFor(() =>
    expect(
      screen.getByRole("link", { name: "Sign in with Google" }),
    ).toBeDefined(),
  );
  expect(fetchMock).toHaveBeenCalledWith(
    "/api/auth/logout",
    expect.objectContaining({ method: "POST" }),
  );
});

test("a failed sign out says so and keeps the user signed in", async () => {
  serve(signedIn, { status: 500 });

  await open();
  fireEvent.click(screen.getByRole("button", { name: "Sign out" }));

  await waitFor(() =>
    expect(screen.getByRole("alert").textContent).toMatch(/couldn.t sign out/i),
  );
  expect(screen.getByRole("button", { name: "Sign out" })).toBeDefined();
});

test("signing out everywhere ends every session and says so", async () => {
  const fetchMock = serve(signedIn);

  await open();
  fireEvent.click(screen.getByRole("button", { name: "Sign out everywhere" }));

  await waitFor(() =>
    expect(
      screen.getByRole("link", { name: "Sign in with Google" }),
    ).toBeDefined(),
  );
  expect(screen.getByRole("status").textContent).toBe(
    "You're signed out in every browser.",
  );
  expect(screen.queryByRole("alert")).toBeNull();
  expect(fetchMock).toHaveBeenCalledWith(
    "/api/auth/logout-all",
    expect.objectContaining({ method: "POST" }),
  );
});

test("signing out everywhere after the session ended does not claim the others ended", async () => {
  serve(signedIn, { status: 204 }, signedOut);

  await open();
  fireEvent.click(screen.getByRole("button", { name: "Sign out everywhere" }));

  await waitFor(() =>
    expect(
      screen.getByRole("link", { name: "Sign in with Google" }),
    ).toBeDefined(),
  );
  expect(screen.queryByText(/every browser/)).toBeNull();
});

test("a failed sign out everywhere says so and keeps the user signed in", async () => {
  serve(signedIn, { status: 204 }, { status: 500 });

  await open();
  fireEvent.click(screen.getByRole("button", { name: "Sign out everywhere" }));

  await waitFor(() =>
    expect(screen.getByRole("alert").textContent).toBe(
      "Couldn't sign out everywhere. Try again.",
    ),
  );
  expect(screen.getByRole("button", { name: "Sign out everywhere" })).toBeDefined();
});

test("a sign-in error from the redirect is explained once and removed from the address", async () => {
  window.history.replaceState(null, "", "/?auth_error=not_allowed");
  serve(signedOut);

  await open();

  expect(screen.getByRole("alert").textContent).toMatch(/tester list/i);
  expect(window.location.search).toBe("");
  expect(
    screen.getByRole("link", { name: "Sign in with Google" }),
  ).toBeDefined();
});

test("an unknown sign-in error code still gets a plain message", async () => {
  window.history.replaceState(null, "", "/?auth_error=%3Cscript%3E");
  serve(signedOut);

  await open();

  expect(screen.getByRole("alert").textContent).toMatch(/try again/i);
  expect(screen.getByRole("alert").textContent).not.toMatch(/script/);
});

test("no alert is shown when nothing went wrong", async () => {
  serve(signedOut);

  await open();

  expect(screen.queryByRole("alert")).toBeNull();
});

test("keyboard: a skip link comes first, and the actions are real focusable controls", async () => {
  serve(signedIn);

  await open();

  const focusable = Array.from(
    document.querySelectorAll<HTMLElement>(
      "a[href], button:not([disabled]), [tabindex]",
    ),
  );
  expect(focusable[0].textContent).toMatch(/skip to content/i);
  expect(focusable[0].getAttribute("href")).toBe("#main");
  expect(document.getElementById("main")).not.toBeNull();
  const signOutButton = screen.getByRole("button", { name: "Sign out" });
  signOutButton.focus();
  expect(document.activeElement).toBe(signOutButton);
  const everywhere = screen.getByRole("button", { name: "Sign out everywhere" });
  expect(focusable).toContain(everywhere);
  expect(everywhere.getAttribute("type")).toBe("button");
  everywhere.focus();
  expect(document.activeElement).toBe(everywhere);
  expect(focusable.every((el) => el.getAttribute("tabindex") !== "-1")).toBe(
    true,
  );
});

const draft = {
  id: "11111111-1111-1111-1111-111111111111",
  draft: {
    title: "Dentist",
    all_day: false,
    start_date: "2026-12-11",
    start_time: "14:00:00",
    end_date: null,
    end_time: null,
    time_zone: "Europe/Istanbul",
    location: "Main St 5",
    description: null,
    guests: ["sam@example.com"],
    recurrence: null,
  },
  assumptions: ["Lasts 60 minutes"],
  warnings: ["No year given"],
  html_link: null,
};

function serveParse(parse: Reply) {
  const fetchMock = vi.fn(async (url: string) => {
    const reply =
      url === "/api/drafts"
        ? parse
        : url === "/api/auth/me"
          ? signedIn
          : { status: 204 };
    return new Response(reply.body ? JSON.stringify(reply.body) : null, {
      status: reply.status,
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

test("signed in and connected: the event box is the page", async () => {
  serve(signedIn);

  await open();

  expect(screen.getByRole("heading", { level: 1 }).textContent).toMatch(
    /describe an event/i,
  );
  expect(screen.getByLabelText("Describe the event")).toBeDefined();
});

test("a created draft is shown with its assumptions and warnings", async () => {
  serveParse({ status: 201, body: draft });

  await open();
  fireEvent.change(screen.getByLabelText("Describe the event"), {
    target: { value: "dentist" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Create draft" }));

  await waitFor(() =>
    expect(screen.getByDisplayValue("Dentist")).toBeDefined(),
  );
  expect(screen.getByText(/Lasts 60 minutes/)).toBeDefined();
  expect(screen.getByText(/No year given/)).toBeDefined();
  expect(screen.getByText(/sam@example\.com/)).toBeDefined();
});

test("a parse answered with 401 sends the user back to the signed-out page", async () => {
  serveParse({ status: 401, body: { detail: "Not signed in" } });

  await open();
  fireEvent.change(screen.getByLabelText("Describe the event"), {
    target: { value: "dentist" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Create draft" }));

  await waitFor(() =>
    expect(
      screen.getByRole("link", { name: "Sign in with Google" }),
    ).toBeDefined(),
  );
  expect(screen.queryByLabelText("Describe the event")).toBeNull();
});

test("the reconnect page has no event box", async () => {
  serve(needsReconnect);

  await open();

  expect(screen.queryByLabelText("Describe the event")).toBeNull();
});
