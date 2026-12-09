import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { chooseTheme, currentTheme, THEME_SCRIPT } from "@/lib/theme";

const root = document.documentElement;

function systemPrefers(theme: "light" | "dark") {
  vi.stubGlobal(
    "matchMedia",
    vi.fn((query: string) => ({
      matches: query === "(prefers-color-scheme: dark)" && theme === "dark",
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    })),
  );
}

// The exact text the page puts in <head>, run the way the browser runs it.
const runHeadScript = () => new Function(THEME_SCRIPT)();

beforeEach(() => {
  localStorage.clear();
  root.removeAttribute("data-theme");
});
afterEach(() => vi.unstubAllGlobals());

test("the head script applies a remembered choice before the page paints", () => {
  localStorage.setItem("theme", "dark");

  runHeadScript();

  expect(root.dataset.theme).toBe("dark");
});

test("with no remembered choice the head script leaves the page to the system", () => {
  runHeadScript();

  expect(root.hasAttribute("data-theme")).toBe(false);
});

test("the head script ignores a stored value that is not a theme", () => {
  localStorage.setItem("theme", "purple");

  runHeadScript();

  expect(root.hasAttribute("data-theme")).toBe(false);
});

test("the head script does not break the page when storage is blocked", () => {
  vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
    throw new Error("blocked");
  });

  expect(runHeadScript).not.toThrow();
  vi.restoreAllMocks();
});

test("the current theme follows the system until the user chooses", () => {
  systemPrefers("dark");
  expect(currentTheme()).toBe("dark");

  systemPrefers("light");
  expect(currentTheme()).toBe("light");
});

test("choosing a theme applies it, remembers it, and wins over the system", () => {
  systemPrefers("light");

  chooseTheme("dark");

  expect(root.dataset.theme).toBe("dark");
  expect(localStorage.getItem("theme")).toBe("dark");
  expect(currentTheme()).toBe("dark");
});

test("choosing still applies the theme when storage is blocked", () => {
  vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
    throw new Error("blocked");
  });

  chooseTheme("dark");

  expect(root.dataset.theme).toBe("dark");
  vi.restoreAllMocks();
});

test("without matchMedia (old browsers, tests) the system counts as light", () => {
  vi.stubGlobal("matchMedia", undefined);

  expect(currentTheme()).toBe("light");
});
