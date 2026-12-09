import { useState } from "react";

import { quietAction } from "@/components/buttons";
import { inputStyle } from "@/components/Field";
import { addGuests } from "@/lib/guests";

// The people invited. An address is added only once it looks valid and is not already listed.
export function GuestEditor({
  idOf,
  guests,
  input,
  pendingError,
  onGuestsChange,
  onInputChange,
}: {
  idOf: (key: string) => string;
  guests: string[];
  input: string;
  // Shown when the form is confirmed with an address still in the box.
  pendingError: string | undefined;
  onGuestsChange: (guests: string[]) => void;
  onInputChange: (input: string) => void;
}) {
  const [addError, setAddError] = useState<string | null>(null);
  const id = idOf("guestInput");
  const error = addError ?? pendingError;

  function add() {
    const result = addGuests(guests, input);
    if ("error" in result) {
      setAddError(result.error);
      return;
    }
    setAddError(null);
    onGuestsChange(result.guests);
    onInputChange("");
  }

  return (
    <div>
      <h3 className="text-base font-semibold">Guests</h3>
      {guests.length === 0 ? (
        <p className="mt-1 text-lg text-slate">No guests.</p>
      ) : (
        <>
          <ul className="mt-2 divide-y divide-rule border-y border-rule">
            {guests.map((email) => (
              <li
                key={email}
                className="flex items-center justify-between gap-4 py-2 text-lg"
              >
                <span className="min-w-0 truncate">{email}</span>
                <button
                  type="button"
                  aria-label={`Remove ${email}`}
                  className={quietAction}
                  onClick={() => {
                    onGuestsChange(guests.filter((g) => g !== email));
                    document.getElementById(id)?.focus();
                  }}
                >
                  Remove
                </button>
              </li>
            ))}
          </ul>
          <p className="mt-2 text-base text-slate">
            Everyone listed gets an invitation by email when the event is
            created.
          </p>
        </>
      )}

      <label htmlFor={id} className="mt-4 block text-base font-semibold">
        Add a guest
      </label>
      <div className="flex flex-wrap items-start gap-3">
        <input
          id={id}
          type="text"
          inputMode="email"
          autoComplete="off"
          spellCheck={false}
          value={input}
          aria-invalid={error !== undefined}
          aria-describedby={error === undefined ? undefined : `${id}-error`}
          onChange={(event) => {
            onInputChange(event.target.value);
            setAddError(null);
          }}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault();
              add();
            }
          }}
          className={`${inputStyle} min-w-56 flex-1 ${error === undefined ? "border-rule" : "border-alert"}`}
        />
        <button type="button" className={`${quietAction} mt-1`} onClick={add}>
          Add guest
        </button>
      </div>
      {error !== undefined && (
        <p id={`${id}-error`} className="mt-1 text-base text-alert">
          {error}
        </p>
      )}
    </div>
  );
}
