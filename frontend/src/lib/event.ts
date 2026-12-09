// The editable form of an event, and the rules it must meet before it can be confirmed.
// The rules mirror the server's (`ValidEvent`), which checks again; this only saves a trip
// and tells the user what to fix.

import type { DraftFields } from "@/lib/drafts";

export const MAX_TITLE = 300;
export const MAX_LOCATION = 500;
export const MAX_DESCRIPTION = 8000;

export type EventForm = {
  title: string;
  allDay: boolean;
  startDate: string; // YYYY-MM-DD, or empty
  startTime: string; // HH:MM, or empty
  endDate: string;
  endTime: string;
  timeZone: string;
  location: string;
  description: string;
};

export type FieldKey = Exclude<keyof EventForm, "allDay">;
export type FormErrors = Partial<Record<FieldKey, string>>;

// The order the fields appear on the page, so the first problem can be focused.
export const FIELD_ORDER: FieldKey[] = [
  "title",
  "startDate",
  "startTime",
  "endDate",
  "endTime",
  "timeZone",
  "location",
  "description",
];

// What the confirm endpoint takes. Guests and the repeat rule pass through untouched here.
export type ReviewedEvent = {
  title: string;
  all_day: boolean;
  start_date: string;
  start_time: string | null;
  end_date: string;
  end_time: string | null;
  time_zone: string;
  location: string | null;
  description: string | null;
  guests: string[];
  recurrence: unknown;
};

export function formFromDraft(draft: DraftFields): EventForm {
  const time = (value: string | null) =>
    value === null ? "" : value.slice(0, 5);
  return {
    title: draft.title ?? "",
    allDay: draft.all_day,
    startDate: draft.start_date ?? "",
    startTime: time(draft.start_time),
    endDate: draft.end_date ?? "",
    endTime: time(draft.end_time),
    timeZone: draft.time_zone,
    location: draft.location ?? "",
    description: draft.description ?? "",
  };
}

const characters = (text: string) => [...text].length;

function isKnownTimeZone(name: string): boolean {
  try {
    // Intl ignores case and accepts aliases; the server wants the exact IANA name.
    return (
      new Intl.DateTimeFormat("en", { timeZone: name }).resolvedOptions()
        .timeZone === name
    );
  } catch {
    return false;
  }
}

export function validateForm(form: EventForm): FormErrors {
  const errors: FormErrors = {};
  const title = form.title.trim();
  if (title === "") errors.title = "Add a title.";
  else if (characters(title) > MAX_TITLE)
    errors.title = `Shorten the title to ${MAX_TITLE} characters or fewer.`;

  if (form.startDate === "") errors.startDate = "Add a start date.";
  if (form.endDate === "") errors.endDate = "Add an end date.";
  if (!form.allDay) {
    if (form.startTime === "") errors.startTime = "Add a start time.";
    if (form.endTime === "") errors.endTime = "Add an end time.";
  }

  if (form.startDate !== "" && form.endDate !== "") {
    if (form.endDate < form.startDate) {
      errors.endDate = "The end date can't be before the start date.";
    } else if (
      !form.allDay &&
      form.startTime !== "" &&
      form.endTime !== "" &&
      `${form.endDate}T${form.endTime}` <= `${form.startDate}T${form.startTime}`
    ) {
      errors.endTime = "The end must be after the start.";
    }
  }

  if (!isKnownTimeZone(form.timeZone)) {
    errors.timeZone = "Choose a valid time zone, such as Europe/Istanbul.";
  }
  if (characters(form.location.trim()) > MAX_LOCATION) {
    errors.location = `Shorten the location to ${MAX_LOCATION} characters or fewer.`;
  }
  if (characters(form.description.trim()) > MAX_DESCRIPTION) {
    errors.description = `Shorten the description to ${MAX_DESCRIPTION} characters or fewer.`;
  }
  return errors;
}

// Call only with a form that has no errors.
export function toReviewedEvent(
  form: EventForm,
  draft: DraftFields,
): ReviewedEvent {
  const text = (value: string) => (value.trim() === "" ? null : value.trim());
  return {
    title: form.title.trim(),
    all_day: form.allDay,
    start_date: form.startDate,
    start_time: form.allDay ? null : form.startTime,
    end_date: form.endDate,
    end_time: form.allDay ? null : form.endTime,
    time_zone: form.timeZone,
    location: text(form.location),
    description: text(form.description),
    guests: draft.guests,
    recurrence: draft.recurrence,
  };
}
