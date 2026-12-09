import type { RecurrenceRule } from "@/lib/recurrence";

// Asking the backend to turn a description into a draft. The browser talks to /api only;
// the backend holds the Gemini key and the Google tokens.

// The server's limit on the description, in characters (Unicode code points).
export const MAX_TEXT_LENGTH = 2000;

export type DraftFields = {
  title: string | null;
  all_day: boolean;
  start_date: string | null;
  start_time: string | null;
  end_date: string | null;
  end_time: string | null;
  time_zone: string;
  location: string | null;
  description: string | null;
  guests: string[];
  recurrence: RecurrenceRule | null;
};

export type CreatedDraft = {
  id: string;
  draft: DraftFields;
  assumptions: string[];
  warnings: string[];
  html_link: string | null;
};

export type DraftErrorKind =
  | "signed-out" // the session ended
  | "rate-limited" // too many requests
  | "unavailable" // the model is down or busy: try again
  | "unreadable" // the model's answer was no use: rephrase
  | "invalid" // the server refused the text or time zone
  | "network" // the backend could not be reached
  | "unknown";

export class DraftError extends Error {
  constructor(
    readonly kind: DraftErrorKind,
    readonly retryAfter?: number,
  ) {
    super(kind);
  }
}

export function textLength(text: string): number {
  return [...text.trim()].length;
}

export function browserTimeZone(): string {
  return Intl.DateTimeFormat().resolvedOptions().timeZone;
}

export async function createDraft(text: string, timeZone: string): Promise<CreatedDraft> {
  let response: Response;
  try {
    response = await fetch("/api/drafts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, time_zone: timeZone }),
    });
  } catch {
    throw new DraftError("network");
  }
  if (response.status === 201) return readCreated(response);
  throw new DraftError(kindOf(response.status), retryAfterOf(response));
}

function kindOf(status: number): DraftErrorKind {
  switch (status) {
    case 401:
      return "signed-out";
    case 422:
      return "invalid";
    case 429:
      return "rate-limited";
    case 502:
      return "unreadable";
    case 503:
      return "unavailable";
    default:
      return "unknown";
  }
}

function retryAfterOf(response: Response): number | undefined {
  if (response.status !== 429) return undefined;
  const seconds = Number(response.headers.get("Retry-After"));
  return Number.isInteger(seconds) && seconds > 0 ? seconds : undefined;
}

async function readCreated(response: Response): Promise<CreatedDraft> {
  try {
    const body: unknown = await response.json();
    if (
      typeof body === "object" &&
      body !== null &&
      "id" in body &&
      typeof body.id === "string" &&
      "draft" in body &&
      typeof body.draft === "object" &&
      body.draft !== null &&
      "assumptions" in body &&
      Array.isArray(body.assumptions) &&
      "warnings" in body &&
      Array.isArray(body.warnings)
    ) {
      return body as CreatedDraft;
    }
  } catch {
    // Falls through to the error below.
  }
  throw new DraftError("unknown");
}
