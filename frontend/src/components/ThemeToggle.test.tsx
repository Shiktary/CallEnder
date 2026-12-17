import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { ThemeToggle } from "@/components/ThemeToggle";

const root = document.documentElement;

// A system setting the test can change while the page is open.
function system(initial: "light" | "dark") {
  const listeners = new Set<() => void>();
  const query = {
    matches: initial === "dark",
    addEventListener: (_: string, listener: () => void) =>
      listeners.add(listener),
    removeEventListener: (_: string, listener: () => void) =>
      listeners.delete(listener),
  };
  vi.stubGlobal(
    "matchMedia",
    vi.fn(() => query),
  );
  return (theme: "light" | "dark") =>
    act(() => {
      query.matches = theme === "dark";
      listeners.forEach((listener) => listener());
    });
}

const toggle = () => screen.getByRole("switch", { name: "Dark mode" });

beforeEach(() => {
  localStorage.clear();
  root.removeAttribute("data-theme");
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("the switch starts on when the system is dark", () => {
  system("dark");

  render(<ThemeToggle />);

  expect(toggle().getAttribute("aria-checked")).toBe("true");
});

test("the switch starts off when the system is light", () => {
  system("light");

  render(<ThemeToggle />);

  expect(toggle().getAttribute("aria-checked")).toBe("false");
});

test("pressing it switches the page to dark and back, remembering each choice", () => {
  system("light");
  render(<ThemeToggle />);

  fireEvent.click(toggle());

  expect(toggle().getAttribute("aria-checked")).toBe("true");
  expect(root.dataset.theme).toBe("dark");
  expect(localStorage.getItem("theme")).toBe("dark");

  fireEvent.click(toggle());

  expect(toggle().getAttribute("aria-checked")).toBe("false");
  expect(root.dataset.theme).toBe("light");
  expect(localStorage.getItem("theme")).toBe("light");
});

test("a remembered choice wins over the system", () => {
  system("light");
  localStorage.setItem("theme", "dark");

  render(<ThemeToggle />);

  expect(toggle().getAttribute("aria-checked")).toBe("true");
});

test("until the user chooses, the switch follows a system change", () => {
  const setSystem = system("light");
  render(<ThemeToggle />);

  setSystem("dark");

  expect(toggle().getAttribute("aria-checked")).toBe("true");
});

test("after the user chooses, a system change does not move the switch", () => {
  const setSystem = system("light");
  render(<ThemeToggle />);
  fireEvent.click(toggle());

  setSystem("light");

  expect(toggle().getAttribute("aria-checked")).toBe("true");
});

test("it is a real button element, so the keyboard reaches it", () => {
  system("light");
  render(<ThemeToggle />);

  toggle().focus();

  expect(document.activeElement).toBe(toggle());
  expect(toggle().getAttribute("type")).toBe("button");
});

test("it shows a sun in the light theme and a moon in the dark one, with no visible text", () => {
  system("light");
  render(<ThemeToggle />);

  expect(toggle().querySelector("[data-icon]")?.getAttribute("data-icon")).toBe(
    "sun",
  );
  expect(toggle().textContent).toBe("");

  fireEvent.click(toggle());

  expect(toggle().querySelector("[data-icon]")?.getAttribute("data-icon")).toBe(
    "moon",
  );
});
