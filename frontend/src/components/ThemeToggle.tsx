"use client";

import { useSyncExternalStore } from "react";

import {
  chooseTheme,
  currentTheme,
  systemQuery,
  THEME_EVENT,
  type Theme,
} from "@/lib/theme";

function subscribe(onChange: () => void): () => void {
  const query = systemQuery();
  query?.addEventListener("change", onChange);
  window.addEventListener(THEME_EVENT, onChange);
  return () => {
    query?.removeEventListener("change", onChange);
    window.removeEventListener(THEME_EVENT, onChange);
  };
}

// The server cannot know the theme; the browser corrects this right after loading.
const onServer = (): Theme => "light";

// A small switch: on means dark. It follows the system until pressed, then remembers.
// Muted on purpose: a thin track that only turns solid ink when on. The thumb slides and
// carries the icon, a sun in the light theme and a moon in the dark one, so the state reads
// without a label (motion-safe: it jumps for people who ask for less motion).
export function ThemeToggle() {
  const theme = useSyncExternalStore(subscribe, currentTheme, onServer);
  const dark = theme === "dark";

  return (
    <button
      type="button"
      role="switch"
      aria-checked={dark}
      aria-label="Dark mode"
      onClick={() => chooseTheme(dark ? "light" : "dark")}
      className="inline-flex items-center rounded-full py-1"
    >
      <span
        aria-hidden="true"
        className={`relative inline-block h-6 w-11 rounded-full border border-ink/60 transition-colors duration-200 motion-reduce:transition-none ${dark ? "bg-ink" : "bg-transparent"}`}
      >
        <span
          className={`absolute left-0.5 top-0.5 flex h-[18px] w-[18px] items-center justify-center rounded-full transition-transform duration-200 motion-reduce:transition-none ${dark ? "translate-x-5 bg-paper text-ink" : "translate-x-0 bg-ink text-paper"}`}
        >
          {dark ? (
            <svg width="12" height="12" viewBox="0 0 12 12" data-icon="moon">
              <path
                d="M10.2 7.6A4.6 4.6 0 0 1 4.4 1.8a4.6 4.6 0 1 0 5.8 5.8z"
                fill="currentColor"
              />
            </svg>
          ) : (
            <svg width="12" height="12" viewBox="0 0 12 12" data-icon="sun">
              <circle cx="6" cy="6" r="2.2" fill="currentColor" />
              <path
                d="M6 .8v1.4M6 9.8v1.4M.8 6h1.4M9.8 6h1.4M2.3 2.3l1 1M8.7 8.7l1 1M2.3 9.7l1-1M8.7 3.3l1-1"
                stroke="currentColor"
                strokeWidth="1"
                strokeLinecap="round"
              />
            </svg>
          )}
        </span>
      </span>
    </button>
  );
}
