import type { ReactNode } from "react";

import { ThemeToggle } from "@/components/ThemeToggle";

// The frame around every state: skip link, wordmark, the theme switch, an optional account
// area, and the page.
export function Shell({
  account,
  busy = false,
  children,
}: {
  account?: ReactNode;
  busy?: boolean;
  children: ReactNode;
}) {
  return (
    <div className="mx-auto flex min-h-dvh w-full max-w-6xl flex-col px-5 sm:px-8">
      <a
        href="#main"
        className="sr-only rounded-md bg-ink px-4 py-2 text-paper focus:not-sr-only focus:absolute focus:left-5 focus:top-3 focus:z-10"
      >
        Skip to content
      </a>
      <header className="select-none flex flex-wrap items-center justify-between gap-x-6 gap-y-3 min-h-[4.75rem] border-b border-rule py-3">
        <div className="flex items-center gap-3 text-lg font-semibold tracking-tight">
          <svg
            width="22"
            height="22"
            viewBox="0 0 22 22"
            fill="none"
            aria-hidden="true"
          >
            <path
              d="M2 6h18M2 11h18M2 16h18"
              stroke="currentColor"
              strokeWidth="1.5"
              opacity=".35"
            />
            <rect
              x="6"
              y="8.5"
              width="14"
              height="5.5"
              rx="1.5"
              fill="currentColor"
            />
          </svg>
          Calendar Assistant
        </div>
        <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
          <ThemeToggle />
          {account}
        </div>
      </header>
      <main
        id="main"
        aria-busy={busy}
        className="flex-1 py-10 sm:py-14 lg:py-20"
      >
        {children}
      </main>
    </div>
  );
}
