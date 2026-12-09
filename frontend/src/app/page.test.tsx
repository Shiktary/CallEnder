import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import Home from "@/app/page";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("home page names the application while the session loads", () => {
  vi.stubGlobal("fetch", vi.fn(() => new Promise(() => {})));

  render(<Home />);

  expect(screen.getByText("Calendar Assistant")).toBeDefined();
});
