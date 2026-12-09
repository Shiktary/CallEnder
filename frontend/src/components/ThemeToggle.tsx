"use client";

import { useSyncExternalStore } from "react";

import { quietAction } from "@/components/buttons";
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

// One button: on means dark. It follows the system until pressed, then remembers.
export function ThemeToggle() {
  const theme = useSyncExternalStore(subscribe, currentTheme, onServer);
  const dark = theme === "dark";

  return (
    <button
      type="button"
      aria-pressed={dark}
      onClick={() => chooseTheme(dark ? "light" : "dark")}
      className={`${quietAction} inline-flex items-center gap-2 ${dark ? "bg-ink text-paper hover:bg-slate" : ""}`}
    >
      <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
        <circle cx="8" cy="8" r="6.25" fill="none" stroke="currentColor" strokeWidth="1.5" />
        <path d="M8 1.75a6.25 6.25 0 0 1 0 12.5z" fill="currentColor" />
      </svg>
      Dark mode
    </button>
  );
}
