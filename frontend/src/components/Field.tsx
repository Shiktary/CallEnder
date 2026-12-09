import type { ReactNode } from "react";

export const inputStyle = "mt-1 block w-full border bg-paper px-3 py-2 text-lg";

export type InputProps = {
  id: string;
  "aria-invalid": boolean;
  "aria-describedby": string | undefined;
  className: string;
};

// A label, an input and its problem, wired together for screen readers. A component of its
// own (not defined inside another) so React keeps the same input between keystrokes.
export function Field({
  id,
  label,
  error,
  input,
  after,
}: {
  id: string;
  label: string;
  error: string | undefined;
  input: (props: InputProps) => ReactNode;
  after?: ReactNode;
}) {
  return (
    <div>
      <label htmlFor={id} className="block text-base font-semibold">
        {label}
      </label>
      {input({
        id,
        "aria-invalid": error !== undefined,
        "aria-describedby": error === undefined ? undefined : `${id}-error`,
        className: `${inputStyle} ${error === undefined ? "border-rule" : "border-alert"}`,
      })}
      {after}
      {error !== undefined && (
        <p id={`${id}-error`} className="mt-1 text-base text-alert">
          {error}
        </p>
      )}
    </div>
  );
}
