// Light or dark. The page follows the system until the user presses the switch; the choice
// is then kept in localStorage and set as data-theme on <html>, which globals.css reads.

export type Theme = "light" | "dark";

const KEY = "theme";
const DARK_QUERY = "(prefers-color-scheme: dark)";
// Sent when the user chooses, so the switch can update.
export const THEME_EVENT = "themechange";

// Runs in <head> before the first paint, so a reload never shows the other theme first.
// It must stand alone: no imports, and it must not throw if storage is blocked.
export const THEME_SCRIPT = `(function(){try{var t=localStorage.getItem("${KEY}");if(t==="light"||t==="dark")document.documentElement.setAttribute("data-theme",t)}catch(e){}})()`;

function storedTheme(): Theme | null {
  try {
    const value = localStorage.getItem(KEY);
    return value === "light" || value === "dark" ? value : null;
  } catch {
    return null;
  }
}

export function systemQuery(): MediaQueryList | null {
  return typeof window.matchMedia === "function"
    ? window.matchMedia(DARK_QUERY)
    : null;
}

export function currentTheme(): Theme {
  return storedTheme() ?? (systemQuery()?.matches ? "dark" : "light");
}

export function chooseTheme(theme: Theme): void {
  document.documentElement.setAttribute("data-theme", theme);
  try {
    localStorage.setItem(KEY, theme);
  } catch {
    // Still applied for this page; it just will not be remembered.
  }
  window.dispatchEvent(new Event(THEME_EVENT));
}
