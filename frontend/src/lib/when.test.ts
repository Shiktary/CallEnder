import { expect, test } from "vitest";

import { describeWhen } from "@/lib/when";

const timed = {
  all_day: false,
  start_date: "2026-12-11",
  start_time: "14:00:00",
  end_date: "2026-12-11",
  end_time: "15:30:00",
  time_zone: "Europe/Istanbul",
};

test("a timed event on one day names the day once", () => {
  expect(describeWhen(timed)).toBe(
    "Friday, December 11, 2026, 14:00 to 15:30 (Europe/Istanbul)",
  );
});

test("a timed event over midnight names both days", () => {
  expect(
    describeWhen({
      ...timed,
      start_time: "22:00:00",
      end_date: "2026-12-12",
      end_time: "01:00:00",
    }),
  ).toBe(
    "Friday, December 11, 2026, 22:00 to Saturday, December 12, 2026, 01:00 (Europe/Istanbul)",
  );
});

test("an all-day event on one day", () => {
  expect(
    describeWhen({
      ...timed,
      all_day: true,
      start_time: null,
      end_date: "2026-12-11",
      end_time: null,
    }),
  ).toBe("Friday, December 11, 2026, all day");
});

test("an all-day event over several days names the inclusive last day", () => {
  expect(
    describeWhen({
      ...timed,
      all_day: true,
      start_time: null,
      end_date: "2026-12-13",
      end_time: null,
    }),
  ).toBe("Friday, December 11, 2026 to Sunday, December 13, 2026, all day");
});

test("the date does not shift with the browser's own time zone", () => {
  // Midnight UTC is the previous day in the Americas; the label must not move.
  expect(
    describeWhen({ ...timed, start_date: "2027-01-01", end_date: "2027-01-01" }),
  ).toMatch(/^Friday, January 1, 2027,/);
});
