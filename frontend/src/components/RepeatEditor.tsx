import { Field } from "@/components/Field";
import { quietAction } from "@/components/buttons";
import type { FormErrors, RepeatForm } from "@/lib/event";
import {
  dayName,
  unitFor,
  WEEKDAYS,
  type Frequency,
  type Weekday,
} from "@/lib/recurrence";

const FREQUENCIES: { value: RepeatForm["frequency"]; label: string }[] = [
  { value: "none", label: "Does not repeat" },
  { value: "daily", label: "Daily" },
  { value: "weekly", label: "Weekly" },
  { value: "monthly", label: "Monthly" },
  { value: "yearly", label: "Yearly" },
];

// Change how an event repeats, or remove the repeat. `summary` is the rule in plain English,
// given only while the rule has no problems.
export function RepeatEditor({
  idOf,
  value,
  errors,
  summary,
  onChange,
}: {
  idOf: (key: string) => string;
  value: RepeatForm;
  errors: FormErrors;
  summary: string | null;
  onChange: (next: RepeatForm) => void;
}) {
  const repeating = value.frequency !== "none";
  const set = (changes: Partial<RepeatForm>) =>
    onChange({ ...value, ...changes });
  const interval = Number(value.interval);
  const unit = repeating
    ? unitFor(
        value.frequency as Frequency,
        Number.isInteger(interval) ? interval : 2,
      )
    : "";

  function toggle(day: Weekday) {
    const chosen = value.weekdays.includes(day)
      ? value.weekdays.filter((d) => d !== day)
      : [...value.weekdays, day];
    set({ weekdays: WEEKDAYS.filter((d) => chosen.includes(d)) });
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end gap-4">
        <div className="min-w-48 flex-1">
          <Field
            id={idOf("repeat")}
            label="Repeat"
            error={undefined}
            input={(props) => (
              <select
                {...props}
                value={value.frequency}
                onChange={(event) =>
                  set({
                    frequency: event.target.value as RepeatForm["frequency"],
                  })
                }
              >
                {FREQUENCIES.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            )}
          />
        </div>
        {repeating && (
          <button
            type="button"
            className={quietAction}
            onClick={() => {
              set({ frequency: "none" });
              document.getElementById(idOf("repeat"))?.focus();
            }}
          >
            Remove repeat
          </button>
        )}
      </div>

      {repeating && (
        <>
          <div className="flex items-start gap-3">
            <div className="w-32">
              <Field
                id={idOf("repeatInterval")}
                label="Repeat every"
                error={errors.repeatInterval}
                input={(props) => (
                  <input
                    {...props}
                    type="text"
                    inputMode="numeric"
                    autoComplete="off"
                    value={value.interval}
                    onChange={(event) => set({ interval: event.target.value })}
                  />
                )}
              />
            </div>
            <span className="mt-9 text-lg">{unit}</span>
          </div>

          {value.frequency === "weekly" && (
            <fieldset
              aria-describedby={
                errors.repeatWeekdays ? idOf("repeatWeekdays-error") : undefined
              }
            >
              <legend className="text-base font-semibold">Repeat on</legend>
              <div className="mt-1 flex flex-wrap gap-2">
                {WEEKDAYS.map((day, index) => (
                  <label key={day} className="relative">
                    <input
                      type="checkbox"
                      id={index === 0 ? idOf("repeatWeekdays") : undefined}
                      aria-label={dayName(day)}
                      checked={value.weekdays.includes(day)}
                      onChange={() => toggle(day)}
                      className="peer sr-only"
                    />
                    <span className="block min-w-14 cursor-pointer border border-rule bg-paper px-3 py-2 text-center text-base peer-checked:border-ink peer-checked:bg-ink peer-checked:text-paper peer-focus-visible:outline peer-focus-visible:outline-3 peer-focus-visible:outline-offset-3 peer-focus-visible:outline-ink">
                      {dayName(day).slice(0, 3)}
                    </span>
                  </label>
                ))}
              </div>
              {errors.repeatWeekdays && (
                <p
                  id={idOf("repeatWeekdays-error")}
                  className="mt-1 text-base text-alert"
                >
                  {errors.repeatWeekdays}
                </p>
              )}
            </fieldset>
          )}

          <div className="grid gap-5 sm:grid-cols-2">
            <Field
              id={idOf("repeatEnds")}
              label="Ends"
              error={undefined}
              input={(props) => (
                <select
                  {...props}
                  value={value.ends}
                  onChange={(event) =>
                    set({ ends: event.target.value as RepeatForm["ends"] })
                  }
                >
                  <option value="never">Never</option>
                  <option value="count">After a number of times</option>
                  <option value="until">On a date</option>
                </select>
              )}
            />
            {value.ends === "count" && (
              <Field
                id={idOf("repeatCount")}
                label="Number of times"
                error={errors.repeatCount}
                input={(props) => (
                  <input
                    {...props}
                    type="text"
                    inputMode="numeric"
                    autoComplete="off"
                    value={value.count}
                    onChange={(event) => set({ count: event.target.value })}
                  />
                )}
              />
            )}
            {value.ends === "until" && (
              <Field
                id={idOf("repeatUntil")}
                label="Last day"
                error={errors.repeatUntil}
                input={(props) => (
                  <input
                    {...props}
                    type="date"
                    value={value.until}
                    onChange={(event) => set({ until: event.target.value })}
                  />
                )}
              />
            )}
          </div>

          {summary !== null && (
            <p aria-live="polite" className="text-lg font-semibold">
              {summary}
            </p>
          )}
        </>
      )}
    </div>
  );
}
