import type { ReactNode } from "react";

// Something went wrong and the user needs to know what to do next. Announced as it appears.
export function Notice({
  children,
  className = "mb-8",
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <div
      role="alert"
      className={`max-w-2xl rounded-md border border-alert bg-sheet px-4 py-3 text-base text-alert ${className}`}
    >
      {children}
    </div>
  );
}
