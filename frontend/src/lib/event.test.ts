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
    repeat: {
      frequency: "weekly",
      interval: "1",
      weekdays: [],
      ends: "count",
      count: "4",
      until: "",
    },
    guests: ["sam@example.com"],
    guestInput: "",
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
    "repeatInterval",
    "repeatWeekdays",
    "repeatCount",
    "repeatUntil",
    "location",
    "description",
    "guestInput",
  ]);
});

test("the reviewed event carries the edits, trimmed, and keeps guests and the repeat rule", () => {
  const event = toReviewedEvent(
    withChanges({ title: "  Dentist  ", location: "  ", description: "" }),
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
    recurrence: {
      frequency: "weekly",
      interval: 1,
      weekdays: [],
      count: 4,
      until: null,
    },
  });
});

test("an all-day event is sent without times", () => {
  const event = toReviewedEvent(withChanges({ allDay: true }));

  expect(event).toMatchObject({
    all_day: true,
    start_time: null,
    end_time: null,
  });
});

const repeat = (changes: Partial<EventForm["repeat"]>): EventForm =>
  withChanges({ repeat: { ...valid().repeat, ...changes } });

test("no repeat means no repeat rule and no repeat errors", () => {
  const form = repeat({ frequency: "none", interval: "abc", count: "0" });

  expect(validateForm(form)).toEqual({});
  expect(toReviewedEvent(form).recurrence).toBeNull();
});

test.each(["", "0", "100", "1.5", "abc", "-1", " "])(
  "a repeat interval of %j is refused",
  (interval) => {
    expect(validateForm(repeat({ interval })).repeatInterval).toMatch(
      /whole number from 1 to 99/i,
    );
  },
);

test.each(["1", "2", "99"])(
  "a repeat interval of %s is accepted",
  (interval) => {
    expect(validateForm(repeat({ interval })).repeatInterval).toBeUndefined();
  },
);

test.each(["", "0", "731", "2.5", "x"])(
  "a repeat count of %j is refused",
  (count) => {
    expect(validateForm(repeat({ ends: "count", count })).repeatCount).toMatch(
      /whole number from 1 to 730/i,
    );
  },
);

test("a repeat count of 1 and of 730 is accepted, and ignored when the repeat ends another way", () => {
  expect(validateForm(repeat({ ends: "count", count: "1" }))).toEqual({});
  expect(validateForm(repeat({ ends: "count", count: "730" }))).toEqual({});
  expect(validateForm(repeat({ ends: "never", count: "0" }))).toEqual({});
});

test("a repeat that ends on a date needs a date that is not before the first event", () => {
  expect(
    validateForm(repeat({ ends: "until", until: "" })).repeatUntil,
  ).toMatch(/choose the last day/i);
  expect(
    validateForm(repeat({ ends: "until", until: "2026-12-10" })).repeatUntil,
  ).toMatch(/can.t end before the first event/i);
  expect(validateForm(repeat({ ends: "until", until: "2026-12-11" }))).toEqual(
    {},
  );
});

test("selected weekdays must include the day of the first event", () => {
  const wrong = validateForm(repeat({ weekdays: ["monday"] }));
  expect(wrong.repeatWeekdays).toMatch(/Friday/);
  expect(validateForm(repeat({ weekdays: ["monday", "friday"] }))).toEqual({});
  expect(validateForm(repeat({ weekdays: [] }))).toEqual({});
  // Weekdays only apply to weekly repeats.
  expect(
    validateForm(repeat({ frequency: "monthly", weekdays: ["monday"] })),
  ).toEqual({});
});

test("the weekday check waits for a start date", () => {
  expect(
    validateForm({ ...repeat({ weekdays: ["monday"] }), startDate: "" })
      .repeatWeekdays,
  ).toBeUndefined();
});

test("the repeat rule sent to the server follows the form", () => {
  const sent = (changes: Partial<EventForm["repeat"]>) =>
    toReviewedEvent(repeat(changes)).recurrence;

  expect(sent({ ends: "never" })).toEqual({
    frequency: "weekly",
    interval: 1,
    weekdays: [],
    count: null,
    until: null,
  });
  expect(sent({ ends: "until", until: "2027-01-31", count: "9" })).toEqual({
    frequency: "weekly",
    interval: 1,
    weekdays: [],
    count: null,
    until: "2027-01-31",
  });
  expect(sent({ interval: "2", weekdays: ["friday", "monday"] })).toEqual({
    frequency: "weekly",
    interval: 2,
    weekdays: ["monday", "friday"],
    count: 4,
    until: null,
  });
  expect(sent({ frequency: "monthly", weekdays: ["monday"] })).toMatchObject({
    frequency: "monthly",
    weekdays: [],
  });
});

test("an address typed in the guest box but not added blocks confirming", () => {
  expect(
    validateForm(withChanges({ guestInput: "lee@example.com" })).guestInput,
  ).toMatch(/add guest/i);
  expect(validateForm(withChanges({ guestInput: "   " }))).toEqual({});
});

test("the guests sent are the ones on the list, in order", () => {
  expect(
    toReviewedEvent(withChanges({ guests: ["b@example.com", "a@example.com"] }))
      .guests,
  ).toEqual(["b@example.com", "a@example.com"]);
});
