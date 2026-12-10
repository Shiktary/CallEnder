"use client";

import { useEffect, useId, useRef, useState, type ReactNode } from "react";

import { Notice } from "@/components/Notice";
import { primaryAction, quietAction } from "@/components/buttons";
import { ConfirmError, confirmDraft, type Confirmed } from "@/lib/confirm";
import type { ReviewedEvent } from "@/lib/event";
import { describeRecurrence } from "@/lib/recurrence";
import { describeWhen } from "@/lib/when";

const sheet = "mt-12 border border-rule bg-sheet p-5 sm:p-8";

// The event as it will appear (or now appears) in the calendar.
function Summary({ event, title }: { event: ReviewedEvent; title: ReactNode }) {
  return (
    <dl className="mt-6 grid gap-x-6 gap-y-3 text-lg sm:grid-cols-[8rem_1fr]">
      <dt className="font-semibold">Title</dt>
      <dd className="min-w-0 break-words">{title}</dd>
      <dt className="font-semibold">When</dt>
      <dd>{describeWhen(event)}</dd>
      {event.recurrence !== null && (
        <>
          <dt className="font-semibold">Repeats</dt>
          <dd>{describeRecurrence(event.recurrence)}</dd>
        </>
      )}
      {event.location !== null && (
        <>
          <dt className="font-semibold">Location</dt>
          <dd className="min-w-0 break-words">{event.location}</dd>
        </>
      )}
      {event.description !== null && (
        <>
          <dt className="font-semibold">Description</dt>
          <dd className="min-w-0 whitespace-pre-line break-words">
            {event.description}
          </dd>
        </>
      )}
    </dl>
  );
}

function Recipients({ label, emails }: { label: string; emails: string[] }) {
  const id = useId();
  return (
    <div className="mt-6">
      <p id={id} className="text-lg font-semibold">
        {label}
      </p>
      <ul
        aria-labelledby={id}
        className="mt-2 divide-y divide-rule border-y border-rule"
      >
        {emails.map((email) => (
          <li key={email} className="break-all py-2 text-lg">
            {email}
          </li>
        ))}
      </ul>
    </div>
  );
}

function problemFor(error: ConfirmError): ReactNode {
  switch (error.kind) {
    case "unavailable":
      return "Google Calendar is not responding. Nothing was added. Try again in a moment.";
    case "rejected":
      return "Google Calendar did not accept the event. Go back to editing, check the details and try again.";
    case "not-found":
      return "This draft no longer exists. Describe the event again to start a new one.";
    case "in-progress":
      return "This event is already being added. Check again in a moment.";
    case "network":
      return "The app could not be reached. Check your connection and try again.";
    case "reconnect":
      return (
        <>
          Google has stopped accepting this app&apos;s access to your calendar.
          Nothing was added. Reconnecting leaves this page, so your edits here
          will be lost.{" "}
          <a href="/api/auth/login" className="font-semibold underline">
            Reconnect Google
          </a>
        </>
      );
    case "invalid":
      return (
        <>
          The event was refused. Go back to editing and fix this:
          {error.reasons.length > 0 && (
            <ul className="mt-1 list-disc pl-6">
              {error.reasons.map((reason) => (
                <li key={reason}>{reason}</li>
              ))}
            </ul>
          )}
        </>
      );
    default:
      return "Something went wrong and nothing was added. Try again.";
  }
}

// The last look before writing to the calendar. Nothing is sent until the user presses
// Add to Google Calendar; going back leaves the form exactly as it was.
export function ConfirmStep({
  draftId,
  event,
  onBack,
  onAdded,
  onSignedOut,
}: {
  draftId: string;
  event: ReviewedEvent;
  onBack: () => void;
  onAdded: (result: Confirmed) => void;
  onSignedOut: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ConfirmError | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  // A reply that arrives after this step was left (a new draft) must not act.
  const live = useRef(true);

  useEffect(() => {
    live.current = true;
    heading.current?.focus();
    return () => {
      live.current = false;
    };
  }, []);

  async function add() {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      const result = await confirmDraft(draftId, event);
      if (live.current) onAdded(result);
    } catch (caught) {
      if (!live.current) return;
      const failure =
        caught instanceof ConfirmError ? caught : new ConfirmError("unknown");
      if (failure.kind === "signed-out") {
        onSignedOut();
        return;
      }
      setError(failure);
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="confirm-heading" className={sheet}>
      <h2
        id="confirm-heading"
        ref={heading}
        tabIndex={-1}
        className="text-2xl font-semibold tracking-tight"
      >
        Add this event?
      </h2>
      <Summary event={event} title={event.title} />
      {event.guests.length === 0 ? (
        <p className="mt-6 text-lg text-slate">No invitations will be sent.</p>
      ) : (
        <Recipients
          label={
            event.guests.length === 1
              ? "This person gets an invitation by email:"
              : `These ${event.guests.length} people each get an invitation by email:`
          }
          emails={event.guests}
        />
      )}
      {error !== null && (
        <Notice className="mt-6">{problemFor(error)}</Notice>
      )}
      <div className="mt-8 flex flex-wrap items-center gap-4">
        <button
          type="button"
          className={`${primaryAction} disabled:cursor-wait disabled:opacity-70`}
          disabled={busy}
          onClick={add}
        >
          {busy ? "Adding to Google Calendar…" : "Add to Google Calendar"}
        </button>
        <button
          type="button"
          className={`${quietAction} disabled:opacity-50`}
          disabled={busy}
          onClick={onBack}
        >
          Back to editing
        </button>
      </div>
    </section>
  );
}

// What was created, with the way to see it in Google Calendar.
export function EventAdded({ result }: { result: Confirmed }) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => heading.current?.focus(), []);

  return (
    <section aria-labelledby="added-heading" className={sheet}>
      <h2
        id="added-heading"
        ref={heading}
        tabIndex={-1}
        className="text-2xl font-semibold tracking-tight"
      >
        Added to Google Calendar
      </h2>
      <p role="status" className="sr-only">
        The event was added to Google Calendar.
      </p>
      <Summary
        event={result.draft}
        title={<mark className="marker">{result.draft.title}</mark>}
      />
      {result.invited.length > 0 && (
        <Recipients
          label="Google is emailing an invitation to:"
          emails={result.invited}
        />
      )}
      <a
        href={result.html_link}
        target="_blank"
        rel="noopener noreferrer"
        className={`${primaryAction} mt-8`}
      >
        Open in Google Calendar
      </a>
    </section>
  );
}
