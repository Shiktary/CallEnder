import type { ReviewedEvent } from "@/lib/event";

type When = Pick<
  ReviewedEvent,
  "all_day" | "start_date" | "start_time" | "end_date" | "end_time" | "time_zone"
>;

// Dates are calendar days, not instants: format them in UTC so the browser's own zone
// cannot move them to the day before.
const dayFormat = new Intl.DateTimeFormat("en-US", {
  weekday: "long",
  month: "long",
  day: "numeric",
  year: "numeric",
  timeZone: "UTC",
});

const day = (date: string) => dayFormat.format(new Date(`${date}T00:00:00Z`));
const clock = (time: string | null) => (time ?? "").slice(0, 5);

// The event's time in one plain-English line, for the confirmation step.
export function describeWhen(event: When): string {
  const sameDay = event.start_date === event.end_date;
  if (event.all_day) {
    return sameDay
      ? `${day(event.start_date)}, all day`
      : `${day(event.start_date)} to ${day(event.end_date)}, all day`;
  }
  const end = sameDay
    ? clock(event.end_time)
    : `${day(event.end_date)}, ${clock(event.end_time)}`;
  return `${day(event.start_date)}, ${clock(event.start_time)} to ${end} (${event.time_zone})`;
}
