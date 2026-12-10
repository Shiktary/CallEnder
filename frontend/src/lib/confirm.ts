import type { ReviewedEvent } from "@/lib/event";

// Asking the backend to create the reviewed event in Google Calendar. This is the only call
// in the app that writes to the calendar, and only the user's confirm button makes it.

export type Confirmed = {
  id: string;
  draft: ReviewedEvent;
  html_link: string;
  // Everyone Google was asked to send an invitation to.
  invited: string[];
};

export type ConfirmErrorKind =
  | "signed-out" // the session ended
  | "reconnect" // Google no longer accepts the app's access
  | "not-found" // the draft is gone or belongs to someone else
  | "in-progress" // another request is adding this draft: ask again shortly
  | "invalid" // the server refused the event: see reasons
  | "rejected" // Google refused the event
  | "unavailable" // Google is down or busy: try again
  | "network" // the backend could not be reached
  | "unknown";

export class ConfirmError extends Error {
  constructor(
    readonly kind: ConfirmErrorKind,
    readonly reasons: string[] = [],
  ) {
    super(kind);
  }
}

export async function confirmDraft(
  draftId: string,
  event: ReviewedEvent,
): Promise<Confirmed> {
  let response: Response;
  try {
    response = await fetch(`/api/drafts/${encodeURIComponent(draftId)}/confirm`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(event),
    });
  } catch {
    throw new ConfirmError("network");
  }
  if (response.status === 200) return readConfirmed(response);
  const body = await readJson(response);
  switch (response.status) {
    case 401:
      throw new ConfirmError("signed-out");
    case 403:
      throw new ConfirmError(
        hasCode(body, "reconnect_required") ? "reconnect" : "unknown",
      );
    case 404:
      throw new ConfirmError("not-found");
    case 409:
      throw new ConfirmError(
        hasCode(body, "confirm_in_progress") ? "in-progress" : "unknown",
      );
    case 422:
      throw new ConfirmError("invalid", reasonsOf(body));
    case 502:
      throw new ConfirmError("rejected");
    case 503:
      throw new ConfirmError("unavailable");
    default:
      throw new ConfirmError("unknown");
  }
}

async function readJson(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

function detailOf(body: unknown): unknown {
  return typeof body === "object" && body !== null && "detail" in body
    ? body.detail
    : undefined;
}

// The backend's errors that need their own handling carry {detail: {code, message}}.
function hasCode(body: unknown, code: string): boolean {
  const detail = detailOf(body);
  return (
    typeof detail === "object" &&
    detail !== null &&
    "code" in detail &&
    detail.code === code
  );
}

// FastAPI lists validation problems as {msg} objects; pydantic prefixes custom ones.
function reasonsOf(body: unknown): string[] {
  const detail = detailOf(body);
  if (!Array.isArray(detail)) return [];
  return detail.flatMap((item: unknown) =>
    typeof item === "object" &&
    item !== null &&
    "msg" in item &&
    typeof item.msg === "string"
      ? [item.msg.replace(/^Value error, /, "")]
      : [],
  );
}

async function readConfirmed(response: Response): Promise<Confirmed> {
  const body = await readJson(response);
  if (
    typeof body === "object" &&
    body !== null &&
    "html_link" in body &&
    typeof body.html_link === "string" &&
    "invited" in body &&
    Array.isArray(body.invited)
  ) {
    return body as Confirmed;
  }
  throw new ConfirmError("unknown");
}
