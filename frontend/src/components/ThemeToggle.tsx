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
// Muted on purpose: a slate label and a track that only turns solid ink when on. The thumb
// slides (motion-safe, so it jumps for people who ask for less motion).
export function ThemeToggle() {
  const theme = useSyncExternalStore(subscribe, currentTheme, onServer);
  const dark = theme === "dark";

  return (
    <button
      type="button"
      role="switch"
      aria-checked={dark}
      onClick={() => chooseTheme(dark ? "light" : "dark")}
      className="group inline-flex items-center gap-2 rounded-full py-1 text-sm text-slate hover:text-ink"
    >
      <span
        aria-hidden="true"
        className={`relative inline-block h-4 w-7 rounded-full border border-ink/60 transition-colors duration-200 motion-reduce:transition-none ${dark ? "bg-ink" : "bg-transparent"}`}
      >
        <span
          className={`absolute left-px top-px h-3 w-3 rounded-full transition-all duration-200 motion-reduce:transition-none ${dark ? "translate-x-3 bg-paper" : "translate-x-0 bg-ink/70"}`}
        />
      </span>
      Dark mode
    </button>
  );
}
