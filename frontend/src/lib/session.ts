// What the browser knows about the user, learned from the backend through the /api proxy.
// No token is ever visible here: the session cookie is HttpOnly and sent by the browser.

export type Session =
  | { status: "signed-out" }
  | { status: "signed-in"; email: string; googleConnected: boolean };

export async function loadSession(): Promise<Session> {
  const response = await fetch("/api/auth/me", { cache: "no-store" });
  if (response.status === 401) return { status: "signed-out" };
  if (!response.ok) throw new Error(`Session check failed with status ${response.status}`);
  const body: unknown = await response.json();
  if (
    typeof body === "object" &&
    body !== null &&
    "email" in body &&
    typeof body.email === "string" &&
    "google_connected" in body &&
    typeof body.google_connected === "boolean"
  ) {
    return { status: "signed-in", email: body.email, googleConnected: body.google_connected };
  }
  throw new Error("Session check returned an unexpected answer");
}

export async function signOut(): Promise<void> {
  const response = await fetch("/api/auth/logout", { method: "POST" });
  if (!response.ok) throw new Error(`Sign out failed with status ${response.status}`);
}

// The backend redirects failed sign-ins to /?auth_error=<reason>. Anything it did not
// send us, including text someone typed into the address bar, gets the generic message.
const AUTH_ERRORS: Record<string, string> = {
  invalid_state: "The sign-in expired before it finished. Start again.",
  access_denied: "Google sign-in was cancelled. Try again when you are ready.",
  not_allowed: "That Google account is not on the tester list.",
  calendar_permission:
    "Calendar access was not granted. Sign in again and allow access to your calendar.",
  sign_in_failed: "Sign-in did not work. Try again.",
};

export function authErrorMessage(reason: string): string {
  return Object.hasOwn(AUTH_ERRORS, reason) ? AUTH_ERRORS[reason] : AUTH_ERRORS.sign_in_failed;
}

// Ends every session of this user, in every browser. On 401 this browser's session had
// already ended, so the server could not tell whose sessions to end: the user is signed
// out here, but the other browsers were not touched.
export async function signOutEverywhere(): Promise<"everywhere" | "already-signed-out"> {
  const response = await fetch("/api/auth/logout-all", { method: "POST" });
  if (response.status === 204) return "everywhere";
  if (response.status === 401) return "already-signed-out";
  throw new Error(`Sign out everywhere failed with status ${response.status}`);
}
