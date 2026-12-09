import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, test } from "vitest";

// The palette lives in globals.css: each token on :root is light-dark(light, dark), and
// color-scheme picks the side: the system's by default, or the user's choice from the
// switch (data-theme on <html>). These tests read the file itself.
const css = readFileSync(join(process.cwd(), "src/app/globals.css"), "utf8");

const rootBlock = /^:root\s*\{([^}]*)\}/m.exec(css)?.[1] ?? "";
const pairs = [
  ...rootBlock.matchAll(
    /--([a-z-]+):\s*light-dark\(\s*(#[0-9a-fA-F]{6})\s*,\s*(#[0-9a-fA-F]{6})\s*\)\s*;/g,
  ),
];
const themes = {
  light: Object.fromEntries(pairs.map((m) => [m[1], m[2].toLowerCase()])),
  dark: Object.fromEntries(pairs.map((m) => [m[1], m[3].toLowerCase()])),
};

function ruleFor(selector: string): string {
  const escaped = selector.replace(/[[\]"]/g, "\\$&");
  return new RegExp(`${escaped}\\s*\\{([^}]*)\\}`).exec(css)?.[1] ?? "";
}

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

// Foreground, background and the WCAG AA minimum, for every pairing the components use.
const PAIRS: [string, string, number][] = [
  ["ink", "paper", 4.5],
  ["ink", "sheet", 4.5],
  ["slate", "paper", 4.5],
  ["slate", "sheet", 4.5],
  ["alert", "paper", 4.5],
  ["alert", "sheet", 4.5],
  ["amber", "paper", 4.5],
  ["amber", "sheet", 4.5],
  // Button text, at rest and hovered.
  ["paper", "ink", 4.5],
  ["paper", "slate", 4.5],
  // Text drawn over the highlighter stroke.
  ["ink", "marker", 4.5],
  // The keyboard focus ring.
  ["ink", "paper", 3],
  ["ink", "sheet", 3],
];

test("every color token has a light and a dark value", () => {
  expect(pairs.length).toBeGreaterThanOrEqual(8);
  const declared = [...rootBlock.matchAll(/--([a-z-]+):/g)].map((m) => m[1]);
  expect(declared.sort()).toEqual(Object.keys(themes.light).sort());
});

test("by default the page follows the system, so native controls do too", () => {
  expect(rootBlock).toMatch(/color-scheme:\s*light dark\s*;/);
});

test.each(["light", "dark"])(
  "the switch's choice of %s overrides the system",
  (theme) => {
    expect(ruleFor(`:root[data-theme="${theme}"]`)).toMatch(
      new RegExp(`color-scheme:\\s*${theme}\\s*;`),
    );
  },
);

describe.each(Object.entries(themes))("%s theme", (_, tokens) => {
  test.each(PAIRS)("%s on %s reaches %s:1", (fg, bg, minimum) => {
    expect(tokens[fg]).toBeDefined();
    expect(tokens[bg]).toBeDefined();
    expect(contrast(tokens[fg], tokens[bg])).toBeGreaterThanOrEqual(minimum);
  });
});
