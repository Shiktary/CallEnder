"use client";

import { useState } from "react";

import { ConfirmStep, EventAdded } from "@/components/ConfirmStep";
import { EventInput } from "@/components/EventInput";
import { ReviewForm } from "@/components/ReviewForm";
import { primaryAction } from "@/components/buttons";
import type { Confirmed } from "@/lib/confirm";
import type { CreatedDraft } from "@/lib/drafts";
import type { ReviewedEvent } from "@/lib/event";

export function SignedInHome({
  googleConnected,
  onSignedOut,
}: {
  googleConnected: boolean;
  onSignedOut: () => void;
}) {
  const [created, setCreated] = useState<CreatedDraft | null>(null);
  // Set while the confirmation step is open.
  const [reviewed, setReviewed] = useState<ReviewedEvent | null>(null);
  const [added, setAdded] = useState<Confirmed | null>(null);

  if (!googleConnected) {
    return (
      <section className="max-w-2xl">
        <h1 className="text-4xl font-extrabold leading-[1.1] tracking-tight sm:text-5xl">
          Reconnect Google Calendar
        </h1>
        <p className="mt-6 text-lg text-slate">
          Google has stopped accepting this app&apos;s access to your calendar.
          While the app is in testing, that happens about every 7 days.
          Reconnect to keep adding events.
        </p>
        <a href="/api/auth/login" className={`${primaryAction} mt-8`}>
          Reconnect Google
        </a>
      </section>
    );
  }
  return (
    <section className="max-w-3xl">
      <h1 className="text-4xl font-extrabold leading-[1.1] tracking-tight sm:text-5xl">
        Describe an event
      </h1>
      <p className="mb-10 mt-6 max-w-xl text-lg text-slate">
        Say it the way you would to a person. You review everything before
        anything is added to your calendar.
      </p>
      <EventInput
        onCreated={(draft) => {
          setCreated(draft);
          setReviewed(null);
          setAdded(null);
        }}
        onSignedOut={onSignedOut}
      />
      {created !== null && added === null && (
        // Hidden, not removed, during the confirmation step, so going back or a failed
        // add returns to the user's edits exactly as they left them.
        <div hidden={reviewed !== null}>
          <ReviewForm
            key={created.id}
            created={created}
            onConfirm={setReviewed}
          />
        </div>
      )}
      {created !== null && reviewed !== null && added === null && (
        <ConfirmStep
          key={created.id}
          draftId={created.id}
          event={reviewed}
          onBack={() => setReviewed(null)}
          onAdded={setAdded}
          onSignedOut={onSignedOut}
        />
      )}
      {added !== null && <EventAdded result={added} />}
    </section>
  );
}
