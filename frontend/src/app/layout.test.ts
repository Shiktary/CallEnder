import { expect, test, vi } from "vitest";

vi.mock("next/font/google", () => ({
  Schibsted_Grotesk: () => ({ variable: "", className: "" }),
}));

import { metadata } from "@/app/layout";

test("the browser tab is titled CallEnder", () => {
  expect(metadata.title).toBe("CallEnder");
});
