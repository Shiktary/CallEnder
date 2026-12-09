// What the assistant makes of the example sentence: a planner page with one block on it.
const HOURS = ["12:00", "13:00", "14:00", "15:00"];

export function DaySheet() {
  return (
    <figure aria-label="The event made from that sentence" className="m-0">
      <div className="relative border border-rule bg-sheet">
        {HOURS.map((hour) => (
          <div
            key={hour}
            className="h-24 border-t border-rule pl-3 pt-1 text-sm text-slate first:border-t-0"
          >
            {hour}
          </div>
        ))}
        <div className="absolute left-16 right-3 top-24 flex h-24 flex-col justify-center rounded-md bg-ink px-4 text-paper">
          <p className="text-lg font-semibold leading-tight">Lunch</p>
          <p className="text-sm leading-snug">13:00–14:00, Cafe Nero</p>
          <p className="truncate text-sm leading-snug">sam@example.com</p>
        </div>
      </div>
      <figcaption className="mt-3 text-base text-amber">
        Assumed: 1 hour long. You can change it before confirming.
      </figcaption>
    </figure>
  );
}
