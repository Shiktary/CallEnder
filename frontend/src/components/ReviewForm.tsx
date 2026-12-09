"use client";

import { useId, useMemo, useState } from "react";

import { Field } from "@/components/Field";
import { GuestEditor } from "@/components/GuestEditor";
import { RepeatEditor } from "@/components/RepeatEditor";
import { primaryAction } from "@/components/buttons";
import type { CreatedDraft } from "@/lib/drafts";
import { describeRecurrence } from "@/lib/recurrence";
import {
  FIELD_ORDER,
  formFromDraft,
  ruleFromRepeat,
  toReviewedEvent,
  validateForm,
  type EventForm,
  type ReviewedEvent,
} from "@/lib/event";

function timeZoneNames(own: string): string[] {
  const names = new Set<string>(Intl.supportedValuesOf("timeZone"));
  names.add("UTC");
  if (own !== "") names.add(own);
  return [...names].sort();
}

// Where the user checks and corrects the assistant's draft. Problems are shown as soon as
// they exist, and confirming is refused until none are left. Writing to the calendar is
// the caller's job: this only reports the reviewed event.
export function ReviewForm({
  created,
  onConfirm,
}: {
  created: CreatedDraft;
  onConfirm: (event: ReviewedEvent) => void;
}) {
  const { draft, assumptions, warnings } = created;
  const base = useId();
  const [form, setForm] = useState<EventForm>(() => formFromDraft(draft));
  const [attempted, setAttempted] = useState(false);
  const zones = useMemo(
    () => timeZoneNames(draft.time_zone),
    [draft.time_zone],
  );

  const errors = validateForm(form);
  const errorCount = Object.keys(errors).length;
  const repeatRule =
    errors.repeatInterval ||
    errors.repeatCount ||
    errors.repeatUntil ||
    errors.repeatWeekdays
      ? null
      : ruleFromRepeat(form.repeat);
  const idOf = (key: string) => `${base}-${key}`;
  const set = <K extends keyof EventForm>(key: K, value: EventForm[K]) =>
    setForm((current) => ({ ...current, [key]: value }));

  function submit() {
    setAttempted(true);
    const first = FIELD_ORDER.find((key) => errors[key] !== undefined);
    if (first !== undefined) {
      document.getElementById(idOf(first))?.focus();
      return;
    }
    onConfirm(toReviewedEvent(form));
  }

  return (
    <form
      aria-labelledby={idOf("heading")}
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
      className="mt-12 border border-rule bg-sheet p-5 sm:p-8"
    >
      <h2
        id={idOf("heading")}
        className="text-2xl font-semibold tracking-tight"
      >
        Review the event
      </h2>

      {assumptions.length > 0 && (
        <div className="mt-4 text-lg text-amber">
          <p className="font-semibold">The assistant assumed:</p>
          <ul className="list-disc pl-6">
            {assumptions.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
      )}
      {warnings.length > 0 && (
        <div className="mt-4 text-lg text-amber">
          <p className="font-semibold">Check before confirming:</p>
          <ul className="list-disc pl-6">
            {warnings.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="mt-6 grid gap-5 sm:grid-cols-2">
        <div className="sm:col-span-2">
          <Field
            id={idOf("title")}
            error={errors.title}
            label="Title"
            input={(props) => (
              <input
                {...props}
                type="text"
                value={form.title}
                onChange={(event) => set("title", event.target.value)}
              />
            )}
          />
        </div>

        <label className="flex items-center gap-3 text-base font-semibold sm:col-span-2">
          <input
            type="checkbox"
            checked={form.allDay}
            onChange={(event) => set("allDay", event.target.checked)}
            className="size-5 accent-ink"
          />
          All day
        </label>

        <Field
          id={idOf("startDate")}
          error={errors.startDate}
          label="Start date"
          input={(props) => (
            <input
              {...props}
              type="date"
              value={form.startDate}
              onChange={(event) => set("startDate", event.target.value)}
            />
          )}
        />
        {!form.allDay && (
          <Field
            id={idOf("startTime")}
            error={errors.startTime}
            label="Start time"
            input={(props) => (
              <input
                {...props}
                type="time"
                value={form.startTime}
                onChange={(event) => set("startTime", event.target.value)}
              />
            )}
          />
        )}
        <Field
          id={idOf("endDate")}
          error={errors.endDate}
          label="End date"
          input={(props) => (
            <input
              {...props}
              type="date"
              value={form.endDate}
              onChange={(event) => set("endDate", event.target.value)}
            />
          )}
        />
        {!form.allDay && (
          <Field
            id={idOf("endTime")}
            error={errors.endTime}
            label="End time"
            input={(props) => (
              <input
                {...props}
                type="time"
                value={form.endTime}
                onChange={(event) => set("endTime", event.target.value)}
              />
            )}
          />
        )}

        <div className="sm:col-span-2">
          <Field
            id={idOf("timeZone")}
            error={errors.timeZone}
            label="Time zone"
            input={(props) => (
              <input
                {...props}
                type="text"
                list={idOf("zones")}
                autoComplete="off"
                spellCheck={false}
                value={form.timeZone}
                onChange={(event) => set("timeZone", event.target.value)}
              />
            )}
            after={
              <datalist id={idOf("zones")}>
                {zones.map((name) => (
                  <option key={name} value={name} />
                ))}
              </datalist>
            }
          />
        </div>

        <div className="sm:col-span-2">
          <RepeatEditor
            idOf={idOf}
            value={form.repeat}
            errors={errors}
            summary={
              repeatRule === null ? null : describeRecurrence(repeatRule)
            }
            onChange={(repeat) => set("repeat", repeat)}
          />
        </div>

        <div className="sm:col-span-2">
          <Field
            id={idOf("location")}
            error={errors.location}
            label="Location"
            input={(props) => (
              <input
                {...props}
                type="text"
                value={form.location}
                onChange={(event) => set("location", event.target.value)}
              />
            )}
          />
        </div>
        <div className="sm:col-span-2">
          <Field
            id={idOf("description")}
            error={errors.description}
            label="Description"
            input={(props) => (
              <textarea
                {...props}
                rows={3}
                value={form.description}
                onChange={(event) => set("description", event.target.value)}
              />
            )}
          />
        </div>
      </div>

      <div className="mt-8">
        <GuestEditor
          idOf={idOf}
          guests={form.guests}
          input={form.guestInput}
          pendingError={attempted ? errors.guestInput : undefined}
          onGuestsChange={(guests) => set("guests", guests)}
          onInputChange={(guestInput) => set("guestInput", guestInput)}
        />
      </div>

      {attempted && errorCount > 0 && (
        <p role="alert" className="mt-6 text-lg font-semibold text-alert">
          Fix {errorCount} {errorCount === 1 ? "thing" : "things"} before
          confirming.
        </p>
      )}
      <button type="submit" className={`${primaryAction} mt-6`}>
        Confirm event
      </button>
    </form>
  );
}
