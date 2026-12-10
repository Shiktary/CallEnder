import { afterEach, expect, test, vi } from "vitest";

import {
  authErrorMessage,
  loadSession,
  signOut,
  signOutEverywhere,
} from "@/lib/session";

function respond(status: number, body?: unknown) {
  const fetchMock = vi.fn(
    async () => new Response(body ? JSON.stringify(body) : null, { status }),
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => vi.unstubAllGlobals());

test("a 401 from /api/auth/me means signed out", async () => {
  const fetchMock = respond(401, { detail: "Not signed in" });

  expect(await loadSession()).toEqual({ status: "signed-out" });
  expect(fetchMock).toHaveBeenCalledWith(
    "/api/auth/me",
    expect.objectContaining({ cache: "no-store" }),
  );
});

test("a signed-in answer gives the email and the Google connection state", async () => {
  respond(200, { email: "a@example.com", google_connected: false });

  expect(await loadSession()).toEqual({
    status: "signed-in",
    email: "a@example.com",
    googleConnected: false,
  });
});

test.each([
  ["a server error", () => respond(500)],
  ["an answer of the wrong shape", () => respond(200, { email: 3 })],
  [
    "a network failure",
    () =>
      vi.stubGlobal(
        "fetch",
        vi.fn(async () => Promise.reject(new TypeError("down"))),
      ),
  ],
])("%s is an error, not a signed-out state", async (_name, arrange) => {
  arrange();

  await expect(loadSession()).rejects.toThrow();
});

test("sign out posts to the logout endpoint", async () => {
  const fetchMock = respond(204);

  await signOut();

  expect(fetchMock).toHaveBeenCalledWith(
    "/api/auth/logout",
    expect.objectContaining({ method: "POST" }),
  );
});

test("a failed sign out throws", async () => {
  respond(500);

  await expect(signOut()).rejects.toThrow();
});

test("signing out everywhere posts to the logout-all endpoint", async () => {
  const fetchMock = respond(204);

  await expect(signOutEverywhere()).resolves.toBe("everywhere");

  expect(fetchMock).toHaveBeenCalledWith(
    "/api/auth/logout-all",
    expect.objectContaining({ method: "POST" }),
  );
});

test("signing out everywhere without a session cannot end the other browsers", async () => {
  // 401: this browser's session had already ended, so the server could not tell whose
  // sessions to end. The user is signed out here, but nothing else was done.
  respond(401);

  await expect(signOutEverywhere()).resolves.toBe("already-signed-out");
});

test("a failed sign out everywhere throws", async () => {
  respond(500);

  await expect(signOutEverywhere()).rejects.toThrow();
});

test.each([
  ["invalid_state", /expired/i],
  ["access_denied", /cancel/i],
  ["not_allowed", /tester list/i],
  ["calendar_permission", /calendar access/i],
  ["sign_in_failed", /try again/i],
  ["something_new", /try again/i],
])("auth error %s has a plain message", (reason, pattern) => {
  expect(authErrorMessage(reason)).toMatch(pattern);
});
