"use client";

import { useRef, useState, type KeyboardEvent } from "react";

import { Notice } from "@/components/Notice";
import { primaryAction } from "@/components/buttons";
import {
  browserTimeZone,
  createDraft,
  DraftError,
  MAX_TEXT_LENGTH,
  textLength,
  type CreatedDraft,
} from "@/lib/drafts";

type Status =
  { kind: "idle" } | { kind: "loading" } | { kind: "error"; error: DraftError };

// Show a running count once the text is close to the limit.
const COUNT_FROM = Math.floor(MAX_TEXT_LENGTH * 0.9);

function plural(count: number, word: string): string {
  return `${count} ${word}${count === 1 ? "" : "s"}`;
}

function describe(error: DraftError): string {
  switch (error.kind) {
    case "rate-limited":
      return error.retryAfter === undefined
        ? "Too many requests. Try again in a little while."
        : `Too many requests. Try again in ${plural(error.retryAfter, "second")}.`;
    case "unavailable":
      return "The assistant is unavailable right now. Try again.";
    case "unreadable":
      return "The assistant couldn't understand that. Try rephrasing it.";
    case "invalid":
      return "Check the text and try again.";
    case "network":
      return "Can't reach the server. Check that the app is running, then try again.";
    default:
      return "Something went wrong. Try again.";
  }
}

// The box where an event is described. It sends the text and the browser's time zone, and
// reports the draft or an ended session to the page; it never writes to the calendar.
export function EventInput({
  onCreated,
  onSignedOut,
}: {
  onCreated: (created: CreatedDraft) => void;
  onSignedOut: () => void;
}) {
  const [text, setText] = useState("");
  const [status, setStatus] = useState<Status>({ kind: "idle" });
  // Set synchronously, so two quick submits cannot both pass the check on `status`.
  const inFlight = useRef(false);

  const length = textLength(text);
  const over = length - MAX_TEXT_LENGTH;
  const loading = status.kind === "loading";
  const canSubmit = length > 0 && over <= 0 && !loading;

  async function submit() {
    if (!canSubmit || inFlight.current) return;
    inFlight.current = true;
    setStatus({ kind: "loading" });
    try {
      const created = await createDraft(text, browserTimeZone());
      setStatus({ kind: "idle" });
      onCreated(created);
    } catch (error) {
      if (error instanceof DraftError && error.kind === "signed-out") {
        setStatus({ kind: "idle" });
        onSignedOut();
      } else {
        setStatus({
          kind: "error",
          error:
            error instanceof DraftError ? error : new DraftError("unknown"),
        });
      }
    } finally {
      inFlight.current = false;
    }
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      void submit();
    }
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void submit();
      }}
      aria-busy={loading}
    >
      <label htmlFor="event-text" className="block text-lg font-semibold">
        Describe the event
      </label>
      <textarea
        id="event-text"
        value={text}
        rows={4}
        readOnly={loading}
        aria-invalid={over > 0}
        placeholder="Lunch with sam@example.com next Friday at 1pm at Cafe Nero"
        onChange={(event) => {
          setText(event.target.value);
          if (status.kind === "error") setStatus({ kind: "idle" });
        }}
        onKeyDown={handleKeyDown}
        className="mt-3 block min-h-44 w-full resize-y border border-rule bg-sheet p-4 text-2xl font-semibold leading-snug placeholder:font-normal placeholder:text-slate/70"
      />
      <div className="mt-2 flex flex-wrap justify-between gap-x-6 text-base text-slate">
        <span>Press Ctrl+Enter to create the draft.</span>
        {length >= COUNT_FROM && over <= 0 && (
          <span>
            {length} of {MAX_TEXT_LENGTH}
          </span>
        )}
      </div>
      {over > 0 && (
        <Notice className="mt-4">
          The description is {plural(over, "character")} over the{" "}
          {MAX_TEXT_LENGTH}-character limit. Shorten it to continue.
        </Notice>
      )}
      {status.kind === "error" && (
        <Notice className="mt-4">{describe(status.error)}</Notice>
      )}
      <div className="mt-6 flex flex-wrap items-center gap-x-6 gap-y-3">
        <button
          type="submit"
          disabled={!canSubmit}
          className={`${primaryAction} disabled:cursor-not-allowed disabled:bg-slate/50`}
        >
          {loading ? "Creating draft…" : "Create draft"}
        </button>
        {loading && (
          <p role="status" className="text-lg text-slate">
            Reading your description…
          </p>
        )}
      </div>
    </form>
  );
}
