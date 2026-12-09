import { expect, test } from "vitest";

import type { DraftFields } from "@/lib/drafts";
import {
  FIELD_ORDER,
  formFromDraft,
  toReviewedEvent,
  validateForm,
  type EventForm,
} from "@/lib/event";

const draft: DraftFields = {
  title: "Dentist",
  all_day: false,
  start_date: "2026-12-11",
  start_time: "14:00:00",
  end_date: "2026-12-11",
  end_time: "15:00:00",
  time_zone: "Europe/Istanbul",
  location: "Main St 5",
  description: "Bring X-rays",
  guests: ["sam@example.com"],
  recurrence: {
    frequency: "weekly",
    interval: 1,
    weekdays: [],
    count: 4,
    until: null,
  },
};

const valid = (): EventForm => formFromDraft(draft);
const withChanges = (changes: Partial<EventForm>): EventForm => ({
  ...valid(),
  ...changes,
});

test("a draft becomes form values, with times as HH:MM and missing values empty", () => {
  expect(valid()).toEqual({
    title: "Dentist",
    allDay: false,
    startDate: "2026-12-11",
    startTime: "14:00",
    endDate: "2026-12-11",
    endTime: "15:00",
    timeZone: "Europe/Istanbul",
    location: "Main St 5",
    description: "Bring X-rays",
  });
  const empty = formFromDraft({
    ...draft,
    title: null,
    start_date: null,
    start_time: null,
    end_date: null,
    end_time: null,
    location: null,
    description: null,
  });
  expect(empty).toMatchObject({
    title: "",
    startDate: "",
    startTime: "",
    endDate: "",
    endTime: "",
  });
  expect(empty.location).toBe("");
});

test("a complete form has no errors", () => {
  expect(validateForm(valid())).toEqual({});
});

test("every required value that is empty is named", () => {
  const errors = validateForm(
    withChanges({
      title: "  ",
      startDate: "",
      startTime: "",
      endDate: "",
      endTime: "",
      timeZone: "",
    }),
  );

  expect(Object.keys(errors).sort()).toEqual(
    [
      "endDate",
      "endTime",
      "startDate",
      "startTime",
      "timeZone",
      "title",
    ].sort(),
  );
  expect(errors.title).toMatch(/add a title/i);
  expect(errors.startTime).toMatch(/add a start time/i);
});

test("an all-day event needs no times", () => {
  const errors = validateForm(
    withChanges({ allDay: true, startTime: "", endTime: "" }),
  );

  expect(errors).toEqual({});
});

test("an all-day event cannot end before it starts, but may end the same day", () => {
  const allDay = { allDay: true, startTime: "", endTime: "" };

  expect(
    validateForm(withChanges({ ...allDay, endDate: "2026-12-11" })),
  ).toEqual({});
  expect(
    validateForm(withChanges({ ...allDay, endDate: "2026-12-10" })).endDate,
  ).toMatch(/before the start/i);
});

test("a timed event must end after it starts", () => {
  expect(validateForm(withChanges({ endTime: "14:00" })).endTime).toMatch(
    /after the start/i,
  );
  expect(validateForm(withChanges({ endTime: "13:00" })).endTime).toMatch(
    /after the start/i,
  );
  expect(validateForm(withChanges({ endTime: "14:01" }))).toEqual({});
});

test("a timed event may end after midnight on a later day", () => {
  expect(
    validateForm(withChanges({ endDate: "2026-12-12", endTime: "02:00" })),
  ).toEqual({});
});

test("a timed event whose end date is before its start date names the date", () => {
  const errors = validateForm(
    withChanges({ endDate: "2026-12-10", endTime: "23:00" }),
  );

  expect(errors.endDate).toMatch(/before the start/i);
  expect(errors.endTime).toBeUndefined();
});

test.each(["Mars/Olympus", "localtime", "europe", "Europe/Istanbul "])(
  "%j is not a time zone the server accepts",
  (timeZone) => {
    expect(validateForm(withChanges({ timeZone })).timeZone).toMatch(
      /time zone/i,
    );
  },
);

test.each(["Europe/Istanbul", "America/New_York", "UTC"])(
  "%s is a valid time zone",
  (timeZone) => {
    expect(validateForm(withChanges({ timeZone })).timeZone).toBeUndefined();
  },
);

test("length limits match the server's", () => {
  expect(validateForm(withChanges({ title: "x".repeat(300) }))).toEqual({});
  expect(validateForm(withChanges({ title: "x".repeat(301) })).title).toMatch(
    /300/,
  );
  expect(validateForm(withChanges({ location: "x".repeat(500) }))).toEqual({});
  expect(
    validateForm(withChanges({ location: "x".repeat(501) })).location,
  ).toMatch(/500/);
  expect(validateForm(withChanges({ description: "x".repeat(8000) }))).toEqual(
    {},
  );
  expect(
    validateForm(withChanges({ description: "x".repeat(8001) })).description,
  ).toMatch(/8000/);
});

test("length counts characters, not UTF-16 units", () => {
  expect(validateForm(withChanges({ title: "😀".repeat(300) }))).toEqual({});
});

test("the fields are listed in page order for focusing the first problem", () => {
  expect(FIELD_ORDER).toEqual([
    "title",
    "startDate",
    "startTime",
    "endDate",
    "endTime",
    "timeZone",
    "location",
    "description",
  ]);
});

test("the reviewed event carries the edits, trimmed, and keeps guests and the repeat rule", () => {
  const event = toReviewedEvent(
    withChanges({ title: "  Dentist  ", location: "  ", description: "" }),
    draft,
  );

  expect(event).toEqual({
    title: "Dentist",
    all_day: false,
    start_date: "2026-12-11",
    start_time: "14:00",
    end_date: "2026-12-11",
    end_time: "15:00",
    time_zone: "Europe/Istanbul",
    location: null,
    description: null,
    guests: ["sam@example.com"],
    recurrence: draft.recurrence,
  });
});

test("an all-day event is sent without times", () => {
  const event = toReviewedEvent(withChanges({ allDay: true }), draft);

  expect(event).toMatchObject({
    all_day: true,
    start_time: null,
    end_time: null,
  });
});
