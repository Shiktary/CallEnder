// How an event repeats, in the shape the server takes, and how to say it in plain English.

export type Frequency = "daily" | "weekly" | "monthly" | "yearly";

export const WEEKDAYS = [
  "monday",
  "tuesday",
  "wednesday",
  "thursday",
  "friday",
  "saturday",
  "sunday",
] as const;
export type Weekday = (typeof WEEKDAYS)[number];

export type RecurrenceRule = {
  frequency: Frequency;
  interval: number;
  weekdays: Weekday[];
  // How the series ends: after `count` events, on `until` (inclusive), or never.
  count: number | null;
  until: string | null; // YYYY-MM-DD
};

const UNITS: Record<Frequency, string> = {
  daily: "day",
  weekly: "week",
  monthly: "month",
  yearly: "year",
};

export function unitFor(frequency: Frequency, interval: number): string {
  return interval === 1 ? UNITS[frequency] : `${UNITS[frequency]}s`;
}

export const dayName = (day: Weekday): string =>
  day[0].toUpperCase() + day.slice(1);

function joinWords(words: string[]): string {
  return words.length < 2
    ? words.join("")
    : `${words.slice(0, -1).join(", ")} and ${words.at(-1)}`;
}

// The day of the week a YYYY-MM-DD date falls on. Uses UTC so the browser's zone cannot shift it.
export function weekdayOf(date: string): Weekday {
  const [year, month, day] = date.split("-").map(Number);
  const sundayFirst = new Date(Date.UTC(year, month - 1, day)).getUTCDay();
  return WEEKDAYS[(sundayFirst + 6) % 7];
}

function formatDate(date: string): string {
  const [year, month, day] = date.split("-").map(Number);
  return new Intl.DateTimeFormat("en-US", {
    dateStyle: "long",
    timeZone: "UTC",
  }).format(new Date(Date.UTC(year, month - 1, day)));
}

export function describeRecurrence(rule: RecurrenceRule): string {
  let every = `Every ${rule.interval === 1 ? "" : `${rule.interval} `}${unitFor(rule.frequency, rule.interval)}`;
  const days = WEEKDAYS.filter((day) => rule.weekdays.includes(day));
  if (rule.frequency === "weekly" && days.length > 0) {
    const workWeek =
      days.length === 5 && days.every((day, i) => day === WEEKDAYS[i]);
    every =
      workWeek && rule.interval === 1
        ? "Every weekday"
        : `${every} on ${joinWords(days.map(dayName))}`;
  }
  if (rule.count !== null)
    return `${every}, ${rule.count === 1 ? "once" : `${rule.count} times`}`;
  if (rule.until !== null) return `${every}, until ${formatDate(rule.until)}`;
  return `${every}, with no end date`;
}
