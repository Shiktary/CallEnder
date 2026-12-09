import { expect, test } from "vitest";

import {
  describeRecurrence,
  weekdayOf,
  type RecurrenceRule,
} from "@/lib/recurrence";

const rule = (changes: Partial<RecurrenceRule>): RecurrenceRule => ({
  frequency: "daily",
  interval: 1,
  weekdays: [],
  count: null,
  until: null,
  ...changes,
});

test.each([
  [rule({}), "Every day, with no end date"],
  [rule({ interval: 3 }), "Every 3 days, with no end date"],
  [rule({ frequency: "weekly" }), "Every week, with no end date"],
  [
    rule({ frequency: "weekly", interval: 2, weekdays: ["tuesday"] }),
    "Every 2 weeks on Tuesday, with no end date",
  ],
  [
    rule({ frequency: "weekly", weekdays: ["monday", "wednesday", "friday"] }),
    "Every week on Monday, Wednesday and Friday, with no end date",
  ],
  [
    rule({ frequency: "weekly", weekdays: ["friday", "monday"] }),
    "Every week on Monday and Friday, with no end date",
  ],
  [
    rule({
      frequency: "weekly",
      weekdays: ["monday", "tuesday", "wednesday", "thursday", "friday"],
    }),
    "Every weekday, with no end date",
  ],
  [
    rule({
      frequency: "weekly",
      interval: 2,
      weekdays: ["monday", "tuesday", "wednesday", "thursday", "friday"],
    }),
    "Every 2 weeks on Monday, Tuesday, Wednesday, Thursday and Friday, with no end date",
  ],
  [rule({ frequency: "monthly" }), "Every month, with no end date"],
  [
    rule({ frequency: "monthly", interval: 2 }),
    "Every 2 months, with no end date",
  ],
  [rule({ frequency: "yearly" }), "Every year, with no end date"],
  [
    rule({ frequency: "yearly", interval: 5 }),
    "Every 5 years, with no end date",
  ],
  [
    rule({ frequency: "weekly", weekdays: ["friday"], count: 4 }),
    "Every week on Friday, 4 times",
  ],
  [rule({ count: 1 }), "Every day, once"],
  [rule({ until: "2027-01-31" }), "Every day, until January 31, 2027"],
  [
    rule({
      frequency: "weekly",
      interval: 2,
      weekdays: ["wednesday"],
      until: "2027-01-05",
    }),
    "Every 2 weeks on Wednesday, until January 5, 2027",
  ],
])("%j reads as plain English", (value, text) => {
  expect(describeRecurrence(value)).toBe(text);
});

test("the weekday of a date does not depend on the browser's time zone", () => {
  expect(weekdayOf("2026-12-11")).toBe("friday");
  expect(weekdayOf("2026-12-13")).toBe("sunday");
  expect(weekdayOf("2027-01-04")).toBe("monday");
});
