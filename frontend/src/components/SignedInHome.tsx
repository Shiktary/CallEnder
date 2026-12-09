"use client";

import { useState } from "react";

import { EventInput } from "@/components/EventInput";
import { ReviewForm } from "@/components/ReviewForm";
import { primaryAction } from "@/components/buttons";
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
  const [reviewed, setReviewed] = useState<ReviewedEvent | null>(null);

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
        }}
        onSignedOut={onSignedOut}
      />
      {created !== null && (
        <ReviewForm
          key={created.id}
          created={created}
          onConfirm={setReviewed}
        />
      )}
      {reviewed !== null && (
        <p role="status" className="mt-6 text-lg text-slate">
          Everything checks out. Creating the event in Google Calendar is not
          built yet.
        </p>
      )}
    </section>
  );
}
